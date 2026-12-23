from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class RetrainingRequest(BaseModel):
    selected_transaction_ids: Annotated[list[Annotated[int, Field(strict=True, gt=0, le=9007199254740991)]],
                                        Field(min_length=1, max_length=100)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
