const LABEL = { queued: "Queued", processing: "Processing", completed: "Ready", failed: "Failed" };

export default function StatusBadge({ status }) {
  return <span className={`badge badge-${status}`}>{LABEL[status] || status}</span>;
}
