import pytest
from fastapi.testclient import TestClient

from coordinator.main import app as coordinator_app
from shared.participant import create_participant_app


@pytest.fixture
def client():
    """Create a test client for the coordinator API."""
    with TestClient(coordinator_app) as test_client:
        yield test_client


@pytest.fixture
def participant_a_client(tmp_path):
    """Create Participant A with an isolated SQLite database."""

    database_path = tmp_path / "participant_a_test.db"
    database_url = f"sqlite:///{database_path.as_posix()}"

    app = create_participant_app(
        participant_name="participant_a",
        database_url=database_url,
    )

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def participant_b_client(tmp_path):
    """Create Participant B with an isolated SQLite database."""

    database_path = tmp_path / "participant_b_test.db"
    database_url = f"sqlite:///{database_path.as_posix()}"

    app = create_participant_app(
        participant_name="participant_b",
        database_url=database_url,
    )

    with TestClient(app) as test_client:
        yield test_client