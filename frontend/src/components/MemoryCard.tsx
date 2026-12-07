import { useState, type FormEvent } from "react";
import type {
  ActiveMemory,
  ConstraintType,
  MemoryProposal,
  MemoryValue,
} from "../types";

interface MemoryCardProps {
  kind: "proposal" | "active";
  item: MemoryProposal | ActiveMemory;
  busy: boolean;
  onAccept?: (id: string) => void;
  onReject?: (id: string) => void;
  onSave?: (
    id: string,
    payload: { value: MemoryValue; constraint_type: ConstraintType }
  ) => void;
  onDelete?: (id: string) => void;
}

function summarizeValue(memoryKey: string, value: MemoryValue): string {
  if (memoryKey === "footwear.size") {
    return `${value.system ?? ""} ${value.value}`.trim();
  }
  return value.value;
}

export default function MemoryCard({
  kind,
  item,
  busy,
  onAccept,
  onReject,
  onSave,
  onDelete,
}: MemoryCardProps) {
  const [editing, setEditing] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [editValue, setEditValue] = useState(item.value.value);
  const [editSystem, setEditSystem] = useState(item.value.system ?? "EU");
  const [editConstraint, setEditConstraint] = useState<ConstraintType>(
    item.constraint_type
  );

  if (kind === "proposal") {
    const proposal = item as MemoryProposal;
    return (
      <article className="card card-interactive form-stack">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "8px",
          }}
        >
          <strong>
            {proposal.memory_key}:{" "}
            {summarizeValue(proposal.memory_key, proposal.value)}
          </strong>
          <span
            className={`badge ${
              proposal.constraint_type === "required"
                ? "badge-demo"
                : "badge-mock"
            }`}
          >
            {proposal.constraint_type}
          </span>
        </div>
        <p style={{ margin: 0 }}>
          <span className="muted">You said:</span> "{proposal.evidence_text}"
        </p>
        <p className="muted" style={{ margin: 0 }}>
          {proposal.reason}
        </p>
        <div className="row-actions">
          <button
            type="button"
            className="btn btn-primary btn-pill"
            disabled={busy}
            onClick={() => onAccept?.(proposal.id)}
          >
            Accept
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-pill"
            disabled={busy}
            onClick={() => onReject?.(proposal.id)}
          >
            Reject
          </button>
        </div>
      </article>
    );
  }

  const active = item as ActiveMemory;

  const handleSave = (e: FormEvent) => {
    e.preventDefault();
    const nextValue: MemoryValue =
      active.memory_key === "footwear.size"
        ? { value: editValue.trim(), system: editSystem }
        : { value: editValue.trim() };
    onSave?.(active.id, {
      value: nextValue,
      constraint_type: editConstraint,
    });
    setEditing(false);
  };

  return (
    <article className="card card-interactive form-stack">
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "8px",
        }}
      >
        <div>
          <strong>{active.label}</strong>{" "}
          <span className="muted" style={{ fontSize: "0.85rem" }}>
            ({active.memory_key})
          </span>
        </div>
        <span
          className={`badge ${
            active.constraint_type === "required" ? "badge-demo" : "badge-mock"
          }`}
        >
          {active.constraint_type}
        </span>
      </div>

      {editing ? (
        <form className="form-stack" onSubmit={handleSave}>
          <div className="row-actions">
            <div className="field" style={{ flex: 1, minWidth: "120px" }}>
              <label htmlFor={`mem-val-${active.id}`}>Value</label>
              <input
                id={`mem-val-${active.id}`}
                type="text"
                className="input"
                value={editValue}
                onChange={(e) => setEditValue(e.target.value)}
                required
              />
            </div>

            {active.memory_key === "footwear.size" && (
              <div className="field" style={{ width: "110px" }}>
                <label htmlFor={`mem-sys-${active.id}`}>System</label>
                <select
                  id={`mem-sys-${active.id}`}
                  className="select"
                  value={editSystem}
                  onChange={(e) => setEditSystem(e.target.value)}
                >
                  <option value="EU">EU</option>
                  <option value="US">US</option>
                  <option value="UK">UK</option>
                </select>
              </div>
            )}

            <div className="field" style={{ width: "140px" }}>
              <label htmlFor={`mem-type-${active.id}`}>Constraint</label>
              <select
                id={`mem-type-${active.id}`}
                className="select"
                value={editConstraint}
                onChange={(e) =>
                  setEditConstraint(e.target.value as ConstraintType)
                }
              >
                <option value="required">required</option>
                <option value="preferred">preferred</option>
              </select>
            </div>
          </div>

          <div className="row-actions">
            <button type="submit" className="btn btn-primary btn-pill" disabled={busy}>
              Save
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-pill"
              disabled={busy}
              onClick={() => setEditing(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <div className="row-actions">
          <button
            type="button"
            className="btn btn-secondary btn-pill"
            disabled={busy}
            onClick={() => {
              setEditValue(active.value.value);
              setEditSystem(active.value.system ?? "EU");
              setEditConstraint(active.constraint_type);
              setConfirmingDelete(false);
              setEditing(true);
            }}
          >
            Edit
          </button>

          {confirmingDelete ? (
            <>
              <button
                type="button"
                className="btn btn-danger btn-pill"
                disabled={busy}
                onClick={() => {
                  setConfirmingDelete(false);
                  onDelete?.(active.id);
                }}
              >
                Confirm delete
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-pill"
                disabled={busy}
                onClick={() => setConfirmingDelete(false)}
              >
                Cancel
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn-secondary btn-pill"
              disabled={busy}
              onClick={() => setConfirmingDelete(true)}
            >
              Delete
            </button>
          )}
        </div>
      )}
    </article>
  );
}
