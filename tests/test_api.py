import io
import time

from database.models import (ActionItem, Decision, DiscussionPoint, Meeting, Minutes, Speaker, TranscriptSegment)
from database.session import SessionLocal


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_register_login_me(client):
    r = client.post("/api/auth/register", json={"email": "x@y.co", "full_name": "X", "password": "abcdef"})
    assert r.status_code == 201
    assert client.post("/api/auth/register", json={"email": "X@y.co", "full_name": "X", "password": "abcdef"}).status_code == 409
    assert client.post("/api/auth/login", data={"username": "x@y.co", "password": "wrong"}).status_code == 401
    tok = client.post("/api/auth/login", data={"username": "x@y.co", "password": "abcdef"}).json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
    assert me["email"] == "x@y.co"
    assert client.get("/api/auth/me").status_code == 401


def test_validation(client):
    assert client.post("/api/auth/register", json={"email": "bad", "full_name": "X", "password": "abcdef"}).status_code == 422


def test_upload_rejects_wrong_type(client, auth, queued):
    r = client.post("/api/meetings", headers=auth, data={"title": "t"}, files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_upload_and_queue(client, auth, queued):
    r = client.post("/api/meetings", headers=auth, data={"title": "Weekly sync", "num_speakers": "2"},
                    files={"file": ("rec.mp3", b"ID3fake-audio-bytes", "audio/mpeg")})
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["status"] == "queued" and queued == [(m["id"], 1)] or queued[-1][0] == m["id"]
    st = client.get(f"/api/meetings/{m['id']}/status", headers=auth).json()
    assert st["job"]["status"] == "queued"
    assert client.get("/api/meetings", headers=auth).json()[0]["title"] == "Weekly sync"
    assert client.get(f"/api/meetings/{m['id']}/audio", headers=auth).content.startswith(b"ID3")
    tok = auth["Authorization"].split()[1]
    assert client.get(f"/api/meetings/{m['id']}/audio?token={tok}").status_code == 200  # <audio> tag style
    assert client.get(f"/api/meetings/{m['id']}/audio").status_code == 401


def test_queue_down_marks_failed(client, auth, monkeypatch):
    def boom(*a): raise ConnectionError("redis down")
    monkeypatch.setattr("backend.routers.meetings.enqueue_processing", boom)
    r = client.post("/api/meetings", headers=auth, data={"title": "q"}, files={"file": ("a.wav", b"RIFF", "audio/wav")})
    mid = r.json()["id"]
    st = client.get(f"/api/meetings/{mid}/status", headers=auth).json()
    assert st["status"] == "failed" and "Redis" in st["job"]["error"]


def _seed_completed(user_email="a@b.co"):
    from database.models import User
    from sqlalchemy import select
    db = SessionLocal()
    uid = db.scalar(select(User.id).where(User.email == user_email))
    m = Meeting(user_id=uid, title="Budget review", status="completed", duration_sec=600)
    db.add(m); db.flush()
    s1 = Speaker(meeting_id=m.id, diarization_label="SPEAKER_00", display_name="Speaker 1")
    s2 = Speaker(meeting_id=m.id, diarization_label="SPEAKER_01", display_name="Speaker 2")
    db.add_all([s1, s2]); db.flush()
    db.add_all([
        TranscriptSegment(meeting_id=m.id, speaker_id=s1.id, segment_index=0, start_sec=0, end_sec=30, text="Hello all."),
        TranscriptSegment(meeting_id=m.id, speaker_id=s2.id, segment_index=1, start_sec=30, end_sec=40, text="Hi."),
        Minutes(meeting_id=m.id, summary="We reviewed the budget.", version=1),
        DiscussionPoint(meeting_id=m.id, text="Budget overview", start_sec=0),
        Decision(meeting_id=m.id, text="Approve the Q3 budget", speaker_id=s1.id, start_sec=20),
        ActionItem(meeting_id=m.id, description="Send revised budget", assignee="Speaker 2", status="open", start_sec=35),
    ])
    db.commit(); mid = m.id; db.close()
    return mid


def test_detail_transcript_rename_edit_export(client, auth):
    mid = _seed_completed()
    d = client.get(f"/api/meetings/{mid}", headers=auth).json()
    assert d["minutes"]["summary"].startswith("We reviewed") and len(d["speakers"]) == 2
    assert d["speakers"][0]["talk_time_sec"] == 30.0
    sp2 = d["speakers"][1]["id"]

    tr = client.get(f"/api/meetings/{mid}/transcript", headers=auth).json()
    assert [t["speaker_name"] for t in tr] == ["Speaker 1", "Speaker 2"]

    # renaming a speaker propagates to the transcript and to matching action-item assignees
    r = client.patch(f"/api/meetings/{mid}/speakers/{sp2}", headers=auth, json={"display_name": "Ravi"})
    assert r.json()["display_name"] == "Ravi"
    assert client.get(f"/api/meetings/{mid}/transcript", headers=auth).json()[1]["speaker_name"] == "Ravi"
    assert client.get(f"/api/meetings/{mid}", headers=auth).json()["action_items"][0]["assignee"] == "Ravi"

    # editing minutes
    body = {"summary": "Edited summary", "discussion_points": [{"text": "New point", "start_sec": 5}],
            "decisions": [{"text": "Keep budget flat", "start_sec": 20}],
            "action_items": [{"description": "Call vendor", "assignee": "Ann", "deadline": "2025-04-01", "status": "done"}]}
    e = client.patch(f"/api/meetings/{mid}/minutes", headers=auth, json=body).json()
    assert e["minutes"]["summary"] == "Edited summary" and e["minutes"]["version"] == 2
    assert e["action_items"][0]["deadline"] == "2025-04-01" and e["decisions"][0]["text"] == "Keep budget flat"

    # exports
    pdf = client.post(f"/api/meetings/{mid}/export?format=pdf", headers=auth)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    docx = client.post(f"/api/meetings/{mid}/export?format=docx", headers=auth)
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
    assert client.post(f"/api/meetings/{mid}/export?format=exe", headers=auth).status_code == 422


def test_isolation_between_users(client, auth):
    mid = _seed_completed()
    client.post("/api/auth/register", json={"email": "o@t.co", "full_name": "O", "password": "abcdef"})
    tok = client.post("/api/auth/login", data={"username": "o@t.co", "password": "abcdef"}).json()["access_token"]
    other = {"Authorization": f"Bearer {tok}"}
    assert client.get(f"/api/meetings/{mid}", headers=other).status_code == 404
    assert client.delete(f"/api/meetings/{mid}", headers=other).status_code == 404


def test_delete_meeting(client, auth):
    mid = _seed_completed()
    assert client.delete(f"/api/meetings/{mid}", headers=auth).status_code == 204
    assert client.get(f"/api/meetings/{mid}", headers=auth).status_code == 404


def test_unicode_pdf_does_not_crash(tmp_path):
    from minutes_generation.builder import build_document
    from minutes_generation.exporters import export_docx, export_pdf
    doc = build_document({"title": "సమావేశం Meeting", "date": "2025-01-01", "duration_sec": 60},
                         [{"name": "రవి", "talk_time_sec": 10}],
                         {"summary": "సారాంశం <b>&</b>", "discussion_points": [], "decisions": [], "action_items": []})
    export_pdf(doc, tmp_path / "a.pdf"); export_docx(doc, tmp_path / "a.docx")
    assert (tmp_path / "a.pdf").stat().st_size > 500
