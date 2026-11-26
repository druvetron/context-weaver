# 🧵 Context Weaver

![Context Weaver PR Report Example](bot-demo.png)

GitHub webhook bot that analyzes every PR diff, scores risk, stores metadata in Postgres, and posts (or updates) a context report comment on the PR.

## Run

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
docker compose up -d            # Postgres
cp .env.example .env            # then fill in values
python main.py                  # http://localhost:8000
ngrok http 8000                 # public URL for GitHub
```

## GitHub setup

1. **Token** (`GITHUB_TOKEN`): classic PAT with `repo` scope (or `public_repo` for public repos), or a fine-grained PAT with *Pull requests: Read* and *Issues: Read & write*.
2. **Webhook** (repo → Settings → Webhooks → Add):
   - Payload URL: `https://<ngrok-id>.ngrok-free.app/webhook` 
   - Content type: `application/json`
   - Secret: same as `GITHUB_WEBHOOK_SECRET`
   - Events: *Let me select* → **Pull requests** only
3. Open or push to a PR → the bot comments.

## Layout

| File | Role |
|---|---|
| `main.py` | FastAPI `/webhook`, signature check, background processing |
| `diff_parser.py` | Unified diff → per-file adds/deletes/line ranges |
| `risk.py` | Path rules + complexity + risky-pattern scan → High/Medium/Low |
| `report.py` | Markdown PR comment |
| `github_client.py` | Fetch diff, create/update comment |
| `db.py` | SQLModel tables `pull_requests`, `pr_files` |
| `test_core.py` | `pytest` for parser/risk/report |

## Tuning risk

Edit `RULES` and `SUSPICIOUS` in `risk.py`, and the thresholds at the bottom of `assess_pr`.
