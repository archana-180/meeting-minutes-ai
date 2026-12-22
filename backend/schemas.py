from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=6, max_length=128)


class UserOut(ORM):
    id: int
    email: EmailStr
    full_name: str
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- meetings ----------
class JobOut(ORM):
    id: int
    stage: str
    progress_pct: float
    status: str
    error: Optional[str] = None
    warning: Optional[str] = None


class MeetingOut(ORM):
    id: int
    title: str
    description: str = ""
    meeting_date: Optional[date] = None
    status: str
    duration_sec: Optional[float] = None
    num_speakers: Optional[int] = None
    created_at: datetime


class StatusOut(BaseModel):
    meeting_id: int
    status: str
    job: Optional[JobOut] = None


class SpeakerOut(BaseModel):
    id: int
    diarization_label: str
    display_name: str
    talk_time_sec: float = 0.0


class SpeakerUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=100)


class SegmentOut(BaseModel):
    id: int
    speaker_id: Optional[int]
    speaker_name: str
    start_sec: float
    end_sec: float
    text: str


class PointIn(BaseModel):
    text: str = Field(min_length=1)
    start_sec: Optional[float] = None


class PointOut(PointIn, ORM):
    id: int


class DecisionIn(BaseModel):
    text: str = Field(min_length=1)
    speaker_id: Optional[int] = None
    start_sec: Optional[float] = None


class DecisionOut(DecisionIn, ORM):
    id: int


class ActionIn(BaseModel):
    description: str = Field(min_length=1)
    assignee: Optional[str] = None
    deadline: Optional[date] = None
    deadline_text: Optional[str] = None
    status: str = Field(default="open", pattern="^(open|done)$")
    start_sec: Optional[float] = None


class ActionOut(ActionIn, ORM):
    id: int


class MinutesOut(ORM):
    summary: str
    version: int
    edited_at: Optional[datetime] = None


class MinutesUpdate(BaseModel):
    """Any list that is provided REPLACES the stored list; omitted fields are left unchanged."""
    summary: Optional[str] = None
    discussion_points: Optional[List[PointIn]] = None
    decisions: Optional[List[DecisionIn]] = None
    action_items: Optional[List[ActionIn]] = None


class MeetingDetail(MeetingOut):
    speakers: List[SpeakerOut] = []
    minutes: Optional[MinutesOut] = None
    discussion_points: List[PointOut] = []
    decisions: List[DecisionOut] = []
    action_items: List[ActionOut] = []
    job: Optional[JobOut] = None
