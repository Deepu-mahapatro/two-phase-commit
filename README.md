# ⚡ Two-Phase Commit (2PC) Distributed Transaction System

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
  <img src="https://img.shields.io/badge/SQLAlchemy-ORM-D71F00?style=for-the-badge" alt="SQLAlchemy">
  <img src="https://img.shields.io/badge/Pytest-Testing-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white" alt="Pytest">
  <img src="https://img.shields.io/badge/Git-GitHub-F05032?style=for-the-badge&logo=git&logoColor=white" alt="Git">
</p>

<p align="center">
  <b>A practical implementation of the Two-Phase Commit (2PC) distributed transaction protocol using FastAPI, PostgreSQL, and Docker Compose, with coordinator decision logging and automatic recovery.</b>
</p>

---

## 📌 About the Project

This project demonstrates how the **Two-Phase Commit (2PC) protocol** coordinates a distributed transaction across multiple independent database participants while maintaining a consistent final decision.

The system consists of one Coordinator and two Participants. Each participant maintains its own PostgreSQL database, while the Coordinator manages the transaction lifecycle and records the global decision.

The protocol operates in two phases:

- **Phase 1 – Prepare:** The Coordinator asks both participants whether they are ready to commit. Each participant responds with a YES or NO vote.
- **Phase 2 – Commit or Abort:** If all participants vote YES, the Coordinator decides COMMIT. If any participant votes NO or preparation fails, it decides ABORT.

The project also implements a persistent coordinator decision log and an automatic recovery mechanism. If a participant is unavailable when the final decision is delivered, the Coordinator retries the pending operation when the participant becomes available.

The goal is to understand distributed transaction coordination, participant failures, decision persistence, and recovery through a working Docker-based application.

---

## 🎯 Project Objectives

- Understand the fundamentals and purpose of distributed transactions.
- Implement the Two-Phase Commit protocol.
- Build an independent Coordinator service using FastAPI.
- Build two independent Participant services.
- Integrate separate PostgreSQL databases for each participant.
- Implement PREPARE, COMMIT, and ROLLBACK operations.
- Handle YES and NO votes from participants.
- Persist coordinator decisions using SQLite.
- Handle participant unavailability and pending transaction states.
- Implement automatic recovery for pending decisions.
- Containerize and connect services using Docker Compose.
- Test normal transaction execution and failure scenarios.

---

## 🏗️ System Architecture

<p align="center">
  <img src="docs/images/2pc-workflow.png"
       alt="Two-Phase Commit Architecture"
       width="850">
</p>

<p align="center">
  <img src="docs/images/2pc-workflow.png" alt="Two-Phase Commit protocol workflow showing Coordinator, Participant 1, and Participant 2 across Prepare and Commit phases" width="850">
</p>

*The diagram illustrates the successful COMMIT flow. If a participant votes NO or preparation fails, the Coordinator selects ABORT and sends ROLLBACK instead.*

### Architecture Overview

```text
                    CLIENT / API REQUEST
                            |
                            v
                    +----------------+
                    |   COORDINATOR  |
                    |    FastAPI     |
                    +----------------+
                       /          \
                      /            \
                PREPARE              PREPARE
                  /                    \
                 v                      v
       +----------------+     +----------------+
       | PARTICIPANT A  |     | PARTICIPANT B  |
       |    FastAPI     |     |    FastAPI     |
       +----------------+     +----------------+
                |                       |
                v                       v
       +----------------+     +----------------+
       |  PostgreSQL A  |     |  PostgreSQL B  |
       +----------------+     +----------------+

                    COORDINATOR
                         |
                         v
                  +--------------+
                  | SQLite       |
                  | Decision Log |
                  +--------------+
                         |
                         v
                 Recovery Mechanism
```

### Core Components

| Component | Responsibility |
|---|---|
| Coordinator | Coordinates transactions, collects participant votes, and decides COMMIT or ABORT. |
| Participant A | Executes transaction operations against PostgreSQL Database A. |
| Participant B | Executes transaction operations against PostgreSQL Database B. |
| PostgreSQL A | Stores Participant A's transaction records and logs. |
| PostgreSQL B | Stores Participant B's transaction records and logs. |
| SQLite Decision Log | Persistently stores coordinator decisions and transaction status. |
| Recovery Mechanism | Retries pending final decisions when participants become available. |

### Core Principle

> **The Coordinator makes the global transaction decision, participants execute that decision locally, and recovery ensures that participants that missed the final notification can be reconciled later.**

---

## 🔄 Two-Phase Commit Workflow

### Phase 1: Prepare Phase

1. The client submits a transaction request to the Coordinator.
2. The Coordinator generates a unique transaction ID.
3. The transaction is created in both participants using the same transaction ID.
4. The Coordinator sends a PREPARE request to both participants.
5. Each participant validates its transaction and responds with a YES or NO vote.
6. The Coordinator collects the votes.

**Decision rule:**

- Both participants vote YES → COMMIT.
- Any participant votes NO → ABORT.
- A preparation failure or unavailable participant → ABORT.

### Phase 2: Commit or Abort Phase

