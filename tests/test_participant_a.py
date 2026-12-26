def create_transaction(client, amount="1500.00"):
    response = client.post(
        "/transactions",
        json={"amount": amount},
    )

    assert response.status_code == 201
    return response.json()["transaction_id"]


def test_participant_a_health(participant_a_client):
    response = participant_a_client.get("/health")

    assert response.status_code == 200
    assert response.json()["participant"] == "participant_a"
    assert response.json()["status"] == "healthy"


def test_create_transaction(participant_a_client):
    response = participant_a_client.post(
        "/transactions",
        json={"amount": "1500.00"},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "INITIATED"
    assert response.json()["participant"] == "participant_a"


def test_prepare_transaction(participant_a_client):
    transaction_id = create_transaction(participant_a_client)

    response = participant_a_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 200
    assert response.json()["vote"] == "YES"
    assert response.json()["status"] == "PREPARED"


def test_prepare_is_idempotent(participant_a_client):
    transaction_id = create_transaction(participant_a_client)

    first_response = participant_a_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    second_response = participant_a_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert second_response.json()["vote"] == "YES"


def test_commit_transaction(participant_a_client):
    transaction_id = create_transaction(participant_a_client)

    participant_a_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    response = participant_a_client.post(
        "/commit",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "COMMITTED"


def test_rollback_transaction(participant_a_client):
    transaction_id = create_transaction(participant_a_client)

    response = participant_a_client.post(
        "/rollback",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ABORTED"


def test_cannot_commit_without_prepare(participant_a_client):
    transaction_id = create_transaction(participant_a_client)

    response = participant_a_client.post(
        "/commit",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 409


def test_cannot_rollback_committed_transaction(participant_a_client):
    transaction_id = create_transaction(participant_a_client)

    participant_a_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    participant_a_client.post(
        "/commit",
        json={"transaction_id": transaction_id},
    )

    response = participant_a_client.post(
        "/rollback",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 409


def test_transaction_not_found(participant_a_client):
    from uuid import uuid4

    transaction_id = str(uuid4())

    response = participant_a_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    assert response.status_code == 404


def test_transaction_logs(participant_a_client):
    transaction_id = create_transaction(participant_a_client)

    participant_a_client.post(
        "/prepare",
        json={"transaction_id": transaction_id},
    )

    response = participant_a_client.get(
        f"/transactions/{transaction_id}/logs"
    )

    assert response.status_code == 200

    logs = response.json()

    assert len(logs) >= 2
    assert logs[0]["event"] == "TRANSACTION_CREATED"
    assert logs[1]["event"] == "PREPARE_ACCEPTED"