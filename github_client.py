import requests

from config import COMMENT_MARKER, GITHUB_TOKEN

API = "https://api.github.com"


def _headers(accept: str = "application/vnd.github+json") -> dict:
    headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def fetch_diff(pr_api_url: str) -> str:
    """Fetch the raw unified diff via the API (works for private repos, unlike diff_url)."""
    r = requests.get(pr_api_url, headers=_headers("application/vnd.github.v3.diff"), timeout=30)
    r.raise_for_status()
    return r.text


def upsert_comment(repo: str, pr_number: int, body: str) -> int:
    """Update the bot's existing comment on the PR, or create one. Returns the comment id."""
    base = f"{API}/repos/{repo}/issues"

    existing_id = None
    for page in range(1, 6):
        r = requests.get(
            f"{base}/{pr_number}/comments",
            headers=_headers(),
            params={"per_page": 100, "page": page},
            timeout=30,
        )
        r.raise_for_status()
        comments = r.json()
        for c in comments:
            if COMMENT_MARKER in (c.get("body") or ""):
                existing_id = c["id"]
                break
        if existing_id or len(comments) < 100:
            break

    if existing_id:
        r = requests.patch(f"{base}/comments/{existing_id}", headers=_headers(), json={"body": body}, timeout=30)
    else:
        r = requests.post(f"{base}/{pr_number}/comments", headers=_headers(), json={"body": body}, timeout=30)
    r.raise_for_status()
    return r.json()["id"]