**COMMIT scenario:**

1. The Coordinator records the COMMIT decision in SQLite.
2. It sends COMMIT to both participants.
3. Each participant updates its transaction status to COMMITTED.
4. Participants return acknowledgements.
5. The Coordinator records the final status as COMMITTED when both operations succeed.

**ABORT scenario:**

1. The Coordinator records the ABORT decision in SQLite.
2. It sends ROLLBACK to the participants.
3. Each participant updates its transaction status to ABORTED.
4. The Coordinator records the final status as ABORTED when both operations succeed.

### Transaction State Flow

```text
             Transaction Created
                      |
                      v
                  PREPARE
                      |
               Collect Votes
                      |
                +-----+-----+
                |           |
             YES + YES   Any NO / Failure
                |           |
                v           v
             COMMIT       ABORT
                |           |
                v           v
             COMMITTED    ABORTED
```

---

## 🔁 Failure Handling and Automatic Recovery

Distributed services can become unavailable during transaction execution. A participant might miss the Coordinator's final COMMIT or ABORT notification.

To handle this situation, the project implements a persistent decision log and an automatic recovery mechanism.

### Why Recovery Is Needed

Consider the following example:

1. The Coordinator decides ABORT.
2. The decision is saved in SQLite.
3. Participant A receives ROLLBACK and becomes ABORTED.
4. Participant B is temporarily unavailable and misses the notification.
5. Participant B comes back online.
6. The recovery mechanism reads the saved ABORT decision.
7. It checks Participant B's transaction state and retries the required operation.
8. Once both participants are reconciled, the Coordinator records ABORTED.

### Recovery Workflow

```text
          Coordinator Saves Decision
                     |
                     v
             Participant Failure
                     |
                     v
             Transaction Pending
                     |
                     v
            Participant Available
                     |
                     v
             Recovery Checks Log
                     |
                     v
          Reads Existing Decision
                     |
               +-----+-----+
               |           |
             COMMIT       ABORT
               |           |
               v           v
            Retry         Retry
            COMMIT       ROLLBACK
               |           |
               v           v
          Participant Reconciled
                     |
                     v
              Final Status
```

### Recovery Features

- **Persistent Decisions:** The Coordinator stores its decisions in SQLite.
- **Pending States:** Incomplete final notifications are represented by COMMIT_PENDING or ABORT_PENDING.
- **Automatic Retry:** A background recovery loop checks pending transactions periodically.
- **Manual Recovery:** A recovery endpoint is available to trigger a retry.
- **Decision Consistency:** Recovery reuses the existing decision instead of generating a new one.
- **Participant State Checks:** The recovery process checks the participant's transaction state before attempting the final operation.

**Important:** Recovery retries delivery and execution of an already-recorded decision. It does not change COMMIT into ABORT or ABORT into COMMIT.

---

## 📊 Transaction States

### Participant States

| State | Description |
|---|---|
| INITIATED | Transaction has been created. |
| PREPARED | Participant has accepted the prepare request. |
| COMMITTED | Participant has completed the commit operation. |
| ABORTED | Participant has completed the rollback operation. |

### Coordinator States

| State | Description |
|---|---|
| STARTED | Transaction coordination has started. |
| CREATION_COMPLETED | Participant transaction creation has been processed. |
| COMMITTED | Both participants have completed COMMIT. |
| ABORTED | Both participants have completed ABORT. |
| COMMIT_PENDING | COMMIT is decided, but participant completion is pending. |
| ABORT_PENDING | ABORT is decided, but participant completion is pending. |

---

## 🌐 API Endpoints

The application exposes REST APIs through the Coordinator and Participant services.

### Coordinator API

Base URL:

```text
http://localhost:8000
```

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Check Coordinator health. |
| `POST` | `/transactions` | Start a distributed transaction. |
| `GET` | `/transactions/{transaction_id}` | Retrieve a saved transaction. |
| `POST` | `/recovery/retry` | Manually retry pending transactions. |

### Participant APIs

Participant A:

```text
http://localhost:8001
```

Participant B:

```text
http://localhost:8002
```

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Check participant health. |
| `POST` | `/transactions` | Create a participant transaction. |
| `POST` | `/prepare` | Prepare a transaction and return a vote. |
| `POST` | `/commit` | Commit a prepared transaction. |
| `POST` | `/rollback` | Roll back a transaction. |
| `GET` | `/transactions/{transaction_id}` | Retrieve transaction details. |
| `GET` | `/transactions/{transaction_id}/logs` | Retrieve transaction event logs. |

### Example Transaction Request

```http
POST http://localhost:8000/transactions
Content-Type: application/json
```

Request body:

```json
{
  "amount": "750.00"
}
```

The Coordinator generates the transaction ID and coordinates the operation across both participants.

### Example Successful COMMIT Response

```json
{
  "transaction_id": "<generated-transaction-id>",
  "amount": "750.00",
  "decision": "COMMIT",
  "status": "COMMITTED",
  "votes": {
    "participant_a": "YES",
    "participant_b": "YES"
  }
}
```

*The example illustrates the response structure; participant details and message fields may vary.*

