import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api, { API_URL, errMsg } from "../api.js";
import StatusBadge from "../components/StatusBadge.jsx";
import { fmtDate, fmtDuration, fmtTime, SPEAKER_COLORS, STAGE_LABELS } from "../utils.js";

const fromDetail = (d) => ({
  summary: d.minutes?.summary || "",
  discussion_points: d.discussion_points.map((p) => ({ text: p.text, start_sec: p.start_sec })),
  decisions: d.decisions.map((x) => ({ text: x.text, speaker_id: x.speaker_id, start_sec: x.start_sec })),
  action_items: d.action_items.map((a) => ({
    description: a.description, assignee: a.assignee, deadline: a.deadline, deadline_text: a.deadline_text,
    status: a.status, start_sec: a.start_sec,
  })),
});

export default function MeetingDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const audioRef = useRef(null);
  const rowRefs = useRef({});
  const [d, setD] = useState(null);
  const [segs, setSegs] = useState([]);
  const [draft, setDraft] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [tab, setTab] = useState("minutes");
  const [now, setNow] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [follow, setFollow] = useState(true);
  const [err, setErr] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");

  const loadAll = useCallback(async () => {
    try {
      const { data } = await api.get(`/api/meetings/${id}`);
      setD(data);
      if (data.status === "completed") {
        const t = await api.get(`/api/meetings/${id}/transcript`);
        setSegs(t.data);
        setDraft(fromDetail(data));
        setDirty(false);
      }
    } catch (e) { setErr(errMsg(e)); }
  }, [id]);

  useEffect(() => { loadAll(); }, [loadAll]);

  // Poll while the worker is busy.
  const status = d?.status;
  useEffect(() => {
    if (status !== "queued" && status !== "processing") return;
    const t = setInterval(async () => {
      try {
        const { data } = await api.get(`/api/meetings/${id}/status`);
        setD((prev) => ({ ...prev, status: data.status, job: data.job }));
        if (data.status === "completed" || data.status === "failed") loadAll();
      } catch (e) { setErr(errMsg(e)); }
    }, 2500);
    return () => clearInterval(t);
  }, [status, id, loadAll]);

  const colorOf = useMemo(() => {
    const map = {};
    (d?.speakers || []).forEach((s, i) => { map[s.id] = SPEAKER_COLORS[i % SPEAKER_COLORS.length]; });
    return (sid) => map[sid] || "#667085";
  }, [d?.speakers]);

  const activeIdx = useMemo(() => {
    let a = -1;
    for (let i = 0; i < segs.length; i++) { if (segs[i].start_sec <= now + 0.05) a = i; else break; }
    return a;
  }, [segs, now]);

  useEffect(() => {
    if (follow && playing && activeIdx >= 0) rowRefs.current[activeIdx]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [activeIdx, follow, playing]);

  const seek = (t) => {
    const a = audioRef.current;
    if (!a || t == null) return;
    a.currentTime = t;
    a.play().catch(() => {});
  };

  const edit = (fn) => { setDraft((p) => fn(structuredClone(p))); setDirty(true); };

  async function save() {
    setBusy("save"); setErr(""); setNote("");
    try {
      const { data } = await api.patch(`/api/meetings/${id}/minutes`, draft);
      setD(data); setDraft(fromDetail(data)); setDirty(false); setNote("Changes saved.");
    } catch (e) { setErr(errMsg(e)); } finally { setBusy(""); }
  }

  async function exportAs(fmt) {
    setErr(""); setNote("");
    try {
      if (dirty) await save();
      setBusy(fmt);
      const r = await api.post(`/api/meetings/${id}/export`, null, { params: { format: fmt }, responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url; a.download = `${d.title.replace(/[^\w.-]+/g, "_")}_minutes.${fmt}`;
      document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
    } catch (e) {
      // blob error bodies need decoding
      if (e.response?.data instanceof Blob) {
        try { setErr(JSON.parse(await e.response.data.text()).detail); } catch { setErr("Export failed."); }
      } else setErr(errMsg(e));
    } finally { setBusy(""); }
  }

  async function reprocess(restart) {
    const msg = restart
      ? "Start over from the beginning? Speaker names and your edits will be replaced."
      : "Retry processing? Finished steps are reused.";
    if (d.status === "completed" && !window.confirm("Reprocess this meeting? Your edits and speaker names will be replaced.")) return;
    if (d.status !== "completed" && restart && !window.confirm(msg)) return;
    try {
      await api.post(`/api/meetings/${id}/reprocess`, null, { params: { restart } });
      setSegs([]); setDraft(null); await loadAll();
    } catch (e) { setErr(errMsg(e)); }
  }

  async function renameSpeaker(sp, name) {
    name = name.trim();
    if (!name || name === sp.display_name) return;
    try {
      await api.patch(`/api/meetings/${id}/speakers/${sp.id}`, { display_name: name });
      const old = sp.display_name;
      setD((p) => ({ ...p, speakers: p.speakers.map((s) => (s.id === sp.id ? { ...s, display_name: name } : s)) }));
      setSegs((p) => p.map((s) => (s.speaker_id === sp.id ? { ...s, speaker_name: name } : s)));
      setDraft((p) => p && ({ ...p, action_items: p.action_items.map((a) => (a.assignee === old ? { ...a, assignee: name } : a)) }));
    } catch (e) { setErr(errMsg(e)); }
  }

  async function remove() {
    if (!window.confirm(`Delete "${d.title}" and its recording? This cannot be undone.`)) return;
    try { await api.delete(`/api/meetings/${id}`); nav("/meetings"); } catch (e) { setErr(errMsg(e)); }
  }

  if (!d) return err ? <div className="alert alert-error">{err}</div> : <p className="center-note">Loading...</p>;
  const job = d.job;
  const token = localStorage.getItem("token");

  const header = (
    <div className="detail-head">
      <div>
        <h1>{d.title}</h1>
        <p className="muted">
          {fmtDate(d.meeting_date || d.created_at)} - {fmtDuration(d.duration_sec)} <StatusBadge status={d.status} />
        </p>
        {d.description && <p>{d.description}</p>}
      </div>
      {d.status === "completed" && (
        <div className="actions">
          <button className="btn" disabled={!!busy} onClick={() => exportAs("pdf")}>{busy === "pdf" ? "Exporting..." : "Export PDF"}</button>
          <button className="btn" disabled={!!busy} onClick={() => exportAs("docx")}>{busy === "docx" ? "Exporting..." : "Export Word"}</button>
          <button className="btn" onClick={() => reprocess(true)}>Reprocess</button>
          <button className="btn danger" onClick={remove}>Delete</button>
        </div>
      )}
    </div>
  );

  if (d.status === "queued" || d.status === "processing") {
    const pct = job?.progress_pct ?? 0;
    return (
      <>
        {header}
        <div className="panel progress-panel">
          <h2>{STAGE_LABELS[job?.stage] || "Working"}...</h2>
          <div className="bar big"><div style={{ width: `${Math.max(pct, 2)}%` }} /></div>
          <p className="muted">{Math.round(pct)}% - you can leave this page; processing continues in the background.</p>
          {d.status === "queued" && <p className="muted small">If this stays on "Waiting for the worker", check that the Worker window is running (see README).</p>}
        </div>
      </>
    );
  }

  if (d.status === "failed") {
    return (
      <>
        {header}
        <div className="panel">
          <h2>Processing failed</h2>
          <pre className="error-box">{job?.error || "Unknown error"}</pre>
          <div className="actions">
            <button className="btn primary" onClick={() => reprocess(false)}>Retry (reuse finished steps)</button>
            <button className="btn" onClick={() => reprocess(true)}>Start over</button>
            <button className="btn danger" onClick={remove}>Delete</button>
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      {header}
      {job?.warning && <div className="alert alert-warn">{job.warning}</div>}
      {err && <div className="alert alert-error">{err}</div>}
      {note && <div className="alert alert-ok">{note}</div>}

      <div className="detail-grid">
        <section className="panel transcript-col">
          <audio ref={audioRef} controls preload="metadata" src={`${API_URL}/api/meetings/${id}/audio?token=${token}`}
            onTimeUpdate={(e) => setNow(e.currentTarget.currentTime)} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} />
          <label className="check"><input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> Follow along while playing</label>
          <div className="transcript">
            {segs.length === 0 && <p className="muted">No transcript available.</p>}
            {segs.map((s, i) => (
              <div key={s.id} ref={(el) => (rowRefs.current[i] = el)} className={`seg ${i === activeIdx ? "active" : ""}`}
                style={{ "--c": colorOf(s.speaker_id) }} onClick={() => seek(s.start_sec)} role="button" tabIndex={0}
                onKeyDown={(e) => e.key === "Enter" && seek(s.start_sec)}>
                <div className="seg-meta"><strong style={{ color: colorOf(s.speaker_id) }}>{s.speaker_name}</strong><span>{fmtTime(s.start_sec)}</span></div>
                <p>{s.text}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="minutes-col">
          <div className="tabs">
            <button className={tab === "minutes" ? "on" : ""} onClick={() => setTab("minutes")}>Minutes</button>
            <button className={tab === "speakers" ? "on" : ""} onClick={() => setTab("speakers")}>Speakers</button>
          </div>

          {tab === "speakers" && (
            <div className="panel">
              <p className="muted">Rename speakers once; the transcript, decisions and action items update everywhere.</p>
              {d.speakers.map((sp) => (
                <div className="speaker-row" key={sp.id}>
                  <span className="dot" style={{ background: colorOf(sp.id) }} />
                  <input defaultValue={sp.display_name} aria-label={`Name for ${sp.diarization_label}`}
                    onBlur={(e) => renameSpeaker(sp, e.target.value)} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />
                  <span className="muted small">{fmtDuration(sp.talk_time_sec)} speaking</span>
                </div>
              ))}
            </div>
          )}

          {tab === "minutes" && draft && (
            <>
              <div className="panel">
                <h2>Summary</h2>
                <textarea rows={6} value={draft.summary} onChange={(e) => edit((p) => { p.summary = e.target.value; return p; })} />
              </div>

              <div className="panel">
                <h2>Key discussion points</h2>
                {draft.discussion_points.map((p, i) => (
                  <div className="item" key={i}>
                    <TimeChip t={p.start_sec} seek={seek} />
                    <textarea rows={2} value={p.text} onChange={(e) => edit((x) => { x.discussion_points[i].text = e.target.value; return x; })} />
                    <button className="link danger" onClick={() => edit((x) => { x.discussion_points.splice(i, 1); return x; })}>Remove</button>
                  </div>
                ))}
                <button className="link" onClick={() => edit((x) => { x.discussion_points.push({ text: "", start_sec: null }); return x; })}>Add discussion point</button>
              </div>

              <div className="panel">
                <h2>Decisions</h2>
                {draft.decisions.length === 0 && <p className="muted">No decisions were detected.</p>}
                {draft.decisions.map((p, i) => (
                  <div className="item" key={i}>
                    <TimeChip t={p.start_sec} seek={seek} />
                    <textarea rows={2} value={p.text} onChange={(e) => edit((x) => { x.decisions[i].text = e.target.value; return x; })} />
                    <button className="link danger" onClick={() => edit((x) => { x.decisions.splice(i, 1); return x; })}>Remove</button>
                  </div>
                ))}
                <button className="link" onClick={() => edit((x) => { x.decisions.push({ text: "", speaker_id: null, start_sec: null }); return x; })}>Add decision</button>
              </div>

              <div className="panel">
                <h2>Action items</h2>
                {draft.action_items.length === 0 && <p className="muted">No action items were detected.</p>}
                {draft.action_items.map((a, i) => (
                  <div className={`action ${a.status === "done" ? "done" : ""}`} key={i}>
                    <div className="item">
                      <input type="checkbox" aria-label="Done" checked={a.status === "done"}
                        onChange={(e) => edit((x) => { x.action_items[i].status = e.target.checked ? "done" : "open"; return x; })} />
                      <textarea rows={2} value={a.description} onChange={(e) => edit((x) => { x.action_items[i].description = e.target.value; return x; })} />
                      <TimeChip t={a.start_sec} seek={seek} />
                    </div>
                    <div className="row tight">
                      <label>Owner<input value={a.assignee || ""} list="owners" onChange={(e) => edit((x) => { x.action_items[i].assignee = e.target.value || null; return x; })} /></label>
                      <label>Deadline{a.deadline_text && !a.deadline ? ` (said: ${a.deadline_text})` : ""}
                        <input type="date" value={a.deadline || ""} onChange={(e) => edit((x) => { x.action_items[i].deadline = e.target.value || null; return x; })} /></label>
                      <button className="link danger" onClick={() => edit((x) => { x.action_items.splice(i, 1); return x; })}>Remove</button>
                    </div>
                  </div>
                ))}
                <datalist id="owners">{d.speakers.map((s) => <option key={s.id} value={s.display_name} />)}</datalist>
                <button className="link" onClick={() => edit((x) => { x.action_items.push({ description: "", assignee: null, deadline: null, deadline_text: null, status: "open", start_sec: null }); return x; })}>Add action item</button>
              </div>
            </>
          )}
        </section>
      </div>

      {dirty && (
        <div className="savebar">
          <span>You have unsaved changes.</span>
          <button className="btn" onClick={() => { setDraft(fromDetail(d)); setDirty(false); }}>Discard</button>
          <button className="btn primary" disabled={busy === "save"} onClick={save}>{busy === "save" ? "Saving..." : "Save changes"}</button>
        </div>
      )}
    </>
  );
}

function TimeChip({ t, seek }) {
  if (t == null) return <span className="time none" />;
  return <button className="time" onClick={() => seek(t)} title="Play from here">{fmtTime(t)}</button>;
}
