
import os
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, status
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from shared.models import Base, Transaction, TransactionLog
from shared.schemas import (
    TransactionCreate,
    TransactionAction,
    OperationResponse,
)

load_dotenv()


def create_participant_app(
    participant_name: str,
    database_url: str,
):

    if not database_url:
        raise RuntimeError(
            f"Database URL missing for {participant_name}"
        )

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
    )

    SessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    # Create tables if they do not already exist.
    # Existing tables and records are not deleted.
    Base.metadata.create_all(bind=engine)

    app = FastAPI(
        title=f"{participant_name} Service",
        description="Two-Phase Commit Participant API",
        version="1.0.0",
    )

    def add_log(
        db,
        transaction_id,
        event,
        details,
    ):
        log = TransactionLog(
            transaction_id=transaction_id,
            event=event,
            details=details,
        )

        db.add(log)

    @app.get("/health")
    def health():
        return {
            "participant": participant_name,
            "status": "healthy",
        }

    # Create a transaction.
    @app.post("/transactions", status_code=status.HTTP_201_CREATED)
    def create_transaction(data: TransactionCreate):

        transaction_id = data.transaction_id or uuid4()

        with SessionLocal.begin() as db:

            transaction = Transaction(
                transaction_id=transaction_id,
                amount=data.amount,
                status="INITIATED",
            )

            db.add(transaction)

            add_log(
                db,
                transaction_id,
                "TRANSACTION_CREATED",
                "Transaction created successfully",
            )

        return {
            "transaction_id": str(transaction_id),
            "participant": participant_name,
            "amount": str(data.amount),
            "status": "INITIATED",
        }

    # Phase 1: Prepare.
    @app.post("/prepare")
    def prepare_transaction(data: TransactionAction):

        with SessionLocal.begin() as db:

            transaction = db.execute(
                select(Transaction)
                .where(
                    Transaction.transaction_id == data.transaction_id
                )
                .with_for_update()
            ).scalar_one_or_none()

            if transaction is None:
                raise HTTPException(
                    status_code=404,
                    detail="Transaction not found",
                )

            if transaction.status == "PREPARED":
                return {
                    "transaction_id": str(data.transaction_id),
                    "participant": participant_name,
                    "status": "PREPARED",
                    "vote": "YES",
                    "message": "Already prepared",
                }
            # Test-only: allow a participant to reject PREPARE.
            # The transaction remains INITIATED so the coordinator
            # can subsequently send ROLLBACK.
            reject_prepare = (
            os.getenv(
                    f"{participant_name.upper()}_TEST_VOTE_NO",
                    "false",
            ).lower() == "true"
    )

            if reject_prepare and transaction.status == "INITIATED":
                add_log(
                db,
                data.transaction_id,
                "PREPARE_REJECTED",
                "Participant voted NO during the test",
    )

                return {
                    "transaction_id": str(data.transaction_id),
                    "participant": participant_name,
                    "status": "REJECTED",
                    "vote": "NO",
                    "message": "Participant voted NO",
    }

            if transaction.status != "INITIATED":
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Cannot prepare transaction in "
                        f"{transaction.status} state"
                    ),
                )

            transaction.status = "PREPARED"

            add_log(
                db,
                data.transaction_id,
                "PREPARE_ACCEPTED",
                "Participant is ready to commit",
            )

        return {
            "transaction_id": str(data.transaction_id),
            "participant": participant_name,
            "status": "PREPARED",
            "vote": "YES",
            "message": "Participant voted YES",
        }

    # Phase 2: Commit.
    @app.post("/commit")
    def commit_transaction(data: TransactionAction):

        with SessionLocal.begin() as db:

            transaction = db.execute(
                select(Transaction)
                .where(
                    Transaction.transaction_id == data.transaction_id
                )
                .with_for_update()
            ).scalar_one_or_none()

            if transaction is None:
                raise HTTPException(
                    status_code=404,
                    detail="Transaction not found",
                )

            if transaction.status == "COMMITTED":
                return {
                    "transaction_id": str(data.transaction_id),
                    "participant": participant_name,
                    "status": "COMMITTED",
                    "message": "Already committed",
                }

            if transaction.status != "PREPARED":
                raise HTTPException(
                    status_code=409,
                    detail="Transaction is not prepared",
                )

            transaction.status = "COMMITTED"

            add_log(
                db,
                data.transaction_id,
                "COMMIT_COMPLETED",
                "Transaction committed successfully",
            )

        return {
            "transaction_id": str(data.transaction_id),
            "participant": participant_name,
            "status": "COMMITTED",
            "message": "Commit successful",
        }

    # Phase 2: Rollback.
    @app.post("/rollback")
    def rollback_transaction(data: TransactionAction):

        with SessionLocal.begin() as db:

            transaction = db.execute(
                select(Transaction)
                .where(
                    Transaction.transaction_id == data.transaction_id
                )
                .with_for_update()
            ).scalar_one_or_none()

            if transaction is None:
                raise HTTPException(
                    status_code=404,
                    detail="Transaction not found",
                )

            if transaction.status == "ABORTED":
                return {
                    "transaction_id": str(data.transaction_id),
                    "participant": participant_name,
                    "status": "ABORTED",
                    "message": "Already aborted",
                }

            if transaction.status == "COMMITTED":
                raise HTTPException(
                    status_code=409,
                    detail="Committed transaction cannot be aborted",
                )

            transaction.status = "ABORTED"

            add_log(
                db,
                data.transaction_id,
                "ROLLBACK_COMPLETED",
                "Transaction aborted successfully",
            )

        return {
            "transaction_id": str(data.transaction_id),
            "participant": participant_name,
            "status": "ABORTED",
            "message": "Rollback successful",
        }

    # Retrieve a transaction.
    @app.get("/transactions/{transaction_id}")
    def get_transaction(transaction_id: UUID):

        with SessionLocal() as db:

            transaction = db.get(
                Transaction,
                transaction_id,
            )

            if transaction is None:
                raise HTTPException(
                    status_code=404,
                    detail="Transaction not found",
                )

            return {
                "transaction_id": str(transaction.transaction_id),
                "amount": str(transaction.amount),
                "status": transaction.status,
                "created_at": transaction.created_at,
                "updated_at": transaction.updated_at,
            }

    # Retrieve transaction logs.
    @app.get("/transactions/{transaction_id}/logs")
    def get_transaction_logs(transaction_id: UUID):

        with SessionLocal() as db:

            transaction = db.get(
                Transaction,
                transaction_id,
            )

            if transaction is None:
                raise HTTPException(
                    status_code=404,
                    detail="Transaction not found",
                )

            logs = db.execute(
                select(TransactionLog)
                .where(
                    TransactionLog.transaction_id == transaction.transaction_id
                )
                .order_by(TransactionLog.log_id)
            ).scalars().all()

            return [
                {
                    "log_id": log.log_id,
                    "event": log.event,
                    "details": log.details,
                    "created_at": log.created_at,
                }
                for log in logs
            ]

    return app
