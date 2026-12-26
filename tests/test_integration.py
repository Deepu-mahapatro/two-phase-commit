
import pytest
import requests


pytestmark = pytest.mark.integration

COORDINATOR_URL = "http://localhost:8000"
PARTICIPANT_A_URL = "http://localhost:8001"
PARTICIPANT_B_URL = "http://localhost:8002"


def test_real_distributed_commit():
    """Verify a real distributed COMMIT across both participants."""

    response = requests.post(
        f"{COORDINATOR_URL}/transactions",
        json={"amount": "500.00"},
        timeout=15,
    )

    assert response.status_code == 200

    result = response.json()
    transaction_id = result["transaction_id"]

    assert result["decision"] == "COMMIT"
    assert result["status"] == "COMMITTED"

    assert result["votes"]["participant_a"] == "YES"
    assert result["votes"]["participant_b"] == "YES"

    for participant_url in (
        PARTICIPANT_A_URL,
        PARTICIPANT_B_URL,
    ):
        transaction_response = requests.get(
            f"{participant_url}/transactions/{transaction_id}",
            timeout=10,
        )

        assert transaction_response.status_code == 200
        assert transaction_response.json()["status"] == "COMMITTED"


def test_real_distributed_abort():
    """Verify a real participant NO vote causes distributed ABORT."""

    response = requests.post(
        f"{COORDINATOR_URL}/transactions",
        json={"amount": "750.00"},
        timeout=15,
    )

    assert response.status_code == 200

    result = response.json()
    transaction_id = result["transaction_id"]

    assert result["decision"] == "ABORT"
    assert result["status"] == "ABORTED"

    assert result["votes"]["participant_a"] == "YES"
    assert result["votes"]["participant_b"] == "NO"

    for participant_url in (
        PARTICIPANT_A_URL,
        PARTICIPANT_B_URL,
    ):
        transaction_response = requests.get(
            f"{participant_url}/transactions/{transaction_id}",
            timeout=10,
        )

        assert transaction_response.status_code == 200
        assert transaction_response.json()["status"] == "ABORTED"
