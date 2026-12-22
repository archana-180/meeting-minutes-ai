"""End-to-end processing pipeline run by the Celery worker.

Stages (each saves a checkpoint in storage/work/<meeting_id>/ so a failed job resumes where it stopped):
 1 preprocess -> 2 transcribe (Whisper) -> 3 diarize (pyannote) -> 4 align -> 5 summarise -> 6 extract -> 7 minutes
"""
import json
import logging
import traceback
from pathlib import Path

from action_extraction.extractor import extract_action_items
from ai_engine.chunking import build_chunks
from ai_engine.utils import free_memory, resolve_device
from audio_processing.preprocess import preprocess
from backend.config import settings
from database.models import (
    ActionItem, Decision, DiscussionPoint, Meeting, Minutes, ProcessingJob, Speaker, TranscriptSegment, utcnow,
)
from database.session import SessionLocal
from decision_extraction.extractor import extract_decisions
from minutes_generation.builder import generate_minutes
from transcript_alignment.aligner import align

log = logging.getLogger("mm")


class Progress:
    def __init__(self, db, job):
        self.db, self.job, self._last = db, job, -1.0

    def set(self, stage: str, pct: float) -> None:
        pct = round(min(max(pct, 0.0), 100.0), 1)
        if stage != self.job.stage or pct - self._last >= 1.0:
            self.job.stage, self.job.progress_pct, self._last = stage, pct, pct
            self.db.commit()


