import type { ProgressEventMessage } from "../types";

interface ProgressListProps {
  events: ProgressEventMessage[];
}

function StatusIcon({ status }: { status: ProgressEventMessage["status"] }) {
  switch (status) {
    case "running":
      return (
        <svg className="icon-spin" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <path d="M21 12a9 9 0 1 1-6.219-8.56" />
        </svg>
      );
    case "completed":
      return (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--success)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="10" />
          <path d="m9 12 2 2 4-4" />
        </svg>
      );
    case "replanning":
      return (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--warning)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
          <path d="M3 3v5h5" />
          <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
          <path d="M16 16h5v5" />
        </svg>
      );
    case "failed":
      return (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--danger)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="10" />
          <path d="m15 9-6 6" />
          <path d="m9 9 6 6" />
        </svg>
      );
  }
}

export default function ProgressList({ events }: ProgressListProps) {
  if (events.length === 0) return null;

  const nodeOrder: string[] = [];
  const latestByNode = new Map<string, ProgressEventMessage>();

  for (const ev of events) {
    if (!latestByNode.has(ev.node)) {
      nodeOrder.push(ev.node);
    }
    latestByNode.set(ev.node, ev);
  }

  return (
    <section
      className="card form-stack"
      aria-label="Agent progress"
      aria-live="polite"
    >
      <div className="row-actions" style={{ justifyContent: "space-between" }}>
        <h2 className="section-title">Agent Progress</h2>
        <span className="muted" style={{ fontSize: "0.82rem" }}>
          Live workflow
        </span>
      </div>
      <ul className="list-plain">
        {nodeOrder.map((node) => {
          const ev = latestByNode.get(node)!;
          return (
            <li
              key={node}
              className="list-item-row"
              style={{ justifyContent: "flex-start", gap: "10px", fontSize: "0.92rem" }}
            >
              <span style={{ display: "inline-flex", flexShrink: 0 }}>
                <StatusIcon status={ev.status} />
              </span>
              <span style={{ flex: 1 }}>
                {ev.message}
                {ev.status === "replanning" && ev.replan_attempt !== null && (
                  <span className="badge badge-mock" style={{ marginLeft: "8px" }}>
                    attempt {ev.replan_attempt} of 2
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
