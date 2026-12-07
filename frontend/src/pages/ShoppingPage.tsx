import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ApiError,
  acceptProposal,
  approveRequest,
  createShoppingRequest,
  formatMoney,
  getShoppingRequest,
  listMessages,
  listShoppingRequests,
  pollRequestUntilDone,
  rejectProposal,
  rejectRequest,
  streamRequestEvents,
} from "../api";
import BasketSummary from "../components/BasketSummary";
import BrandIcon from "../components/BrandIcon";
import MemoryCard from "../components/MemoryCard";
import OfferCard from "../components/OfferCard";
import ProgressList from "../components/ProgressList";
import type {
  ApproveResult,
  Budget,
  Conversation,
  Message,
  ProgressEventMessage,
  ShoppingResult,
} from "../types";

interface ShoppingPageProps {
  conversationId?: string;
  conversations: Conversation[];
  budget: Budget | null;
  onRefreshConversations: () => Promise<Conversation[]>;
  onRefreshMemories: () => Promise<void>;
  onRefreshBudget: () => Promise<void>;
  onOpenMobileSidebar: () => void;
}

export default function ShoppingPage({
  conversationId,
  conversations,
  budget,
  onRefreshConversations,
  onRefreshMemories,
  onRefreshBudget,
  onOpenMobileSidebar,
}: ShoppingPageProps) {
  const navigate = useNavigate();

  const [messages, setMessages] = useState<Message[]>([]);
  const [composer, setComposer] = useState("");
  const [lastUserMessage, setLastUserMessage] = useState("");
  const [events, setEvents] = useState<ProgressEventMessage[]>([]);
  const [result, setResult] = useState<ShoppingResult | null>(null);
  const [order, setOrder] = useState<ApproveResult | undefined>(undefined);

  const [loading, setLoading] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const maxSeqRef = useRef<number>(0);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const activeConv = conversations.find((c) => c.id === conversationId);

  const attachToRequest = useCallback(
    async (requestId: string, convId: string) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setStreaming(true);
      setError(null);
      setResult(null);
      setOrder(undefined);
      setEvents([]);
      maxSeqRef.current = 0;

      const handleProgress = (ev: ProgressEventMessage) => {
        if (ev.sequence_no <= maxSeqRef.current) return;
        maxSeqRef.current = ev.sequence_no;
        setEvents((prev) => [...prev, ev]);
      };

      const finishWithResult = async () => {
        const finalResult = await getShoppingRequest(requestId);
        if (controller.signal.aborted) return;
        setResult(finalResult);
        const msgs = await listMessages(convId);
        if (!controller.signal.aborted) {
          setMessages(msgs);
        }
      };

      let streamSucceeded = false;

      for (let attempt = 0; attempt < 2; attempt++) {
        if (controller.signal.aborted) break;
        try {
          await streamRequestEvents(
            requestId,
            {
              onProgress: handleProgress,
              onDone: () => {
                streamSucceeded = true;
              },
              onError: () => {},
            },
            controller.signal,
            maxSeqRef.current
          );
          if (streamSucceeded || controller.signal.aborted) break;
        } catch (err) {
          if (controller.signal.aborted) break;
          if (
            err instanceof ApiError &&
            (err.status === 401 || err.status === 403)
          ) {
            setError(err.message);
            setStreaming(false);
            return;
          }
        }
      }

      if (controller.signal.aborted) {
        setStreaming(false);
        return;
      }

      try {
        if (streamSucceeded) {
          await finishWithResult();
        } else {
          const polled = await pollRequestUntilDone(
            requestId,
            (partial) => setResult(partial),
            controller.signal
          );
          if (polled && !controller.signal.aborted) {
            setResult(polled);
            const msgs = await listMessages(convId);
            if (!controller.signal.aborted) {
              setMessages(msgs);
            }
          }
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error ? err.message : "Failed to load result."
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setStreaming(false);
        }
      }
    },
    []
  );

  useEffect(() => {
    let active = true;
    abortRef.current?.abort();
    setError(null);
    setResult(null);
    setOrder(undefined);
    setEvents([]);

    if (!conversationId) {
      setMessages([]);
      setLoading(false);
      return;
    }

    setLoading(true);
    Promise.all([listMessages(conversationId), listShoppingRequests()])
      .then(async ([msgs, reqs]) => {
        if (!active) return;
        setMessages(msgs);
        const latest = reqs.find((r) => r.conversation_id === conversationId);
        if (latest) {
          setLastUserMessage(latest.message);
          if (latest.status === "queued" || latest.status === "running") {
            void attachToRequest(latest.request_id, conversationId);
          } else {
            const full = await getShoppingRequest(latest.request_id);
            if (active) setResult(full);
          }
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Failed to load conversation."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      abortRef.current?.abort();
    };
  }, [conversationId, attachToRequest]);

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;

    setError(null);
    setLastUserMessage(trimmed);
    setComposer("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }

    try {
      const accepted = await createShoppingRequest({
        conversation_id: conversationId ?? null,
        message: trimmed,
      });

      await onRefreshConversations();
      if (!conversationId || accepted.conversation_id !== conversationId) {
        navigate(`/shopping/${accepted.conversation_id}`, { replace: true });
      } else {
        const msgs = await listMessages(accepted.conversation_id);
        setMessages(msgs);
      }

      void attachToRequest(accepted.request_id, accepted.conversation_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send request.");
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendMessage(composer);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void sendMessage(composer);
    }
  };

  const handleComposerChange = (value: string) => {
    setComposer(value);
    const el = textareaRef.current;
    if (el) {
      el.style.height = "auto";
      el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
    }
  };

  const handleAcceptProposal = async (proposalId: string) => {
    setActionBusy(true);
    setError(null);
    try {
      await acceptProposal(proposalId);
      if (result) {
        setResult({
          ...result,
          memory_proposals: result.memory_proposals.map((p) =>
            p.id === proposalId ? { ...p, status: "accepted" } : p
          ),
        });
      }
      await onRefreshMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept proposal.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleRejectProposal = async (proposalId: string) => {
    setActionBusy(true);
    setError(null);
    try {
      await rejectProposal(proposalId);
      if (result) {
        setResult({
          ...result,
          memory_proposals: result.memory_proposals.map((p) =>
            p.id === proposalId ? { ...p, status: "rejected" } : p
          ),
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reject proposal.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleApprove = async () => {
    if (!result) return;
    setActionBusy(true);
    setError(null);
    try {
      const approved = await approveRequest(result.request_id);
      setOrder(approved);
      setResult({
        ...result,
        status: "approved",
        approval_status: "approved",
      });
      await onRefreshBudget();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleReject = async () => {
    if (!result) return;
    setActionBusy(true);
    setError(null);
    try {
      await rejectRequest(result.request_id);
      setResult({
        ...result,
        status: "rejected",
        approval_status: "rejected",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rejection failed.");
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <div className="chat-workspace">
      {/* Minimal Top Header */}
      <header className="workspace-topbar">
        <div className="topbar-left">
          <button
            type="button"
            className="mobile-menu-btn"
            aria-label="Open menu"
            onClick={onOpenMobileSidebar}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <line x1="3" y1="6" x2="21" y2="6" />
              <line x1="3" y1="12" x2="21" y2="12" />
              <line x1="3" y1="18" x2="21" y2="18" />
            </svg>
          </button>
          <h1 className="topbar-title">
            {activeConv?.title ?? "New conversation"}
          </h1>
          <span className="badge badge-demo">Demo — simulated stores</span>
          {result?.ai_mode === "mock" && (
            <span className="badge badge-mock">AI: MOCK</span>
          )}
        </div>

        <div className="topbar-right">
          {budget && (
            <Link to="/settings" className="badge tabular">
              Budget left: {formatMoney(budget.remaining_amount)}
            </Link>
          )}
          <Link
            to="/settings"
            className="topbar-icon-link"
            aria-label="Settings"
            title="Settings"
          >
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
            </svg>
          </Link>
        </div>
      </header>

      {/* Scrollable Conversation Area */}
      <div className="chat-scroll-area">
        <div className="chat-column">
          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}

          {loading ? (
            <p className="muted">Loading conversation...</p>
          ) : messages.length === 0 ? (
            <div className="chat-empty-state">
              <div className="welcome-brand-badge">
                <span className="brand-mark" aria-hidden="true">
                  <BrandIcon size={20} />
                </span>
                <span>ShopWise AI</span>
              </div>
              <h2 className="welcome-heading">
                What are you looking for today?
              </h2>
            </div>
          ) : (
            <section className="chat-thread" aria-label="Messages">
              {messages.map((m) => (
                <div
                  key={m.id}
                  className={`message-row ${
                    m.role === "user"
                      ? "message-row-user"
                      : "message-row-assistant"
                  }`}
                >
                  <div
                    className={`message-bubble ${
                      m.role === "user" ? "message-user" : "message-assistant"
                    }`}
                  >
                    {m.role === "assistant" && (
                      <div className="ai-identity">
                        <BrandIcon size={14} />
                        <span>ShopWise AI</span>
                      </div>
                    )}
                    <div>{m.content}</div>
                  </div>
                </div>
              ))}
            </section>
          )}

          {/* Live Progress */}
          <ProgressList events={events} />

          {/* Result: Memory Proposals */}
          {result && result.memory_proposals.length > 0 && (
            <section className="form-stack">
              <div className="alert alert-warning" role="note">
                Nothing is remembered until you accept.
              </div>
              {result.memory_proposals.map((proposal) => (
                <MemoryCard
                  key={proposal.id}
                  kind="proposal"
                  item={proposal}
                  busy={actionBusy || proposal.status !== "pending"}
                  onAccept={handleAcceptProposal}
                  onReject={handleRejectProposal}
                />
              ))}
            </section>
          )}

          {/* Result: Clarification or Error with Retry */}
          {result && (result.clarification_question || result.error_message) && (
            <section className="card form-stack">
              <p style={{ margin: 0 }}>
                {result.clarification_question ?? result.error_message}
              </p>
              {lastUserMessage && (
                <div className="row-actions">
                  <button
                    type="button"
                    className="btn btn-secondary btn-pill"
                    disabled={streaming}
                    onClick={() => void sendMessage(lastUserMessage)}
                  >
                    Retry
                  </button>
                </div>
              )}
            </section>
          )}

          {/* Result: Applied / Ignored Memories, Replan Banners, Offers, BasketSummary */}
          {result && result.candidate_offers.length > 0 && (
            <div className="form-stack" style={{ gap: "16px" }}>
              {result.applied_memories.length > 0 && (
                <div className="card" style={{ padding: "12px 16px" }}>
                  <span className="muted">
                    Used your saved preferences:{" "}
                    <strong style={{ color: "var(--text)" }}>
                      {result.applied_memories.map((m) => m.label).join(" · ")}
                    </strong>
                  </span>
                </div>
              )}

              {result.ignored_memories.length > 0 && (
                <div className="card" style={{ padding: "12px 16px" }}>
                  <span className="muted">
                    Not used for this request:{" "}
                    {result.ignored_memories.map((m) => m.label).join(" · ")}
                  </span>
                </div>
              )}

              {result.replan_log.map((entry) => (
                <div
                  key={entry.attempt}
                  className="alert alert-warning"
                  role="status"
                >
                  <strong>
                    Preferred {entry.relaxed_preferences.join(", ")} relaxed
                  </strong>{" "}
                  — {entry.reason} Required size and colour were kept.
                </div>
              ))}

              <section className="form-stack">
                <h2 className="section-title">
                  Store Comparison ({result.candidate_offers.length} offers)
                </h2>
                <div className="offers-grid">
                  {result.candidate_offers.map((offer) => (
                    <OfferCard
                      key={offer.offer_id}
                      offer={offer}
                      selected={
                        result.selected_offer?.offer_id === offer.offer_id
                      }
                    />
                  ))}
                </div>
              </section>

              <BasketSummary
                result={result}
                onApprove={handleApprove}
                onReject={handleReject}
                busy={actionBusy}
                order={order}
              />
            </div>
          )}
        </div>
      </div>

      {/* Bottom Floating Pill AI Composer */}
      <form className="composer-dock" onSubmit={handleSubmit}>
        <div className="composer-pill">
          <label htmlFor="shopping-composer" className="sr-only">
            Message
          </label>
          <textarea
            ref={textareaRef}
            id="shopping-composer"
            className="composer-input"
            rows={1}
            value={composer}
            onChange={(e) => handleComposerChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="What are you looking for today?"
            disabled={streaming}
          />
          <button
            type="submit"
            className="composer-send-btn"
            aria-label="Send"
            disabled={streaming || !composer.trim()}
          >
            {streaming ? (
              <svg className="icon-spin" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
                <path d="M21 12a9 9 0 1 1-6.219-8.56" />
              </svg>
            ) : (
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 19V5" />
                <path d="m5 12 7-7 7 7" />
              </svg>
            )}
          </button>
        </div>
      </form>
    </div>
  );
}
