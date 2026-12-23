from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StrictFloat, StrictInt, StrictStr, field_validator

from backend.core.database import iso

FeatureValue = StrictInt | StrictFloat | StrictStr | None
ChallengeId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class Payment(BaseModel):
    amount: Annotated[Decimal, Field(ge=0, max_digits=20, decimal_places=6, allow_inf_nan=False)]
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    features: dict[str, FeatureValue] = Field(default_factory=dict)

    @field_validator("features")
    @classmethod
    def validate_features(cls, features):
        excluded = {"isfraud", "fraud_label", "label_status", "transactionid", "transactionamt"}
        if any(key.casefold() in excluded for key in features):
            raise ValueError("Send scoring features only; amount belongs in the amount field")
        if any(isinstance(value, float) and not (-float("inf") < value < float("inf")) for value in features.values()):
            raise ValueError("Use null for unavailable features")
        return features


class PassResult(BaseModel):
    result: Literal["verified", "failed", "unavailable"]


class PasskeyRegistration(BaseModel):
    request_id: ChallengeId
    credential: dict[str, Any]


class PasskeyResponse(BaseModel):
    challenge_id: ChallengeId
    credential: dict[str, Any]


class EmailOTPResponse(BaseModel):
    challenge_id: ChallengeId
    code: Annotated[StrictStr, Field(pattern=r"^[0-9]{6}$")]


def serialize_payment(transaction_id, snapshot, *, show_challenge=True, email_hint=None):
    prediction, decision, attempts, _ = snapshot
    latest = attempts[-1] if attempts else None
    active = latest is not None and latest.status == "PENDING"
    return {
        "transaction_id": transaction_id,
        "risk_score": float(prediction.risk_score * 100) if prediction.risk_score is not None else None,
        "status": decision.response_status,
        "reason": decision.reason,
        "model_version": prediction.model_version if prediction.model_version != "unresolved" else None,
        "policy_version": decision.policy_version,
        "authentication": {
            "method": snapshot.authentication_method,
            "status": latest.status,
            "attempt": latest.attempt,
            "expires_at": iso(latest.expires_at),
            **({"challenge_id": latest.challenge_id} if active and show_challenge else {}),
            **({"email_hint": email_hint} if email_hint is not None else {}),
        } if latest else None,
    }
