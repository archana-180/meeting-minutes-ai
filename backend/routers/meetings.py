import mimetypes
import re
import shutil
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.deps import get_current_user, get_current_user_header_or_query, get_db, get_owned_meeting
from backend.task_queue import enqueue_processing
from backend.schemas import (
    ActionOut, DecisionOut, MeetingDetail, MeetingOut, MinutesOut, MinutesUpdate, PointOut, SegmentOut,
    SpeakerOut, SpeakerUpdate, StatusOut,
)
from backend.services import minutes_payload, talk_time
from database.models import (
    ActionItem, AudioFile, Decision, DiscussionPoint, Export, Meeting, Minutes, ProcessingJob, User, utcnow,
)
from minutes_generation.exporters import export_docx, export_pdf

router = APIRouter(prefix="/api/meetings", tags=["meetings"])

ALLOWED_EXT = {".mp3", ".wav", ".m4a", ".mp4", ".ogg", ".flac", ".webm", ".aac", ".wma", ".mkv", ".opus"}


def _latest_job(meeting: Meeting) -> Optional[ProcessingJob]:
    return meeting.jobs[-1] if meeting.jobs else None


def _queue(db: Session, meeting: Meeting) -> ProcessingJob:
    job = ProcessingJob(meeting_id=meeting.id, status="queued", stage="queued", progress_pct=0.0)
    db.add(job)
    meeting.status = "queued"
    db.flush()
    try:
        job.celery_task_id = enqueue_processing(meeting.id, job.id)
    except Exception as exc:  # Redis down, etc.
        meeting.status = "failed"
        job.status = "failed"
        job.error = f"Could not reach the task queue. Is Redis running? ({type(exc).__name__}: {exc})"
    db.commit()
    return job


# ------------------------------------------------------------------ create / list
@router.post("", response_model=MeetingOut, status_code=201)
def create_meeting(
    title: str = Form(..., min_length=1, max_length=255),
    description: str = Form(""),
    meeting_date: Optional[date] = Form(None),
    num_speakers: Optional[int] = Form(None, ge=1, le=20),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXT))}")

    meeting = Meeting(
        user_id=user.id, title=title.strip(), description=description, meeting_date=meeting_date,
        num_speakers=num_speakers, status="queued",
    )
    db.add(meeting)
    db.flush()

    dest_dir = settings.audio_dir / str(meeting.id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"original{ext}"
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    try:
        with dest.open("wb") as out:
            while True:
                chunk = file.file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"File is larger than the {settings.MAX_UPLOAD_MB} MB limit")
                out.write(chunk)
        if size == 0:
            raise HTTPException(400, "The uploaded file is empty")
    except HTTPException:
        shutil.rmtree(dest_dir, ignore_errors=True)
        db.rollback()
        raise

    db.add(AudioFile(
        meeting_id=meeting.id, original_name=file.filename or dest.name, stored_path=str(dest),
        size_bytes=size, format=ext.lstrip("."),
    ))
    db.commit()
    _queue(db, meeting)
    db.refresh(meeting)
    return meeting


@router.get("", response_model=List[MeetingOut])
def list_meetings(q: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Meeting).where(Meeting.user_id == user.id).order_by(Meeting.created_at.desc())
    if q:
        stmt = stmt.where(Meeting.title.ilike(f"%{q}%"))
    return db.scalars(stmt).all()


