import hashlib
import hmac
import json
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request

from config import HANDLED_ACTIONS, WEBHOOK_SECRET
from db import init_db, save_analysis
from diff_parser import parse_diff
from github_client import fetch_diff, upsert_comment
from report import build_report
from risk import assess_pr

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("context-weaver")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # creates tables if they don't exist
    yield


app = FastAPI(title="Context Weaver Webhook Listener", lifespan=lifespan)


def verify_signature(body: bytes, signature: str | None) -> bool:
    if not WEBHOOK_SECRET:
        log.warning("GITHUB_WEBHOOK_SECRET not set — skipping signature verification (dev only!)")
        return True
    if not signature:
        return False
    expected = "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def process_pull_request(payload: dict) -> None:
    """Runs in the background: fetch diff -> parse -> score -> comment -> store."""
    pr = payload["pull_request"]
    repo = payload["repository"]["full_name"]
    number = pr["number"]
    log.info("Analyzing PR #%s in %s", number, repo)

    try:
        changes = parse_diff(fetch_diff(pr["url"]))
        risk = assess_pr(changes)
        comment_id = upsert_comment(repo, number, build_report(risk))
    except Exception:
        log.exception("Failed to analyze/comment on PR #%s in %s", number, repo)
        return

    log.info("PR #%s: %d files, risk=%s (score %s)", number, len(risk.files), risk.level, risk.score)

    try:
        save_analysis(
            repo,
            number,
            {
                "title": pr.get("title", ""),
                "author": pr["user"]["login"],
                "author_type": pr["user"].get("type", "User"),
                "head_sha": pr["head"]["sha"],
            },
            risk,
            comment_id,
        )
    except Exception:
        log.exception("Failed to store PR #%s in the database", number)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/webhook")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_github_event: str = Header(default=""),
    x_hub_signature_256: str | None = Header(default=None),
):
    body = await request.body()
    if not verify_signature(body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Invalid signature")

    if x_github_event == "ping":
        return {"status": "pong"}
    if x_github_event != "pull_request":
        return {"status": "ignored", "message": f"Event '{x_github_event}' ignored"}

    payload = json.loads(body)
    if payload.get("action") not in HANDLED_ACTIONS:
        return {"status": "ignored", "message": f"Action '{payload.get('action')}' ignored"}

    # Respond to GitHub immediately; do the heavy work in the background
    background_tasks.add_task(process_pull_request, payload)
    return {"status": "accepted", "pr": payload["pull_request"]["number"]}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
