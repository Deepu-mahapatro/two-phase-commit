
import os
import sqlite3

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import httpx


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

PARTICIPANT_A_URL = os.getenv(
    "PARTICIPANT_A_URL",
    "http://participant_a:8001",
)

PARTICIPANT_B_URL = os.getenv(
    "PARTICIPANT_B_URL",
    "http://participant_b:8002",
)

DATABASE_PATH = Path(
    os.getenv(
        "COORDINATOR_DB_PATH",
        "coordinator_data/coordinator.db",
    )
)

PARTICIPANTS = {
    "participant_a": PARTICIPANT_A_URL,
    "participant_b": PARTICIPANT_B_URL,
}


# ---------------------------------------------------------
# COORDINATOR DATABASE
# ---------------------------------------------------------

def get_connection():
    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    return sqlite3.connect(DATABASE_PATH)


def initialize_database():

    with get_connection() as connection:

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS coordinator_transactions (
                transaction_id TEXT PRIMARY KEY,
                amount TEXT NOT NULL,
                decision TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                participant_a_created INTEGER NOT NULL DEFAULT 0,
                participant_b_created INTEGER NOT NULL DEFAULT 0
            )
            """
        )

        # Support existing databases created before these columns.
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(coordinator_transactions)"
            ).fetchall()
        }

        if "participant_a_created" not in columns:
            connection.execute(
                """
                ALTER TABLE coordinator_transactions
                ADD COLUMN participant_a_created
                INTEGER NOT NULL DEFAULT 0
                """
            )

        if "participant_b_created" not in columns:
            connection.execute(
                """
                ALTER TABLE coordinator_transactions
                ADD COLUMN participant_b_created
                INTEGER NOT NULL DEFAULT 0
                """
            )


def save_transaction(
    transaction_id,
    amount,
    decision,
    status,
    participant_a_created=0,
    participant_b_created=0,
):

    now = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:

        connection.execute(
            """
            INSERT INTO coordinator_transactions (
                transaction_id,
                amount,
                decision,
                status,
                created_at,
                updated_at,
                participant_a_created,
                participant_b_created
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(transaction_id)
            DO UPDATE SET
                decision = excluded.decision,
                status = excluded.status,
                updated_at = excluded.updated_at,
                participant_a_created =
                    excluded.participant_a_created,
                participant_b_created =
                    excluded.participant_b_created
            """,
            (
                str(transaction_id),
                str(amount),
                decision,
                status,
                now,
                now,
                participant_a_created,
                participant_b_created,
            ),
        )


def get_saved_transaction(transaction_id):

    with get_connection() as connection:

        connection.row_factory = sqlite3.Row

        row = connection.execute(
            """
            SELECT *
            FROM coordinator_transactions
            WHERE transaction_id = ?
            """,
            (str(transaction_id),),
        ).fetchone()

        return dict(row) if row else None


# ---------------------------------------------------------
# HTTP COMMUNICATION
# ---------------------------------------------------------

def send_request(
    client,
    participant_url,
    endpoint,
    payload,
):

    response = client.post(
        f"{participant_url}{endpoint}",
        json=payload,
    )

    response.raise_for_status()

    return response.json()


# ---------------------------------------------------------
# TWO-PHASE COMMIT COORDINATOR
# ---------------------------------------------------------

def coordinate_transaction(amount: Decimal):

    # Generate a unique distributed transaction ID.
    transaction_id = uuid4()

    transaction_payload = {
        "transaction_id": str(transaction_id),
        "amount": str(amount),
    }

    action_payload = {
        "transaction_id": str(transaction_id),
    }

    votes = {
        "participant_a": "NOT_RECEIVED",
        "participant_b": "NOT_RECEIVED",
    }

    participant_results = {
        "participant_a": "NOT_STARTED",
        "participant_b": "NOT_STARTED",
    }

    # Track successful transaction creation.
    participant_created = {
        "participant_a": 0,
        "participant_b": 0,
    }

    # -----------------------------------------------------
    # SAVE INITIAL TRANSACTION
    # -----------------------------------------------------

    save_transaction(
        transaction_id,
        amount,
        "UNDECIDED",
        "STARTED",
        0,
        0,
    )

    with httpx.Client(timeout=5.0) as client:

        # =================================================
        # PHASE 1A: CREATE TRANSACTION IN BOTH PARTICIPANTS
        # =================================================

        creation_successful = True

        for name, url in PARTICIPANTS.items():

            try:

                send_request(
                    client,
                    url,
                    "/transactions",
                    transaction_payload,
                )

                participant_results[name] = "INITIATED"

                # Record successful creation.
                participant_created[name] = 1

            except (httpx.HTTPError, ValueError) as error:

                participant_results[name] = (
                    f"CREATION_FAILED: {str(error)}"
                )

                creation_successful = False

        # Save creation information before PREPARE.
        save_transaction(
            transaction_id,
            amount,
            "UNDECIDED",
            "CREATION_COMPLETED",
            participant_created["participant_a"],
            participant_created["participant_b"],
        )

        # =================================================
        # PHASE 1B: PREPARE AND COLLECT VOTES
        # =================================================

        if creation_successful:

            for name, url in PARTICIPANTS.items():

                try:

                    response = send_request(
                        client,
                        url,
                        "/prepare",
                        action_payload,
                    )

                    votes[name] = response.get(
                        "vote",
                        "NO",
                    )

                    participant_results[name] = response.get(
                        "status",
                        "UNKNOWN",
                    )

                except (httpx.HTTPError, ValueError) as error:

                    votes[name] = "NO"

                    participant_results[name] = (
                        f"PREPARE_FAILED: {str(error)}"
                    )

        else:

            # Do not prepare either participant if creation failed.
            for name in PARTICIPANTS:

                if participant_created[name] == 1:
                    votes[name] = "NOT_PREPARED"

        # =================================================
        # PHASE 2: MAKE A DURABLE DECISION
        # =================================================

        all_voted_yes = (
            creation_successful
            and all(
                vote == "YES"
                for vote in votes.values()
            )
        )

        if all_voted_yes:

            decision = "COMMIT"
            initial_status = "COMMIT_DECIDED"

        else:

            decision = "ABORT"
            initial_status = "ABORT_DECIDED"

        # IMPORTANT:
        # Save the decision before notifying participants.

        save_transaction(
            transaction_id,
            amount,
            decision,
            initial_status,
            participant_created["participant_a"],
            participant_created["participant_b"],
        )

        # =================================================
        # PHASE 3: NOTIFY PARTICIPANTS
        # =================================================

        delivery_successful = True

        endpoint = (
            "/commit"
            if decision == "COMMIT"
            else "/rollback"
        )

        for name, url in PARTICIPANTS.items():

            # Skip participants whose transaction was never created.
            if participant_created[name] == 0:

                delivery_successful = False
                continue

            try:

                response = send_request(
                    client,
                    url,
                    endpoint,
                    action_payload,
                )

                participant_results[name] = response.get(
                    "status",
                    "UNKNOWN",
                )

            except (httpx.HTTPError, ValueError) as error:

                delivery_successful = False

                participant_results[name] = (
                    f"NOT_CONFIRMED: {str(error)}"
                )

        # =================================================
        # PHASE 4: SAVE FINAL DELIVERY STATUS
        # =================================================

        if delivery_successful:

            final_status = (
                "COMMITTED"
                if decision == "COMMIT"
                else "ABORTED"
            )

        else:

            final_status = (
                "COMMIT_PENDING"
                if decision == "COMMIT"
                else "ABORT_PENDING"
            )

        save_transaction(
            transaction_id,
            amount,
            decision,
            final_status,
            participant_created["participant_a"],
            participant_created["participant_b"],
        )

    # =====================================================
    # RETURN TRANSACTION RESULT
    # =====================================================

    return {
        "transaction_id": str(transaction_id),
        "amount": str(amount),
        "decision": decision,
        "status": final_status,
        "votes": votes,
        "participants": participant_results,
        "message": (
            "Transaction completed successfully."
            if delivery_successful
            else (
                "Decision recorded, but one or more "
                "participant notifications were not confirmed."
            )
        ),
    }
