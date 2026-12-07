import { useCallback, useEffect, useState } from "react";
import {
  acceptProposal,
  deleteMemory,
  listMemories,
  listProposals,
  rejectProposal,
  updateMemory,
} from "../api";
import MemoryCard from "../components/MemoryCard";
import type {
  ActiveMemory,
  ConstraintType,
  MemoryProposal,
  MemoryValue,
} from "../types";

export default function MemoryPage() {
  const [proposals, setProposals] = useState<MemoryProposal[]>([]);
  const [memories, setMemories] = useState<ActiveMemory[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const [nextProposals, nextMemories] = await Promise.all([
      listProposals(),
      listMemories(),
    ]);
    setProposals(nextProposals);
    setMemories(nextMemories);
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    refresh()
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load memories.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refresh]);

  const runAction = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return <p className="muted">Loading memories...</p>;
  }

  return (
    <div className="form-stack" style={{ gap: "20px" }}>
      <div>
        <h1 className="page-title">Memory &amp; Preferences</h1>
        <p className="muted" style={{ margin: "4px 0 0" }}>
          Nothing is saved until you accept a proposal. Active memories are
          stored in PostgreSQL.
        </p>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      <section className="form-stack">
        <h2 className="section-title">Pending Proposals</h2>
        {proposals.length === 0 ? (
          <div className="card">
            <p className="muted" style={{ margin: 0 }}>
              No pending memory proposals.
            </p>
          </div>
        ) : (
          proposals.map((proposal) => (
            <MemoryCard
              key={proposal.id}
              kind="proposal"
              item={proposal}
              busy={busy}
              onAccept={(id) => runAction(() => acceptProposal(id))}
              onReject={(id) => runAction(() => rejectProposal(id))}
            />
          ))
        )}
      </section>

      <section className="form-stack">
        <h2 className="section-title">Active Memories</h2>
        {memories.length === 0 ? (
          <div className="card">
            <p className="muted" style={{ margin: 0 }}>
              No active memories saved yet.
            </p>
          </div>
        ) : (
          memories.map((memory) => (
            <MemoryCard
              key={memory.id}
              kind="active"
              item={memory}
              busy={busy}
              onSave={(
                id: string,
                payload: { value: MemoryValue; constraint_type: ConstraintType }
              ) => runAction(() => updateMemory(id, payload))}
              onDelete={(id) => runAction(() => deleteMemory(id))}
            />
          ))
        )}
      </section>
    </div>
  );
}
