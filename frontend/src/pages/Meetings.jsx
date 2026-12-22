import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { errMsg } from "../api.js";
import StatusBadge from "../components/StatusBadge.jsx";
import { fmtDate, fmtDuration } from "../utils.js";

export default function Meetings() {
  const [rows, setRows] = useState([]);
  const [q, setQ] = useState("");
  const [err, setErr] = useState("");

  const load = (query = q) =>
    api.get("/api/meetings", { params: query ? { q: query } : {} }).then((r) => setRows(r.data)).catch((e) => setErr(errMsg(e)));
  useEffect(() => { load(""); }, []);
  useEffect(() => { const t = setTimeout(() => load(q), 250); return () => clearTimeout(t); }, [q]);

  async function remove(m) {
    if (!window.confirm(`Delete "${m.title}", its recording and all its minutes? This cannot be undone.`)) return;
    try { await api.delete(`/api/meetings/${m.id}`); load(); } catch (e) { setErr(errMsg(e)); }
  }

  return (
    <>
      <h1>Meeting history</h1>
      <input className="search" placeholder="Search by title" value={q} onChange={(e) => setQ(e.target.value)} />
      {err && <div className="alert alert-error">{err}</div>}
      <div className="panel table-wrap">
        <table>
          <thead><tr><th>Title</th><th>Date</th><th>Length</th><th>Status</th><th /></tr></thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.id}>
                <td><Link to={`/meetings/${m.id}`}>{m.title}</Link></td>
                <td>{fmtDate(m.meeting_date || m.created_at)}</td>
                <td>{fmtDuration(m.duration_sec)}</td>
                <td><StatusBadge status={m.status} /></td>
                <td className="right"><button className="link danger" onClick={() => remove(m)}>Delete</button></td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan="5" className="muted">{q ? "No meetings match your search." : "No meetings yet."}</td></tr>}
          </tbody>
        </table>
      </div>
    </>
  );
}
