export function fmtTime(sec) {
  if (sec == null || Number.isNaN(sec)) return "--:--";
  sec = Math.max(0, Math.floor(sec));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  const mm = String(m).padStart(2, "0"), ss = String(s).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

export function fmtDuration(sec) {
  if (!sec) return "-";
  const m = Math.round(sec / 60);
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${Math.max(m, 1)} min`;
}

export function fmtDate(iso) {
  if (!iso) return "-";
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export const STAGE_LABELS = {
  queued: "Waiting for the worker",
  preprocessing: "Preparing audio",
  transcribing: "Transcribing speech",
  diarizing: "Identifying speakers",
  aligning: "Matching speakers to words",
  summarizing: "Summarizing",
  extracting: "Finding decisions and action items",
  "generating minutes": "Writing the minutes",
  completed: "Done",
};

export const SPEAKER_COLORS = ["#2f4bd8", "#c2410c", "#0f766e", "#a21caf", "#b45309", "#0369a1", "#be123c", "#4d7c0f"];
