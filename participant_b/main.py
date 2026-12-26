
import os

from shared.participant import create_participant_app

app = create_participant_app(
    participant_name="participant_b",
    database_url=os.getenv("DATABASE_B_URL"),
)
