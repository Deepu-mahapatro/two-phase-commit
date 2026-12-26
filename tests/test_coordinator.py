
def test_coordinator_health(client):
    """Check whether the coordinator API is healthy."""

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


from decimal import Decimal

import coordinator.service as coordinator_service


def test_successful_distributed_commit(monkeypatch):
    """Both participants vote YES, so the coordinator commits."""

    calls = []

    def mock_send_request(client, participant_url, endpoint, payload):
        calls.append((participant_url, endpoint))

        if endpoint == "/transactions":
            return {"status": "INITIATED"}

        if endpoint == "/prepare":
            return {
                "vote": "YES",
                "status": "PREPARED"
            }

        if endpoint == "/commit":
            return {"status": "COMMITTED"}

        raise ValueError(f"Unexpected endpoint: {endpoint}")

    # Prevent changes to the real coordinator SQLite database.
    monkeypatch.setattr(
        coordinator_service,
        "send_request",
        mock_send_request
    )

    monkeypatch.setattr(
        coordinator_service,
        "save_transaction",
        lambda *args, **kwargs: None
    )

    result = coordinator_service.coordinate_transaction(
        Decimal("1500.00")
    )

    # Verify the coordinator's final decision.
    assert result["decision"] == "COMMIT"
    assert result["status"] == "COMMITTED"

    # Both participants must vote YES.
    assert result["votes"]["participant_a"] == "YES"
    assert result["votes"]["participant_b"] == "YES"

    # Both participants must receive COMMIT.
    assert result["participants"]["participant_a"] == "COMMITTED"
    assert result["participants"]["participant_b"] == "COMMITTED"

    # Verify both participants received all three operations.
    assert len(calls) == 6
    assert sum(endpoint == "/transactions" for _, endpoint in calls) == 2
    assert sum(endpoint == "/prepare" for _, endpoint in calls) == 2
    assert sum(endpoint == "/commit" for _, endpoint in calls) == 2


def test_distributed_abort_when_participant_votes_no(monkeypatch):
    """One NO vote must make the coordinator abort."""

    calls = []

    def mock_send_request(client, participant_url, endpoint, payload):
        calls.append((participant_url, endpoint))

        if endpoint == "/transactions":
            return {"status": "INITIATED"}

        if endpoint == "/prepare":
            if "participant_b" in participant_url:
                return {
                    "vote": "NO",
                    "status": "REJECTED"
                }

            return {
                "vote": "YES",
                "status": "PREPARED"
            }

        if endpoint == "/rollback":
            return {"status": "ABORTED"}

        raise ValueError(f"Unexpected endpoint: {endpoint}")

    monkeypatch.setattr(
        coordinator_service,
        "send_request",
        mock_send_request
    )

    monkeypatch.setattr(
        coordinator_service,
        "save_transaction",
        lambda *args, **kwargs: None
    )

    result = coordinator_service.coordinate_transaction(
        Decimal("2000.00")
    )

    assert result["decision"] == "ABORT"
    assert result["status"] == "ABORTED"

    assert result["votes"]["participant_a"] == "YES"
    assert result["votes"]["participant_b"] == "NO"

    assert result["participants"]["participant_a"] == "ABORTED"
    assert result["participants"]["participant_b"] == "ABORTED"

    # Both participants must receive rollback.
    assert sum(endpoint == "/rollback" for _, endpoint in calls) == 2

    # No participant should receive commit.
    assert not any(endpoint == "/commit" for _, endpoint in calls)


def test_abort_when_participant_unavailable_during_prepare(monkeypatch):
    """A participant communication failure must cause ABORT."""

    def mock_send_request(client, participant_url, endpoint, payload):

        if endpoint == "/transactions":
            return {"status": "INITIATED"}

        if endpoint == "/prepare":

            if "participant_b" in participant_url:
                raise coordinator_service.httpx.ConnectError(
                    "Participant B unavailable"
                )

            return {
                "vote": "YES",
                "status": "PREPARED"
            }

        if endpoint == "/rollback":
            return {"status": "ABORTED"}

        raise ValueError(f"Unexpected endpoint: {endpoint}")

    monkeypatch.setattr(
        coordinator_service,
        "send_request",
        mock_send_request
    )

    monkeypatch.setattr(
        coordinator_service,
        "save_transaction",
        lambda *args, **kwargs: None
    )

    result = coordinator_service.coordinate_transaction(
        Decimal("2500.00")
    )

    assert result["decision"] == "ABORT"
    assert result["status"] == "ABORTED"

    assert result["votes"]["participant_a"] == "YES"
    assert result["votes"]["participant_b"] == "NO"

    assert result["participants"]["participant_a"] == "ABORTED"
    assert result["participants"]["participant_b"] == "ABORTED"


def test_commit_pending_when_participant_unavailable(monkeypatch):
    """COMMIT decision must be retained if a participant is unavailable."""

    def mock_send_request(client, participant_url, endpoint, payload):

        if endpoint == "/transactions":
            return {"status": "INITIATED"}

        if endpoint == "/prepare":
            return {"vote": "YES", "status": "PREPARED"}

        if endpoint == "/commit":
            if "participant_b" in participant_url:
                raise coordinator_service.httpx.ConnectError(
                    "Participant B unavailable during COMMIT"
                )

            return {"status": "COMMITTED"}

        raise ValueError(f"Unexpected endpoint: {endpoint}")

    monkeypatch.setattr(
        coordinator_service, "send_request", mock_send_request
    )
    monkeypatch.setattr(
        coordinator_service, "save_transaction",
        lambda *args, **kwargs: None
    )

    result = coordinator_service.coordinate_transaction(
        Decimal("3000.00")
    )

    assert result["decision"] == "COMMIT"
    assert result["status"] == "COMMIT_PENDING"
    assert result["participants"]["participant_a"] == "COMMITTED"


def test_abort_pending_when_participant_unavailable(monkeypatch):
    """ABORT decision must be retained if rollback delivery fails."""

    def mock_send_request(client, participant_url, endpoint, payload):

        if endpoint == "/transactions":
            return {"status": "INITIATED"}

        if endpoint == "/prepare":
            if "participant_b" in participant_url:
                return {"vote": "NO", "status": "REJECTED"}

            return {"vote": "YES", "status": "PREPARED"}

        if endpoint == "/rollback":
            if "participant_b" in participant_url:
                raise coordinator_service.httpx.ConnectError(
                    "Participant B unavailable during ROLLBACK"
                )

            return {"status": "ABORTED"}

        raise ValueError(f"Unexpected endpoint: {endpoint}")

    monkeypatch.setattr(
        coordinator_service, "send_request", mock_send_request
    )
    monkeypatch.setattr(
        coordinator_service, "save_transaction",
        lambda *args, **kwargs: None
    )

    result = coordinator_service.coordinate_transaction(
        Decimal("3500.00")
    )

    assert result["decision"] == "ABORT"
    assert result["status"] == "ABORT_PENDING"
    assert result["participants"]["participant_a"] == "ABORTED"