---

## 🛠️ Tech Stack

### Backend
- Python 3.12
- FastAPI
- Uvicorn
- Pydantic

### Database
- PostgreSQL 16
- SQLite
- SQLAlchemy
- Psycopg

### Distributed System
- Two-Phase Commit Protocol
- HTTPX
- REST API communication
- Coordinator decision logging
- Automatic recovery

### Containerization
- Docker
- Docker Compose

### Testing
- Pytest
- HTTPX TestClient
- Requests

### Development Tools
- Visual Studio Code
- PowerShell
- pgAdmin 4
- Git
- GitHub

---

## 📁 Project Structure

```text
two-phase-commit/
│
├── coordinator/
│   ├── __init__.py
│   ├── main.py
│   ├── service.py
│   ├── schemas.py
│   └── recovery.py
│
├── participant_a/
│   ├── __init__.py
│   └── main.py
│
├── participant_b/
│   ├── __init__.py
│   └── main.py
│
├── shared/
│   ├── models.py
│   ├── schemas.py
│   └── participant.py
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_coordinator.py
│   ├── test_participant_a.py
│   ├── test_participant_b.py
│   └── test_integration.py
│
├── coordinator_data/
│   └── coordinator.db
│
├── compose.yaml
├── Dockerfile
├── requirements.txt
├── pytest.ini
├── .env.example
├── .gitignore
└── README.md
```

*The local `coordinator_data` database file is runtime data and is excluded from Git. The directory is created or mounted when the application runs.*

---

## ⚙️ Setup and Installation

### Prerequisites

Make sure the following tools are installed:

- Python 3.12
- Docker Desktop
- Docker Compose
- Git

### 1. Clone the Repository

```bash
git clone <your-repository-url>
cd two-phase-commit
```

### 2. Configure Environment Variables

Create your local environment file using the example:

PowerShell:

```powershell
Copy-Item .env.example .env
```

Review `.env` and configure the database URLs, participant service URLs, and test settings as required.

The default participant test vote settings should be:

```env
PARTICIPANT_A_TEST_VOTE_NO=false
PARTICIPANT_B_TEST_VOTE_NO=false
```

Do not commit `.env` or production credentials.

### 3. Build and Start Services

```bash
docker compose up --build -d
```

### 4. Verify Containers

```bash
docker compose ps
```

The application uses five services:

| Service | Host Port |
|---|---:|
| Coordinator | 8000 |
| Participant A | 8001 |
| Participant B | 8002 |
| PostgreSQL A | 5433 |
| PostgreSQL B | 5434 |

### 5. Check Service Health

```powershell
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8001/health
Invoke-RestMethod http://localhost:8002/health
```

All three application services should report healthy.

### 6. Open API Documentation

FastAPI provides interactive Swagger documentation.

| Service | Swagger URL |
|---|---|
| Coordinator | http://localhost:8000/docs |
| Participant A | http://localhost:8001/docs |
| Participant B | http://localhost:8002/docs |

---

## 🧪 Testing

The project includes unit tests and integration tests.

### 1. Run Unit Tests

Activate the Python virtual environment and run:

```bash
pytest -v
```

The default pytest configuration excludes integration tests, which require running Docker services.

### 2. Run Integration Tests

Make sure all Docker services are running:

```bash
docker compose up -d
```

Run the integration tests:

```bash
pytest -m integration -v
```

The integration tests verify real distributed transaction execution using the Docker services.

**Test configuration:** The ABORT integration test uses the `PARTICIPANT_B_TEST_VOTE_NO=true` setting to simulate a NO vote. Restore it to `false` and recreate Participant B after testing.

### 3. Verified Results

| Test | Result |
|---|---|
| Unit tests | 26 passed |
| COMMIT integration | Passed |
| ABORT integration | Passed |
| Automatic recovery verification | Passed |

The recovery scenario was tested by making Participant B unavailable, submitting a transaction, restoring the participant, and verifying that the saved ABORT decision was eventually applied.

---

## 🔍 Failure Simulation

The project allows participant availability to be tested using Docker Compose.

### Stop Participant B

```bash
docker compose stop participant_b
```

### Start Participant B Again

```bash
docker compose start participant_b
```

### Check Participant B Health

```powershell
Invoke-RestMethod http://localhost:8002/health
```

### View Coordinator Logs

```bash
docker compose logs -f coordinator
```

### View All Service Logs

```bash
docker compose logs -f
```

This makes it possible to observe participant failures, pending decisions, and recovery activity.

---

## ⚠️ Implementation Scope and Limitations

This project is an educational implementation designed to demonstrate the core concepts of Two-Phase Commit and recovery.

- Participant PREPARED status is represented through application-level database state; the project does not use PostgreSQL's true database-level prepared transactions.
- The recovery mechanism retries pending operations but does not eliminate the classical blocking problem of Two-Phase Commit.
- Recovery depends on participants eventually becoming available.
- The implementation does not include production-grade distributed locking, leader election, or a complete crash-consistency protocol.
- Automatic recovery is designed for the project's demonstration scenarios, not as a production-ready distributed transaction manager.

---

