import os

from dotenv import load_dotenv

load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET", "")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://postgres:postgres@localhost:5432/cw-bot",
)

# PR actions that trigger an analysis
HANDLED_ACTIONS = {"opened", "synchronize", "reopened", "ready_for_review"}

# Hidden marker so the bot can find and update its own comment instead of spamming
COMMENT_MARKER = "<!-- context-weaver-report -->"
MAX_FILES_IN_TABLE = 25
