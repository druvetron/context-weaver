from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, Session, SQLModel, create_engine, delete, select

from config import DATABASE_URL
from risk import PRRisk
from sqlalchemy import BigInteger, Column, UniqueConstraint #added after out or range error

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PullRequest(SQLModel, table=True):
    __tablename__ = "pull_requests"
    __table_args__ = (UniqueConstraint("repo", "pr_number"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    repo: str = Field(index=True)
    pr_number: int = Field(index=True)
    title: str = ""
    author: str = Field(default="", index=True)
    author_type: str = "User"  # GitHub account type: "User" | "Bot"
    head_sha: str = ""
    files_changed: int = 0
    additions: int = 0
    deletions: int = 0
    risk_score: float = 0.0
    risk_level: str = "low"
    #
    comment_id: Optional[int] = Field(default=None, sa_column=Column(BigInteger))
    #
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class PRFile(SQLModel, table=True):
    __tablename__ = "pr_files"

    id: Optional[int] = Field(default=None, primary_key=True)
    pr_id: int = Field(foreign_key="pull_requests.id", index=True)
    path: str
    status: str = "modified"
    area: str = ""
    additions: int = 0
    deletions: int = 0
    risk_level: str = "low"
    risk_score: float = 0.0


def init_db() -> None:
    SQLModel.metadata.create_all(engine)


def save_analysis(repo: str, pr_number: int, meta: dict, risk: PRRisk, comment_id: Optional[int]) -> None:
    """Insert or update the PR row (one per repo+number) and replace its file rows."""
    with Session(engine) as session:
        pr = session.exec(
            select(PullRequest).where(PullRequest.repo == repo, PullRequest.pr_number == pr_number)
        ).first()
        if pr is None:
            pr = PullRequest(repo=repo, pr_number=pr_number)

        pr.title = meta.get("title", "")
        pr.author = meta.get("author", "")
        pr.author_type = meta.get("author_type", "User")
        pr.head_sha = meta.get("head_sha", "")
        pr.files_changed = len(risk.files)
        pr.additions = risk.additions
        pr.deletions = risk.deletions
        pr.risk_score = risk.score
        pr.risk_level = risk.level
        pr.comment_id = comment_id
        pr.updated_at = _now()
        session.add(pr)
        session.commit()
        session.refresh(pr)

        session.exec(delete(PRFile).where(PRFile.pr_id == pr.id))
        for f in risk.files:
            session.add(
                PRFile(
                    pr_id=pr.id,
                    path=f.path,
                    status=f.change.status,
                    area=f.area,
                    additions=f.change.additions,
                    deletions=f.change.deletions,
                    risk_level=f.level,
                    risk_score=f.score,
                )
            )
        session.commit()
