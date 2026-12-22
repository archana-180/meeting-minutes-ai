import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api, { errMsg } from "../api.js";
import StatusBadge from "../components/StatusBadge.jsx";
import { fmtDate, fmtDuration } from "../utils.js";

export default function Dashboard() {
  const nav = useNavigate();
  const [meetings, setMeetings] = useState([]);
  const [form, setForm] = useState({ title: "", description: "", meeting_date: "", num_speakers: "" });
  const [file, setFile] = useState(null);
  const [pct, setPct] = useState(null);
  const [err, setErr] = useState("");

  const load = () => api.get("/api/meetings").then((r) => setMeetings(r.data)).catch((e) => setErr(errMsg(e)));
  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, []);

  const active = meetings.filter((m) => m.status === "queued" || m.status === "processing").length;
  const ready = meetings.filter((m) => m.status === "completed");
  const hours = ready.reduce((s, m) => s + (m.duration_sec || 0), 0) / 3600;

  async function upload(e) {
    e.preventDefault();
    if (!file) return setErr("Choose an audio or video file first.");
    setErr(""); setPct(0);
    const fd = new FormData();
    fd.append("title", form.title);
    if (form.description) fd.append("description", form.description);
    if (form.meeting_date) fd.append("meeting_date", form.meeting_date);
    if (form.num_speakers) fd.append("num_speakers", form.num_speakers);
    fd.append("file", file);
    try {
      const { data } = await api.post("/api/meetings", fd, {
        onUploadProgress: (p) => setPct(Math.round((p.loaded * 100) / (p.total || file.size))),
      });
      nav(`/meetings/${data.id}`);
    } catch (ex) {
      setErr(errMsg(ex)); setPct(null);
    }
  }

  return (
    <>
      <h1>Dashboard</h1>
      <div className="stats">
        <div><strong>{meetings.length}</strong><span>meetings</span></div>
        <div><strong>{ready.length}</strong><span>with minutes ready</span></div>
        <div><strong>{active}</strong><span>being processed</span></div>
        <div><strong>{hours.toFixed(1)}</strong><span>hours transcribed</span></div>
      </div>

      <div className="grid-2">
        <form className="panel" onSubmit={upload}>
          <h2>New meeting</h2>
          <label>Title<input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Weekly product sync" /></label>
          <label>Description <span className="muted">(optional)</span>
            <textarea rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
          <div className="row">
            <label>Meeting date<input type="date" value={form.meeting_date} onChange={(e) => setForm({ ...form, meeting_date: e.target.value })} /></label>
            <label>Number of speakers <span className="muted">(if known)</span>
              <input type="number" min="1" max="20" value={form.num_speakers} onChange={(e) => setForm({ ...form, num_speakers: e.target.value })} /></label>
          </div>
          <label>Recording
            <input type="file" accept="audio/*,video/mp4,video/webm,.mkv,.m4a,.opus" onChange={(e) => setFile(e.target.files[0] || null)} />
          </label>
          {pct !== null && <div className="bar"><div style={{ width: `${pct}%` }} /></div>}
          {err && <div className="alert alert-error">{err}</div>}
          <button className="btn primary" disabled={pct !== null}>{pct !== null ? `Uploading ${pct}%` : "Upload and generate minutes"}</button>
        </form>

        <div className="panel">
          <h2>Recent meetings</h2>
          {meetings.length === 0 && <p className="muted">No meetings yet. Upload a recording to generate your first minutes.</p>}
          <ul className="list">
            {meetings.slice(0, 6).map((m) => (
              <li key={m.id}>
                <Link to={`/meetings/${m.id}`}>{m.title}</Link>
                <span className="muted small">{fmtDate(m.meeting_date || m.created_at)} - {fmtDuration(m.duration_sec)}</span>
                <StatusBadge status={m.status} />
              </li>
            ))}
          </ul>
          {meetings.length > 6 && <Link to="/meetings">See all meetings</Link>}
        </div>
      </div>
    </>
  );
}