def _load(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _dump(p: Path, data) -> None:
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def run_pipeline(meeting_id: int, job_id: int) -> None:
    db = SessionLocal()
    try:
        _run(db, meeting_id, job_id)
    except Exception as exc:
        db.rollback()
        log.error("Pipeline failed for meeting %s\n%s", meeting_id, traceback.format_exc())
        job, meeting = db.get(ProcessingJob, job_id), db.get(Meeting, meeting_id)
        if job:
            job.status, job.error, job.finished_at = "failed", f"{type(exc).__name__}: {exc}"[:4000], utcnow()
        if meeting:
            meeting.status = "failed"
        db.commit()
    finally:
        db.close()


def _run(db, meeting_id: int, job_id: int) -> None:
    meeting, job = db.get(Meeting, meeting_id), db.get(ProcessingJob, job_id)
    audio = meeting.audio
    work = settings.work_dir / str(meeting_id)
    work.mkdir(parents=True, exist_ok=True)
    job.status, job.started_at, job.error, job.warning = "running", utcnow(), None, None
    meeting.status = "processing"
    db.commit()
    prog, device, warnings = Progress(db, job), resolve_device(), []
    log.info("Meeting %s: device=%s", meeting_id, device)

    # 1 ---- preprocess
    meta = _load(work / "meta.json")
    if not meta or not Path(meta["wav_path"]).exists():
        prog.set("preprocessing", 1)
        meta = preprocess(Path(audio.stored_path), work)
        _dump(work / "meta.json", meta)
    audio.processed_path, audio.playback_path, meeting.duration_sec = meta["wav_path"], meta["playback_path"], meta["duration"]
    db.commit()

    # 2 ---- transcribe
    tr = _load(work / "transcript.json")
    if tr is None:
        from transcription.whisper_transcriber import WhisperTranscriber

        t = WhisperTranscriber(settings.WHISPER_MODEL, device)
        tr = t.transcribe(meta["wav_path"], settings.WHISPER_LANGUAGE or None,
                          lambda f: prog.set("transcribing", 5 + 40 * f))
        t.unload()
        free_memory()
        _dump(work / "transcript.json", tr)
    if not tr["segments"]:
        raise RuntimeError("No speech was detected in this recording.")

    # 3 ---- diarize
    turns = _load(work / "diarization.json")
    if turns is None:
        if not settings.DIARIZATION_ENABLED:
            turns, note = [], "Speaker identification is disabled (DIARIZATION_ENABLED=false)."
        elif not settings.HF_TOKEN:
            turns, note = [], ("Speaker identification was skipped because HF_TOKEN is not set in .env, so everything "
                               "is attributed to one speaker. See README step 4, then use 'Reprocess'.")
        else:
            from speaker_diarization.diarizer import Diarizer

            prog.set("diarizing", 45)
            d = Diarizer(device)
            turns = d.diarize(meta["wav_path"], meeting.num_speakers, lambda f: prog.set("diarizing", 45 + 25 * f))
            d.unload()
            free_memory()
            note = None
        _dump(work / "diarization.json", turns)
        if note:
            _dump(work / "diarization_note.json", note)
    note = _load(work / "diarization_note.json")
    if note:
        warnings.append(note)

    # 4 ---- align + store transcript
    prog.set("aligning", 70)
    utts = align(tr["segments"], turns)
    _wipe_results(db, meeting_id)
    speakers = {}
    for u in utts:
        if u["speaker"] not in speakers:
            sp = Speaker(meeting_id=meeting_id, diarization_label=u["speaker"], display_name=f"Speaker {len(speakers) + 1}")
            db.add(sp)
            speakers[u["speaker"]] = sp
    db.flush()
    for i, u in enumerate(utts):
        db.add(TranscriptSegment(meeting_id=meeting_id, speaker_id=speakers[u["speaker"]].id, segment_index=i,
                                 start_sec=u["start"], end_sec=u["end"], text=u["text"], confidence=u["confidence"]))
    db.commit()
    names = {label: sp.display_name for label, sp in speakers.items()}
    named = [{**u, "speaker_name": names[u["speaker"]]} for u in utts]

    # 5 ---- summarise
    sm = _load(work / "summary.json")
    if sm is None:
        from summarization.summarizer import Summarizer, summarize_meeting

        prog.set("summarizing", 73)
        s = Summarizer(settings.SUMMARY_MODEL, device)
        sm = summarize_meeting(s, build_chunks(named, 550), lambda f: prog.set("summarizing", 73 + 12 * f))
        s.unload()
        free_memory()
        _dump(work / "summary.json", sm)

    # 6 ---- decisions + action items
    ex = _load(work / "extraction.json")
    if ex is None:
        from ai_engine.llm import LocalLLM

        prog.set("extracting", 85)
        chunks = build_chunks(named, 900)
        llm = LocalLLM(settings.LLM_MODEL, device)
        decisions = extract_decisions(llm, chunks, lambda f: prog.set("extracting", 85 + 6 * f))
        actions = extract_action_items(llm, chunks, meeting.meeting_date, lambda f: prog.set("extracting", 91 + 6 * f))
        llm.unload()
        free_memory()
        ex = {"decisions": decisions, "actions": actions}
        for a in ex["actions"]:
            a["deadline"] = a["deadline"].isoformat() if a.get("deadline") else None
        _dump(work / "extraction.json", ex)

    # 7 ---- minutes
    prog.set("generating minutes", 97)
    minutes = generate_minutes(sm["summary"], sm["discussion_points"], ex["decisions"], ex["actions"])
    by_name = {sp.display_name.lower(): sp.id for sp in speakers.values()}
    by_label = {label: sp.display_name for label, sp in speakers.items()}
    from datetime import date as _date

    db.add(Minutes(meeting_id=meeting_id, summary=minutes["summary"], version=1))
    for p in minutes["discussion_points"]:
        db.add(DiscussionPoint(meeting_id=meeting_id, text=p["text"], start_sec=p["start_sec"]))
    for d in minutes["decisions"]:
        db.add(Decision(meeting_id=meeting_id, text=d["text"], start_sec=d["start_sec"],
                        speaker_id=by_name.get((d.get("speaker") or "").lower())))
    for a in minutes["action_items"]:
        assignee = by_label.get(a.get("assignee"), a.get("assignee"))
        db.add(ActionItem(meeting_id=meeting_id, description=a["description"], assignee=assignee,
                          deadline=_date.fromisoformat(a["deadline"]) if a.get("deadline") else None,
                          deadline_text=a.get("deadline_text"), status="open", start_sec=a["start_sec"]))
    job.stage, job.progress_pct, job.status, job.finished_at = "completed", 100.0, "completed", utcnow()
    job.warning = " ".join(warnings) or None
    meeting.status = "completed"
    db.commit()


def _wipe_results(db, meeting_id: int) -> None:
    """Remove results of an earlier run (order matters because of foreign keys)."""
    for model in (ActionItem, Decision, DiscussionPoint, Minutes, TranscriptSegment, Speaker):
        db.query(model).filter(model.meeting_id == meeting_id).delete()
    db.flush()
