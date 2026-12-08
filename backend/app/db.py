from sqlalchemy import inspect, text
from sqlmodel import Session, SQLModel, create_engine

from .config import DATABASE_URL

_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_args)


# columns added after the first release; added automatically to databases created by an older version
_ADDED = [
    ("subject", "course_id", "INTEGER"),
    ("question", "setup_sql", "TEXT NOT NULL DEFAULT ''"),
    ("invite", "course_id", "INTEGER"),
    ("interviewsession", "student_id", "INTEGER"),
    ("interviewsession", "course_id", "INTEGER"),
    ("interviewsession", "is_live_proctored", "INTEGER NOT NULL DEFAULT 0"),
    ("interviewsession", "scheduled_interview_id", "INTEGER"),
    ("interviewsession", "interviewer_name", "TEXT NOT NULL DEFAULT ''"),
    ("interviewsession", "live_code", "TEXT NOT NULL DEFAULT ''"),
    ("interviewsession", "live_question_id", "INTEGER"),
    ("interviewsession", "live_cursor_line", "INTEGER"),
    ("interviewsession", "live_cursor_col", "INTEGER"),
    ("interviewsession", "live_updated_at", "TEXT"),
    ("examresult", "ability_score", "REAL NOT NULL DEFAULT 0"),
    ("booking", "session_type", "TEXT NOT NULL DEFAULT 'mentor_chat'"),
    ("booking", "interview_session_id", "TEXT"),
    ("mentor", "password_hash", "TEXT NOT NULL DEFAULT ''"),
]


def init_db() -> None:
    from . import models  # noqa: F401  (registers tables)
    SQLModel.metadata.create_all(engine)
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, col, ddl in _ADDED:
            if insp.has_table(table) and col not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))


def get_db():
    with Session(engine) as session:
        yield session
