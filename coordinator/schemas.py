from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class TransactionRequest(BaseModel):
    amount: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=2,
    )


class TransactionResponse(BaseModel):
    transaction_id: UUID
    amount: Decimal

    decision: Literal["COMMIT", "ABORT"]
    status: str

    votes: dict[str, str]
    participants: dict[str, str]

    message: str