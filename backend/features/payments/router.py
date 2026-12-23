from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Request

from backend.core.errors import NotFound
from backend.core.security import require_key
from backend.features.payments.auth.email_otp import EmailOTP
from backend.features.payments.auth.flow import PaymentAuthFlow
from backend.features.payments.auth.pass_mock import PassMock
from backend.features.payments.auth.passkey import Passkeys
from backend.features.payments.schemas import (
    EmailOTPResponse, PassResult, PasskeyRegistration, PasskeyResponse, Payment, serialize_payment,
)
from backend.features.payments.service import PaymentService

Authorization = Annotated[str | None, Header()]


def build_router(service: PaymentService, flow: PaymentAuthFlow, *, email_otp: EmailOTP | None,
                 passkeys: Passkeys | None) -> APIRouter:
    router = APIRouter()
    pg = Depends(require_key("FRAUDOPS_PG_KEY"))
    checkout_auth = email_otp or passkeys
    pass_mock = PassMock(flow)

    def payment_account(authorization: Authorization = None):
        return None if checkout_auth is None else checkout_auth.account(authorization)

    def passkey_account(authorization: Authorization = None):
        if passkeys is None:
            raise NotFound("Passkey authentication is disabled")
        return passkeys.account(authorization)

    def email_account(authorization: Authorization = None):
        if email_otp is None:
            raise NotFound("Email authentication is disabled")
        return email_otp.account(authorization)

    def require_pass_mock():
        if checkout_auth is not None:
            raise NotFound("Mock PASS authentication is disabled")

    def respond(transaction_id, snapshot):
        return serialize_payment(transaction_id, snapshot,
                                 email_hint=email_otp.email_hint if email_otp is not None else None)

    @router.post("/transactions", dependencies=[pg])
    def submit(
        request: Request, payment: Payment,
        idempotency_key: Annotated[str, Header(min_length=1, max_length=128)],
        account_id: Annotated[str | None, Depends(payment_account)],
    ):
        request.state.request_id = uuid4().hex
        return respond(*service.submit(payment, idempotency_key, account_id, request.state.request_id))

    @router.get("/transactions/{transaction_id}", dependencies=[pg])
    def status(transaction_id: int, account_id: Annotated[str | None, Depends(payment_account)]):
        return respond(transaction_id, flow.get(transaction_id, account_id))

    @router.post("/transactions/{transaction_id}/rejudge", dependencies=[pg])
    def rejudge(transaction_id: int, account_id: Annotated[str | None, Depends(payment_account)]):
        return respond(transaction_id, service.rejudge(transaction_id, account_id))

    @router.post("/transactions/{transaction_id}/pass/retry", dependencies=[pg])
    def retry_pass(transaction_id: int):
        require_pass_mock()
        return respond(transaction_id, flow.retry(transaction_id))

    @router.post("/demo/pass/{transaction_id}/{challenge_id}",
                 dependencies=[Depends(require_key("FRAUDOPS_PASS_DEMO_KEY"))])
    def pass_result(transaction_id: int, challenge_id: str, outcome: PassResult):
        require_pass_mock()
        return serialize_payment(transaction_id, pass_mock.complete(transaction_id, challenge_id, outcome.result),
                                 show_challenge=False)

    @router.post("/transactions/{transaction_id}/email/send", dependencies=[pg])
    def send_email_code(transaction_id: int, account_id: Annotated[str, Depends(email_account)]):
        return respond(transaction_id, email_otp.send(transaction_id, account_id))

    @router.post("/transactions/{transaction_id}/email/verify", dependencies=[pg])
    def verify_email_code(
        transaction_id: int, response: EmailOTPResponse, account_id: Annotated[str, Depends(email_account)],
    ):
        return respond(transaction_id, email_otp.verify(
            transaction_id, account_id, response.challenge_id, response.code,
        ))

    @router.post("/transactions/{transaction_id}/email/retry", dependencies=[pg])
    def resend_email_code(transaction_id: int, account_id: Annotated[str, Depends(email_account)]):
        return respond(transaction_id, email_otp.send(transaction_id, account_id, retry=True))

    @router.post("/passkeys/register/options")
    def passkey_registration_options(account_id: Annotated[str, Depends(passkey_account)]):
        return passkeys.registration_options(account_id)

    @router.post("/passkeys/register/verify")
    def register_passkey(registration: PasskeyRegistration, account_id: Annotated[str, Depends(passkey_account)]):
        return passkeys.register(account_id, registration.request_id, registration.credential)

    @router.post("/transactions/{transaction_id}/passkey/options", dependencies=[pg])
    def payment_passkey_options(transaction_id: int, account_id: Annotated[str, Depends(passkey_account)]):
        return passkeys.payment_options(transaction_id, account_id)

    @router.post("/transactions/{transaction_id}/passkey/verify", dependencies=[pg])
    def verify_payment_passkey(
        transaction_id: int, response: PasskeyResponse, account_id: Annotated[str, Depends(passkey_account)],
    ):
        return respond(transaction_id, passkeys.verify_payment(
            transaction_id, account_id, response.challenge_id, response.credential,
        ))

    @router.post("/transactions/{transaction_id}/passkey/retry", dependencies=[pg])
    def retry_payment_passkey(transaction_id: int, account_id: Annotated[str, Depends(passkey_account)]):
        return respond(transaction_id, flow.retry(transaction_id, account_id))

    return router
