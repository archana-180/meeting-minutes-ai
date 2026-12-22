"""Tests the pipeline's orchestration, checkpointing and database persistence.
The three heavy models are replaced by tiny stand-ins HERE ONLY (so the test needs no GPU / downloads);
the real models are used when the app runs."""
import sys
import types

from sqlalchemy import select

from database.models import ActionItem, Decision, Meeting, ProcessingJob, TranscriptSegment, User
from database.session import SessionLocal, init_db


def _words(text, start):
    return [{"word": " " + w, "start": start + i * 0.4, "end": start + i * 0.4 + 0.35, "prob": 0.9}
            for i, w in enumerate(text.split())]


def test_pipeline_end_to_end_and_resume(monkeypatch, tmp_path):
    import ai_engine.pipeline as pl
    from backend.config import settings

    init_db()
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"x")
    monkeypatch.setattr(pl, "preprocess", lambda src, out: {"wav_path": str(wav), "playback_path": str(wav), "duration": 42.0})
    monkeypatch.setattr(settings, "HF_TOKEN", "")  # -> diarization skipped with a visible warning

    calls = {"whisper": 0}

    class FakeWhisper:
        def __init__(self, *a): pass
        def transcribe(self, path, language=None, progress_cb=None):
            calls["whisper"] += 1
            progress_cb and progress_cb(1.0)
            t1, t2 = "We decided to launch the beta in March.", "I'll send the budget by Friday."
            return {"language": "en", "duration": 42.0, "segments": [
                {"start": 0.0, "end": 3.0, "text": t1, "words": _words(t1, 0.0)},
                {"start": 6.0, "end": 8.0, "text": t2, "words": _words(t2, 6.0)}]}
        def unload(self): pass

    class FakeSummarizer:
        def __init__(self, *a): pass
        def summarize(self, text, a=0, b=0): return "Short summary."
        def reduce(self, pieces): return "Overall summary."
        def unload(self): pass

    class FakeLLM:
        def __init__(self, *a): pass
        def ask_json(self, system, user, retries=1):
            if "ACTION ITEMS" not in system:
                return [{"decision": "Launch the beta in March", "speaker": "Speaker 1", "time": "00:00:01"}]
            return [{"task": "Send the budget", "assignee": "Speaker 1", "deadline": "by Friday", "time": "00:00:07"}]
        def unload(self): pass

    for name, cls_name, cls in (("transcription.whisper_transcriber", "WhisperTranscriber", FakeWhisper),
                                ("ai_engine.llm", "LocalLLM", FakeLLM)):
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(**{cls_name: cls}))
    import summarization.summarizer as real_sum
    monkeypatch.setattr(real_sum, "Summarizer", FakeSummarizer)

    db = SessionLocal()
    user = User(email="p@p.co", full_name="P", password_hash="x")
    db.add(user); db.flush()
    m = Meeting(user_id=user.id, title="Pipe", status="queued")
    db.add(m); db.flush()
    from database.models import AudioFile
    db.add(AudioFile(meeting_id=m.id, original_name="a.mp3", stored_path=str(wav)))
    job = ProcessingJob(meeting_id=m.id)
    db.add(job); db.commit()
    mid, jid = m.id, job.id

    pl.run_pipeline(mid, jid)
    db.expire_all()
    m, job = db.get(Meeting, mid), db.get(ProcessingJob, jid)
    assert job.status == "completed", job.error
    assert m.status == "completed" and m.duration_sec == 42.0
    assert "HF_TOKEN" in job.warning
    assert len(m.segments) == 2 and len(m.speakers) == 1
    assert m.minutes.summary == "Overall summary."
    assert [d.text for d in m.decisions] == ["Launch the beta in March"]
    ai = m.action_items[0]
    assert ai.description == "Send the budget" and ai.assignee == "Speaker 1" and ai.deadline is not None

    # a second run resumes from the saved checkpoints: Whisper is NOT called again, and no duplicate rows appear
    job2 = ProcessingJob(meeting_id=mid); db.add(job2); db.commit()
    pl.run_pipeline(mid, job2.id)
    db.expire_all()
    assert calls["whisper"] == 1
    assert db.query(TranscriptSegment).filter_by(meeting_id=mid).count() == 2
    assert db.query(Decision).filter_by(meeting_id=mid).count() == 1
    assert db.query(ActionItem).filter_by(meeting_id=mid).count() == 1


def test_pipeline_failure_is_recorded(monkeypatch):
    import ai_engine.pipeline as pl
    init_db()
    monkeypatch.setattr(pl, "preprocess", lambda s, o: (_ for _ in ()).throw(RuntimeError("ffmpeg missing")))
    db = SessionLocal()
    user = User(email="f@f.co", full_name="F", password_hash="x"); db.add(user); db.flush()
    m = Meeting(user_id=user.id, title="Bad", status="queued"); db.add(m); db.flush()
    from database.models import AudioFile
    db.add(AudioFile(meeting_id=m.id, original_name="a", stored_path="/nope"))
    job = ProcessingJob(meeting_id=m.id); db.add(job); db.commit()
    pl.run_pipeline(m.id, job.id)
    db.expire_all()
    assert db.get(ProcessingJob, job.id).status == "failed" and "ffmpeg missing" in db.get(ProcessingJob, job.id).error
    assert db.get(Meeting, m.id).status == "failed"