# ------------------------------------------------------------------ detail
@router.get("/{meeting_id}", response_model=MeetingDetail)
def get_meeting(meeting_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _detail(get_owned_meeting(db, user, meeting_id))


def _detail(m: Meeting) -> MeetingDetail:
    tt = talk_time(m)
    job = _latest_job(m)
    base = MeetingOut.model_validate(m).model_dump()
    return MeetingDetail(
        **base,
        speakers=[SpeakerOut(id=s.id, diarization_label=s.diarization_label, display_name=s.display_name,
                             talk_time_sec=round(tt.get(s.id, 0.0), 1)) for s in m.speakers],
        minutes=MinutesOut.model_validate(m.minutes) if m.minutes else None,
        discussion_points=[PointOut.model_validate(x) for x in m.discussion_points],
        decisions=[DecisionOut.model_validate(x) for x in m.decisions],
        action_items=[ActionOut.model_validate(x) for x in m.action_items],
        job=_job_out(job) if job else None,
    )


def _job_out(job: ProcessingJob):
    from backend.schemas import JobOut
    return JobOut.model_validate(job)


@router.delete("/{meeting_id}", status_code=204)
def delete_meeting(meeting_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = get_owned_meeting(db, user, meeting_id)
    mid = m.id
    db.delete(m)
    db.commit()
    for base in (settings.audio_dir, settings.work_dir, settings.export_dir):
        shutil.rmtree(base / str(mid), ignore_errors=True)


@router.get("/{meeting_id}/status", response_model=StatusOut)
def get_status(meeting_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = get_owned_meeting(db, user, meeting_id)
    job = _latest_job(m)
    return StatusOut(meeting_id=m.id, status=m.status, job=_job_out(job) if job else None)


@router.post("/{meeting_id}/reprocess", response_model=StatusOut)
def reprocess(
    meeting_id: int,
    restart: bool = Query(False, description="true = discard saved intermediate results and start from scratch"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    m = get_owned_meeting(db, user, meeting_id)
    if m.status in ("queued", "processing") and (job := _latest_job(m)) and job.status in ("queued", "running"):
        raise HTTPException(409, "This meeting is already being processed")
    if restart:
        shutil.rmtree(settings.work_dir / str(m.id), ignore_errors=True)
    job = _queue(db, m)
    return StatusOut(meeting_id=m.id, status=m.status, job=_job_out(job))


# ------------------------------------------------------------------ transcript / audio
@router.get("/{meeting_id}/transcript", response_model=List[SegmentOut])
def get_transcript(meeting_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = get_owned_meeting(db, user, meeting_id)
    names = {s.id: s.display_name for s in m.speakers}
    return [
        SegmentOut(id=s.id, speaker_id=s.speaker_id, speaker_name=names.get(s.speaker_id, "Unknown"),
                   start_sec=s.start_sec, end_sec=s.end_sec, text=s.text)
        for s in m.segments
    ]


@router.get("/{meeting_id}/audio")
def get_audio(
    meeting_id: int, user: User = Depends(get_current_user_header_or_query), db: Session = Depends(get_db)
):
    """Streams the recording. Supports HTTP Range requests so the player can seek."""
    m = get_owned_meeting(db, user, meeting_id)
    af = m.audio
    path = af and (af.playback_path if af.playback_path and Path(af.playback_path).exists() else af.stored_path)
    if not path or not Path(path).exists():
        raise HTTPException(404, "Audio file not found")
    media = mimetypes.guess_type(path)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media)


# ------------------------------------------------------------------ editing
@router.patch("/{meeting_id}/minutes", response_model=MeetingDetail)
def update_minutes(
    meeting_id: int, body: MinutesUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    m = get_owned_meeting(db, user, meeting_id)
    if m.minutes is None:
        m.minutes = Minutes(meeting_id=m.id, summary="", version=0)
    if body.summary is not None:
        m.minutes.summary = body.summary
    if body.discussion_points is not None:
        m.discussion_points = [DiscussionPoint(meeting_id=m.id, text=p.text.strip(), start_sec=p.start_sec)
                               for p in body.discussion_points if p.text.strip()]
    if body.decisions is not None:
        valid = {s.id for s in m.speakers}
        m.decisions = [Decision(meeting_id=m.id, text=d.text.strip(), start_sec=d.start_sec,
                                speaker_id=d.speaker_id if d.speaker_id in valid else None)
                       for d in body.decisions if d.text.strip()]
    if body.action_items is not None:
        m.action_items = [ActionItem(meeting_id=m.id, description=a.description.strip(), assignee=a.assignee,
                                     deadline=a.deadline, deadline_text=a.deadline_text, status=a.status,
                                     start_sec=a.start_sec)
                          for a in body.action_items if a.description.strip()]
    m.minutes.version += 1
    m.minutes.edited_at = utcnow()
    db.commit()
    return _detail(m)


@router.patch("/{meeting_id}/speakers/{speaker_id}", response_model=SpeakerOut)
def rename_speaker(
    meeting_id: int, speaker_id: int, body: SpeakerUpdate,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    m = get_owned_meeting(db, user, meeting_id)
    sp = next((s for s in m.speakers if s.id == speaker_id), None)
    if not sp:
        raise HTTPException(404, "Speaker not found")
    old, new = sp.display_name, body.display_name.strip()
    sp.display_name = new
    for a in m.action_items:  # keep assignees in sync with the new name
        if a.assignee and a.assignee == old:
            a.assignee = new
    db.commit()
    return SpeakerOut(id=sp.id, diarization_label=sp.diarization_label, display_name=sp.display_name,
                      talk_time_sec=round(talk_time(m).get(sp.id, 0.0), 1))


# ------------------------------------------------------------------ export
@router.post("/{meeting_id}/export")
def export_minutes(
    meeting_id: int,
    format: str = Query("pdf", pattern="^(pdf|docx)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    m = get_owned_meeting(db, user, meeting_id)
    if m.status != "completed":
        raise HTTPException(409, "Minutes are not ready yet")
    payload = minutes_payload(db, m)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out = settings.export_dir / str(m.id) / f"minutes_{stamp}.{format}"
    out.parent.mkdir(parents=True, exist_ok=True)
    (export_pdf if format == "pdf" else export_docx)(payload, out)
    db.add(Export(meeting_id=m.id, format=format, file_path=str(out)))
    db.commit()
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", m.title).strip("_") or "meeting"
    media = "application/pdf" if format == "pdf" else \
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return FileResponse(out, media_type=media, filename=f"{slug}_minutes.{format}")
