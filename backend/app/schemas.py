from typing import Any, Dict, List, Optional

import re

from pydantic import BaseModel, Field, field_validator


class LoginIn(BaseModel):
    username: str
    password: str


class SessionStart(BaseModel):
    name: str = Field(default="", max_length=120)
    email: str = ""
    invite_code: Optional[str] = None
    course_id: Optional[int] = None


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=200)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL.match(v):
            raise ValueError("Enter a valid email address")
        return v


class StudentLoginIn(BaseModel):
    email: str
    password: str


class ExamStart(BaseModel):
    course_id: int
    use_resume_weights: bool = True


class MentorLoginIn(BaseModel):
    email: str
    password: str


class PeerRoomIn(BaseModel):
    course_id: int


class ResumeTextIn(BaseModel):
    filename: str = "resume.txt"
    text: str = Field(min_length=10, max_length=40_000)


class BookingIn(BaseModel):
    slot_id: int
    topic: str = Field(default="", max_length=300)
    course_id: Optional[int] = None
    session_type: str = "mentor_chat"

    @field_validator("session_type")
    @classmethod
    def _stype(cls, v: str) -> str:
        if v not in ("mentor_chat", "live_interview"):
            raise ValueError("session_type must be 'mentor_chat' or 'live_interview'")
        return v


class ChatMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class CodeSnapshotIn(BaseModel):
    question_id: Optional[int] = None
    code: str = Field(default="", max_length=50_000)
    cursor_line: Optional[int] = None
    cursor_col: Optional[int] = None


class ScheduledInterviewIn(BaseModel):
    student_id: Optional[int] = None
    candidate_name: str = Field(default="", max_length=120)
    candidate_email: str = Field(default="", max_length=200)
    mentor_id: Optional[int] = None
    interviewer_name: str = Field(default="", max_length=120)
    course_id: int
    scheduled_at: str
    duration_min: int = Field(default=45, ge=15, le=240)
    max_questions: Optional[int] = Field(default=None, ge=1, le=60)
    notes: str = Field(default="", max_length=500)


class ScheduledInterviewUpdate(BaseModel):
    status: Optional[str] = None
    scheduled_at: Optional[str] = None
    duration_min: Optional[int] = Field(default=None, ge=15, le=240)
    interviewer_name: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=500)


class CourseIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = ""
    icon: str = "📘"
    is_active: bool = True


class MentorIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = ""
    password: str = ""
    bio: str = ""
    course_ids: List[int] = []
    meeting_url: str = ""
    is_active: bool = True


class SlotsBatchIn(BaseModel):
    starts: List[str] = Field(min_length=1, max_length=400)   # ISO timestamps (UTC)
    duration_min: int = Field(default=30, ge=10, le=240)


class BookingUpdate(BaseModel):
    status: str


class Telemetry(BaseModel):
    duration_s: float = 0
    pause_ms_max: float = 0
    edit_count: int = 0
    paste_chars: int = 0
    paste_events: int = 0
    focus_losses: int = 0
    runs_before_submit: int = 0
    backspace_count: int = 0
    time_to_first_edit_s: float = 0
    avg_pause_ms: float = 0
    burst_chars_max: int = 0
    fullscreen_exits: int = 0
    visibility_switches: int = 0
    webcam_presence_pct: Optional[float] = None
    voice_transcript: str = ""
    voice_duration_s: float = 0


class CalibrationApplyItem(BaseModel):
    question_id: int
    difficulty: float = Field(ge=-4, le=4)
    discrimination: float = Field(gt=0.05, le=4)


class CalibrationApplyIn(BaseModel):
    items: List[CalibrationApplyItem] = Field(min_length=1)


class RunIn(BaseModel):
    question_id: int
    code: str = Field(max_length=50_000)
    language: str = "python"


class SubmitIn(RunIn):
    telemetry: Telemetry = Telemetry()


class SubjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = ""
    weight: float = Field(default=1.0, ge=0, le=100)
    is_active: bool = True
    course_id: Optional[int] = None


class TestCaseIn(BaseModel):
    args: List[Any]
    expected: Any = Field(...)
    edge: bool = False
    hidden: bool = False
    weight: Optional[float] = Field(default=None, gt=0)
    setup_sql: Optional[str] = None


class QuestionIn(BaseModel):
    subject_id: int
    title: str = Field(min_length=1, max_length=200)
    prompt: str
    function_name: str
    starter_code: str = ""
    difficulty: float = Field(default=0.0, ge=-4, le=4)
    discrimination: float = Field(default=1.0, gt=0, le=4)
    test_cases: List[TestCaseIn] = Field(min_length=1)
    compare: str = "exact"
    approach_patterns: Dict[str, Any] = {}
    reference_loop_depth: Optional[int] = Field(default=None, ge=0)
    secondary: List[Dict[str, Any]] = []
    reference_solution: str = ""
    setup_sql: str = ""
    is_active: bool = True

    @field_validator("function_name")
    @classmethod
    def _ident(cls, v: str) -> str:
        if not v.isidentifier():
            raise ValueError("function_name must be a valid Python identifier")
        return v

    @field_validator("compare")
    @classmethod
    def _cmp(cls, v: str) -> str:
        if v not in ("exact", "sorted"):
            raise ValueError("compare must be 'exact' or 'sorted'")
        return v


class InviteIn(BaseModel):
    candidate_name: str = ""
    candidate_email: str = ""
    role_label: str = ""
    subject_weights: Dict[str, float] = {}
    max_questions: Optional[int] = Field(default=None, ge=1, le=60)
    course_id: Optional[int] = None


class ImportIn(BaseModel):
    courses: List[Dict[str, Any]] = []
    subjects: List[Dict[str, Any]] = []
    questions: List[Dict[str, Any]] = []
    settings: Dict[str, Any] = {}
