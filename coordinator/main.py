from contextlib import asynccontextmanager
from uuid import UUID

import asyncio
from fastapi import FastAPI, HTTPException

from coordinator.schemas import (
    TransactionRequest,
    TransactionResponse,
)

from coordinator.service import (
    coordinate_transaction,
    get_saved_transaction,
    initialize_database,
)


from coordinator.recovery import (
    automatic_recovery_loop,
    recover_pending_transactions,
)



@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()

    recovery_task = asyncio.create_task(
        automatic_recovery_loop()
    )

    yield

    recovery_task.cancel()

    try:
        await recovery_task
    except asyncio.CancelledError:
        pass



app = FastAPI(
    title="Two Phase Commit Coordinator",
    description="Central coordinator for distributed transactions",
    version="1.0.0",
    lifespan=lifespan,
)


@app.post("/recovery/retry")
async def retry_recovery():
    return await asyncio.to_thread(
        recover_pending_transactions
    )

@app.get("/health")
def health_check():
    return {
        "service": "coordinator",
        "status": "healthy",
    }


@app.post(
    "/transactions",
    response_model=TransactionResponse,
)
def create_distributed_transaction(
    request: TransactionRequest,
):
    try:
        result = coordinate_transaction(
            request.amount
        )

        return result

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error),
        )


@app.get("/transactions/{transaction_id}")
def get_transaction(transaction_id: UUID):
    transaction = get_saved_transaction(
        transaction_id
    )

    if transaction is None:
        raise HTTPException(
            status_code=404,
            detail="Coordinator transaction not found",
        )

    return transaction