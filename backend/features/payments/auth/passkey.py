import hashlib
import json
import os
import secrets
from datetime import timedelta
from urllib.parse import urlsplit
from uuid import uuid4

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from webauthn import (
    generate_authentication_options, generate_registration_options, options_to_json,
    verify_authentication_response, verify_registration_response,
)
from webauthn.helpers import parse_authentication_credential_json
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor, ResidentKeyRequirement,
    UserVerificationRequirement,
)

from backend.core.errors import Conflict, Invalid
from backend.core.security import check_bearer, demo_token
from backend.core.tables import passkey_credentials, passkey_registrations
from backend.features.payments import repository

DEMO_ACCOUNT = "fraudops-demo"


class Passkeys:
    def __init__(self, flow, origin, token: bytes):
        url = urlsplit(origin)
        if (not url.hostname or url.username or url.password or url.path or url.query or url.fragment
                or (url.scheme != "https" and not (url.scheme == "http" and url.hostname == "localhost"))):
            raise ValueError("Use the HTTPS website origin or http://localhost for development")
        self.flow = flow
        self.database = flow.database
        self.origin = origin
        self.rp_id = url.hostname
        self.token = token

    @classmethod
    def from_env(cls, flow):
        return cls(flow, os.getenv("FRAUDOPS_PASSKEY_ORIGIN", "http://localhost:5173"),
                   demo_token("FRAUDOPS_PASSKEY_DEMO_TOKEN"))

    def account(self, authorization):
        check_bearer(authorization, self.token)
        return DEMO_ACCOUNT

    def _descriptors(self, db, account_id):
        ids = db.execute(select(passkey_credentials.c.credential_id)
                         .where(passkey_credentials.c.account_id == account_id)).scalars()
        return [PublicKeyCredentialDescriptor(id=credential_id) for credential_id in ids]

    def registration_options(self, account_id):
        request_id, challenge = uuid4().hex, secrets.token_bytes(32)
        now = self.database.clock()
        with self.database.engine.begin() as db:
            db.execute(delete(passkey_registrations).where(passkey_registrations.c.expires_at <= now))
            db.execute(insert(passkey_registrations).values(
                request_id=request_id, account_id=account_id,
                challenge=challenge, expires_at=now + timedelta(minutes=3),
            ))
            options = generate_registration_options(
                rp_id=self.rp_id, rp_name="fraud-detection-mlops", user_id=account_id.encode(), user_name=account_id,
                challenge=challenge, timeout=180_000, exclude_credentials=self._descriptors(db, account_id),
                authenticator_selection=AuthenticatorSelectionCriteria(
                    resident_key=ResidentKeyRequirement.REQUIRED,
                    user_verification=UserVerificationRequirement.REQUIRED,
                ),
            )
        return {"request_id": request_id, "public_key": json.loads(options_to_json(options))}

    def register(self, account_id, request_id, credential):
        registration = passkey_registrations.c
        try:
            with self.database.engine.begin() as db:
                request = db.execute(select(passkey_registrations).where(
                    registration.request_id == request_id, registration.account_id == account_id,
                ).with_for_update()).mappings().one_or_none()
                if request is None or request.expires_at <= self.database.clock():
                    raise Conflict("Passkey registration is expired or already completed")
                verified = verify_registration_response(
                    credential=credential, expected_challenge=request.challenge,
                    expected_rp_id=self.rp_id, expected_origin=self.origin, require_user_verification=True,
                )
                db.execute(insert(passkey_credentials).values(
                    credential_hash=hashlib.sha256(verified.credential_id).hexdigest(), account_id=account_id,
                    credential_id=verified.credential_id, public_key=verified.credential_public_key,
                    sign_count=verified.sign_count,
                ))
                db.execute(delete(passkey_registrations).where(registration.request_id == request_id))
        except (WebAuthnException, ValueError, TypeError) as error:
            raise Invalid("Invalid passkey registration") from error
        except IntegrityError as error:
            raise Conflict("Passkey is already registered") from error
        return {"status": "REGISTERED"}

    def payment_options(self, transaction_id, account_id):
        with self.database.engine.begin() as db:
            snapshot = self.flow.lock_current(db, transaction_id, account_id)
            if snapshot.decision.response_status == "AUTH_REQUIRED":
                credentials = self._descriptors(db, account_id)
            else:
                credentials = []
        if snapshot.decision.response_status != "AUTH_REQUIRED":
            raise Conflict("Transaction has no active passkey request")
        if not credentials:
            raise Conflict("Register a passkey before confirming this payment")
        latest = snapshot.attempts[-1]
        remaining = max(1, int((latest.expires_at - self.database.clock()).total_seconds() * 1000))
        options = generate_authentication_options(
            rp_id=self.rp_id, challenge=snapshot.passkey.challenge, timeout=remaining,
            allow_credentials=credentials, user_verification=UserVerificationRequirement.REQUIRED,
        )
        return {"challenge_id": latest.challenge_id, "public_key": json.loads(options_to_json(options))}

    def verify_payment(self, transaction_id, account_id, challenge_id, credential):
        with self.database.engine.begin() as db:
            snapshot = self.flow.lock_current(db, transaction_id, account_id)
            if not snapshot.attempts or snapshot.attempts[-1].challenge_id != challenge_id:
                raise Conflict("Passkey request does not match this transaction")
            if snapshot.decision.response_status != "AUTH_REQUIRED":
                return snapshot
            try:
                reply = parse_authentication_credential_json(credential)
                if reply.response.user_handle is not None and reply.response.user_handle != account_id.encode():
                    raise Invalid("Invalid passkey response")
                record = db.execute(select(passkey_credentials).where(
                    passkey_credentials.c.credential_hash == hashlib.sha256(reply.raw_id).hexdigest(),
                    passkey_credentials.c.account_id == account_id,
                ).with_for_update()).mappings().one_or_none()
                if record is None:
                    raise Invalid("Invalid passkey response")
                verified = verify_authentication_response(
                    credential=reply, expected_challenge=snapshot.passkey.challenge,
                    expected_rp_id=self.rp_id, expected_origin=self.origin,
                    credential_public_key=record.public_key, credential_current_sign_count=record.sign_count,
                    require_user_verification=True,
                )
            except (WebAuthnException, ValueError, TypeError) as error:
                raise Invalid("Invalid passkey response") from error
            snapshot = self.flow.resolve(db, transaction_id, snapshot, "VERIFIED")
            if snapshot.decision.reason == "PASSKEY_VERIFIED":
                repository.set_passkey_challenge(db, transaction_id, None)
                db.execute(update(passkey_credentials)
                           .where(passkey_credentials.c.credential_hash == record.credential_hash)
                           .values(sign_count=verified.new_sign_count))
            return snapshot
