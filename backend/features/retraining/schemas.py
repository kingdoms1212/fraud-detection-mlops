from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, model_validator

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class RetrainingRequest(BaseModel):
    selected_transaction_ids: Annotated[list[Annotated[int, Field(strict=True, gt=0, le=9007199254740991)]],
                                        Field(max_length=100)] = []
    drift_run_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)] | None = None
    reason: Reason

    @model_validator(mode="after")
    def check_source(self):
        if bool(self.selected_transaction_ids) == (self.drift_run_id is not None):
            raise ValueError("Request retraining from selected transactions or from a drift report")
        return self


class RegistrationRequest(BaseModel):
    reason: Reason
