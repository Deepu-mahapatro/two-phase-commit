
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TransactionCreate(BaseModel):
    transaction_id: UUID | None = None

    amount: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=2,
    )


class TransactionAction(BaseModel):
    transaction_id: UUID


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    transaction_id: UUID
    amount: Decimal
    status: str


class OperationResponse(BaseModel):
    transaction_id: UUID
    participant: str
    status: str
    vote: str | None = None
    message: str


class TransactionLogResponse(BaseModel):
    log_id: int
    transaction_id: UUID
    event: str
    details: str | None
    created_at: str
