
import asyncio
import logging

import httpx

from coordinator.service import (
    DATABASE_PATH,
    PARTICIPANTS,
    get_connection,
    save_transaction,
    send_request,
)

logger = logging.getLogger(__name__)

RECOVERY_INTERVAL_SECONDS = 10


def get_pending_transactions():
    """Load decisions that have not reached all participants."""

    with get_connection() as connection:
        connection.row_factory = __import__("sqlite3").Row

        rows = connection.execute(
            """
            SELECT *
            FROM coordinator_transactions
            WHERE status IN (
                'COMMIT_PENDING',
                'ABORT_PENDING',
                'COMMIT_DECIDED',
                'ABORT_DECIDED'
            )
            ORDER BY created_at ASC
            """
        ).fetchall()

        return [dict(row) for row in rows]


def recover_one_transaction(transaction, client):
    """Retry the coordinator's already-recorded decision."""

    transaction_id = transaction["transaction_id"]
    amount = transaction["amount"]
    decision = transaction["decision"]

    if decision not in ("COMMIT", "ABORT"):
        return {
            "transaction_id": transaction_id,
            "status": "SKIPPED",
            "reason": "No final decision has been recorded.",
        }

    action_payload = {"transaction_id": transaction_id}
    creation_payload = {
        "transaction_id": transaction_id,
        "amount": amount,
    }

    all_completed = True
    participant_results = {}
    created_flags = {
    "participant_a": transaction.get("participant_a_created", 0),
    "participant_b": transaction.get("participant_b_created", 0),
    }    

    for name, url in PARTICIPANTS.items():

        try:
            # First check whether this participant has the transaction.
            response = client.get(
                f"{url}/transactions/{transaction_id}"
            )

            if response.status_code == 404:

                if decision == "COMMIT":
                    # Never create a missing transaction and commit it.
                    # It may never have voted YES during PREPARE.
                    all_completed = False
                    participant_results[name] = (
                        "MISSING_TRANSACTION_COMMIT_NOT_SAFE"
                    )
                    continue

                # For ABORT, create the missing transaction with the
                # original ID, then apply the recorded ROLLBACK.
                send_request(
                    client,
                    url,
                    "/transactions",
                    creation_payload,
                )
                created_flags[name] = 1
                participant_status = "INITIATED"

            else:
                response.raise_for_status()
                participant_data = response.json()
                participant_status = participant_data.get(
                    "status",
                    "UNKNOWN",
                )

            # ---------------------------------------------
            # RETRY THE SAVED COMMIT DECISION
            # ---------------------------------------------

            if decision == "COMMIT":

                if participant_status == "COMMITTED":
                    participant_results[name] = "COMMITTED"
                    continue

                if participant_status != "PREPARED":
                    all_completed = False
                    participant_results[name] = (
                        f"COMMIT_NOT_SAFE_FROM_{participant_status}"
                    )
                    continue

                result = send_request(
                    client,
                    url,
                    "/commit",
                    action_payload,
                )

                participant_results[name] = result.get(
                    "status",
                    "UNKNOWN",
                )

                if participant_results[name] != "COMMITTED":
                    all_completed = False

            # ---------------------------------------------
            # RETRY THE SAVED ABORT DECISION
            # ---------------------------------------------

            else:

                if participant_status == "ABORTED":
                    participant_results[name] = "ABORTED"
                    continue

                if participant_status == "COMMITTED":
                    all_completed = False
                    participant_results[name] = (
                        "CONFLICT_ALREADY_COMMITTED"
                    )
                    continue

                result = send_request(
                    client,
                    url,
                    "/rollback",
                    action_payload,
                )

                participant_results[name] = result.get(
                    "status",
                    "UNKNOWN",
                )

                if participant_results[name] != "ABORTED":
                    all_completed = False

        except (httpx.HTTPError, ValueError, KeyError) as error:
            all_completed = False
            participant_results[name] = (
                f"RECOVERY_FAILED: {str(error)}"
            )

    final_status = (
        "COMMITTED" if decision == "COMMIT" else "ABORTED"
    ) if all_completed else (
        "COMMIT_PENDING" if decision == "COMMIT" else "ABORT_PENDING"
    )

    save_transaction(
        transaction_id,
        amount,
        decision,
        final_status,
        created_flags["participant_a"],
        created_flags["participant_b"],
        )

    return {
        "transaction_id": transaction_id,
        "decision": decision,
        "status": final_status,
        "participants": participant_results,
    }


def recover_pending_transactions():
    """Attempt recovery for every saved pending decision."""

    transactions = get_pending_transactions()
    results = []

    with httpx.Client(timeout=5.0) as client:
        for transaction in transactions:
            try:
                result = recover_one_transaction(
                    transaction,
                    client,
                )
                results.append(result)

            except Exception as error:
                logger.exception(
                    "Recovery failed for transaction %s",
                    transaction["transaction_id"],
                )

                results.append({
                    "transaction_id": transaction["transaction_id"],
                    "status": "RECOVERY_ERROR",
                    "reason": str(error),
                })

    return {
        "checked": len(transactions),
        "results": results,
    }


async def automatic_recovery_loop():
    """Periodically retry pending decisions."""

    while True:
        await asyncio.sleep(RECOVERY_INTERVAL_SECONDS)

        try:
            await asyncio.to_thread(recover_pending_transactions)
        except Exception:
            logger.exception("Automatic recovery cycle failed")
