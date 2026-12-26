def create_transaction(client, amount="2000.00"):
    response = client.post(
        "/transactions",
        json={"amount": amount},
    )

    assert response.status_code == 201
    return response.json()["transaction_id"]


def test_participant_b_health(participant_b_client):
    response = participant_b_client.get("/health")

    assert response.status_code == 200
    assert response.json()["participant"] == "participant_b"
    assert response.json()["status"] == "healthy"


def test_create_transaction(participant_b_client):
    response = participant_b_client.post(
        "/transactions",
        json={"amount": "2000.00"},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "INITIATED"
    assert response.json()["participant"] == "participant_b"


def test_prepare_transaction(participant_b_client):
    transaction_id = create_transaction(participant_b_client)

    response = participant_b_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 200
    assert response.json()["vote"] == "YES"
    assert response.json()["status"] == "PREPARED"


def test_prepare_is_idempotent(participant_b_client):
    transaction_id = create_transaction(participant_b_client)

    participant_b_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    response = participant_b_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 200
    assert response.json()["vote"] == "YES"


def test_commit_transaction(participant_b_client):
    transaction_id = create_transaction(participant_b_client)

    participant_b_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    response = participant_b_client.post(
        "/commit",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "COMMITTED"


def test_rollback_transaction(participant_b_client):
    transaction_id = create_transaction(participant_b_client)

    response = participant_b_client.post(
        "/rollback",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ABORTED"


def test_cannot_commit_without_prepare(participant_b_client):
    transaction_id = create_transaction(participant_b_client)

    response = participant_b_client.post(
        "/commit",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 409


def test_cannot_rollback_committed_transaction(participant_b_client):
    transaction_id = create_transaction(participant_b_client)

    participant_b_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    participant_b_client.post(
        "/commit",
        json={"transaction_id": transaction_id},
    )

    response = participant_b_client.post(
        "/rollback",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 409


def test_transaction_not_found(participant_b_client):
    from uuid import uuid4

    transaction_id = str(uuid4())

    response = participant_b_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 404


def test_transaction_logs(participant_b_client):
    transaction_id = create_transaction(participant_b_client)

    participant_b_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    response = participant_b_client.get(
        f"/transactions/{transaction_id}/logs"
    )

    assert response.status_code == 200

    logs = response.json()

    assert len(logs) >= 2
    assert logs[0]["event"] == "TRANSACTION_CREATED"
    assert logs[1]["event"] == "PREPARE_ACCEPTED"