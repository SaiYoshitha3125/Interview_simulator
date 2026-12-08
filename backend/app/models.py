from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, Column, event
from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now(timezone.utc)


class Course(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    description: str = ""
    icon: str = "📘"
    is_active: bool = True
    created_at: datetime = Field(default_factory=now)


class Student(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    email: str = Field(index=True, unique=True)
    password_hash: str
    is_active: bool = True
    created_at: datetime = Field(default_factory=now)


class Mentor(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    email: str = ""
    password_hash: str = ""
    bio: str = ""
    course_ids: List[int] = Field(default_factory=list, sa_column=Column(JSON))
    meeting_url: str = ""          # fixed room link; blank = a unique Jitsi room is generated per booking
    is_active: bool = True


class MentorSlot(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    mentor_id: int = Field(foreign_key="mentor.id", index=True)
    start_at: datetime = Field(index=True)   # UTC
    duration_min: int = 30
    booked: bool = False


class Booking(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    slot_id: int = Field(foreign_key="mentorslot.id", index=True)
    mentor_id: int = Field(index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    course_id: Optional[int] = None
    topic: str = ""
    session_type: str = "mentor_chat"       # mentor_chat | live_interview
    interview_session_id: Optional[str] = Field(default=None, index=True)
    status: str = "booked"          # booked | cancelled | completed
    meeting_link: str = ""
    created_at: datetime = Field(default_factory=now)
    cancelled_at: Optional[datetime] = None


class ScheduledInterview(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    join_code: str = Field(index=True, unique=True)
    student_id: Optional[int] = Field(default=None, foreign_key="student.id", index=True)
    candidate_name: str
    candidate_email: str = ""
    mentor_id: Optional[int] = Field(default=None, foreign_key="mentor.id", index=True)
    interviewer_name: str = ""
    course_id: int = Field(foreign_key="course.id", index=True)
    scheduled_at: datetime = Field(index=True)
    duration_min: int = 45
    max_questions: Optional[int] = None
    notes: str = ""
    status: str = "scheduled"       # scheduled | live | completed | cancelled
    session_id: Optional[str] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=now)


class ExamResult(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: str = Field(index=True, unique=True)
    student_id: Optional[int] = Field(default=None, index=True)
    student_name: str = ""
    student_email: str = ""
    course_id: Optional[int] = Field(default=None, index=True)
    course_name: str = ""
    score: float = 0.0               # headline 0-100 score (see settings: score_method)
    ability_score: float = 0.0       # 0-100 adaptive ability estimate (confidence-aware)
    grade: str = ""
    marks_obtained: float = 0.0      # sum of graded credit x marks per question
    marks_total: float = 0.0
    questions_answered: int = 0
    avg_tests_passed: float = 0.0    # percent
    duration_s: int = 0
    per_subject: List[Dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    finish_reason: str = ""
    completed_at: datetime = Field(default_factory=now)


class Subject(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    description: str = ""
    weight: float = 1.0            # blueprint weight w_k used by the item selector
    is_active: bool = True
    course_id: Optional[int] = Field(default=None, foreign_key="course.id", index=True)


class Question(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    subject_id: int = Field(foreign_key="subject.id", index=True)
    title: str
    prompt: str
    function_name: str
    starter_code: str = ""
    difficulty: float = 0.0        # b
    discrimination: float = 1.0    # a
    # [{"args": [...], "expected": ..., "edge": bool, "hidden": bool, "weight": float}]
    test_cases: List[Dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    compare: str = "exact"         # exact | sorted
    # {"recursion": bool, "max_loop_depth": int, "uses_any": [..], "forbid_any": [..]}
    approach_patterns: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    reference_loop_depth: Optional[int] = None
    secondary: List[Dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))  # [{"subject_id", "lambda"}]
    reference_solution: str = ""
    setup_sql: str = ""            # SQL questions: schema+data loaded into an in-memory SQLite db, passed as first argument
    is_active: bool = True
    version: int = 1
    updated_at: datetime = Field(default_factory=now)


class Invite(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    candidate_name: str = ""
    candidate_email: str = ""
    role_label: str = ""
    subject_weights: Dict[str, float] = Field(default_factory=dict, sa_column=Column(JSON))  # {subject_id: weight}
    max_questions: Optional[int] = None
    course_id: Optional[int] = None
    used: bool = False
    created_at: datetime = Field(default_factory=now)


class InterviewSession(SQLModel, table=True):
    id: str = Field(primary_key=True)
    access_token: str
    candidate_name: str
    candidate_email: str = ""
    invite_code: Optional[str] = None
    student_id: Optional[int] = Field(default=None, index=True)
    course_id: Optional[int] = None
    status: str = "active"         # active | completed
    started_at: datetime = Field(default_factory=now)
    ended_at: Optional[datetime] = None
    n_max: int = 12
    weights: Dict[str, float] = Field(default_factory=dict, sa_column=Column(JSON))
    settings_snapshot: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    bank_hash: str = ""
    header: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    header_hash: str = ""
    head_hash: str = ""
    signature: str = ""
    current_question_id: Optional[int] = None
    is_live_proctored: bool = False
    scheduled_interview_id: Optional[int] = Field(default=None, index=True)
    interviewer_name: str = ""
    live_code: str = ""
    live_question_id: Optional[int] = None
    live_cursor_line: Optional[int] = None
    live_cursor_col: Optional[int] = None
    live_updated_at: Optional[datetime] = None


class ChatMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    room_id: str = Field(index=True)
    sender_role: str                 # candidate | interviewer
    sender_name: str
    text: str
    created_at: datetime = Field(default_factory=now)


class Submission(SQLModel, table=True):          # append-only
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    question_id: int
    subject_id: int
    code: str = ""
    verdict: str = ""
    test_results: List[Dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    feature_vector: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    behavioral_signals: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    graded_response: float = 0.0
    omega: float = 1.0
    created_at: datetime = Field(default_factory=now)


class BeliefState(SQLModel, table=True):         # append-only
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    subject_id: int
    mu: float
    sigma: float
    variance: float = 1.0
    submission_id: Optional[int] = None
    created_at: datetime = Field(default_factory=now)


class LedgerEvent(SQLModel, table=True):         # append-only, hash-chained
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    seq: int
    type: str
    payload: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    prev_hash: str
    hash: str


class Setting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: Any = Field(default=None, sa_column=Column(JSON))


class ResumeProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="student.id", index=True, unique=True)
    filename: str = ""
    raw_text: str = ""
    claimed_skills: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    subject_weights: Dict[str, float] = Field(default_factory=dict, sa_column=Column(JSON))
    profile: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=now)


class CodeSnapshot(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    question_id: Optional[int] = None
    seq: int = 0
    elapsed_s: float = 0.0
    language: str = "python"
    event_type: str = "edit"          # edit | run | submit
    code: str = ""
    created_at: datetime = Field(default_factory=now)


class PeerRoom(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    host_student_id: int = Field(foreign_key="student.id", index=True)
    guest_student_id: Optional[int] = Field(default=None, foreign_key="student.id", index=True)
    course_id: int = Field(foreign_key="course.id", index=True)
    interview_session_id: Optional[str] = Field(default=None, index=True)
    status: str = "waiting"           # waiting | live | completed
    created_at: datetime = Field(default_factory=now)


class AuditLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    actor_role: str = "admin"         # admin | mentor | system
    actor_name: str = ""
    action: str = Field(index=True)
    target: str = ""
    detail: Dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=now)


def _forbid(mapper, connection, target):
    raise ValueError(f"{type(target).__name__} rows are append-only and cannot be modified or deleted")


for _model in (Submission, BeliefState, LedgerEvent):
    event.listen(_model, "before_update", _forbid)
    event.listen(_model, "before_delete", _forbid)
