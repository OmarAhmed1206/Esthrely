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
  putProfile,
  rejectProposal,
  rejectRequest,
  selectOffer,
  streamRequestEvents,
} from "../api";
import BasketSummary from "../components/BasketSummary";
import BrandIcon from "../components/BrandIcon";
import MemoryCard from "../components/MemoryCard";
import OfferCard from "../components/OfferCard";
import { getSiteText, getUiText, type PreferredLanguage } from "../i18n";
import { applyUiPreferences, loadUiPreferences, type UiPreferences } from "./SettingsPage";
import type {
  ApproveResult,
  Budget,
  Conversation,
  Message,
  ProgressEventMessage,
  ShoppingResult,
} from "../types";

interface SpeechRecognitionAlternativeLike {
  transcript: string;
}

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  0: SpeechRecognitionAlternativeLike;
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

const SPEECH_LANG_BY_PREFERENCE: Record<PreferredLanguage, string> = {
  en: "en-US",
  ar: "ar-EG",
  fr: "fr-FR",
  de: "de-DE",
  ja: "ja-JP",
};

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

const CHAT_SCROLL_STORAGE_KEY = "shopwise_chat_scroll";
const chatScrollPositions = new Map<string, number>();

function getSavedChatScroll(key: string): number | null {
  const inMem = chatScrollPositions.get(key);
  if (typeof inMem === "number") return inMem;
  try {
    const raw = sessionStorage.getItem(CHAT_SCROLL_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Record<string, number>;
      if (typeof parsed[key] === "number") {
        chatScrollPositions.set(key, parsed[key]);
        return parsed[key];
      }
    }
  } catch {
    // Ignore storage errors
  }
  return null;
}

function saveChatScroll(key: string, scrollY: number): void {
  chatScrollPositions.set(key, scrollY);
  try {
    const raw = sessionStorage.getItem(CHAT_SCROLL_STORAGE_KEY);
    const parsed = raw ? (JSON.parse(raw) as Record<string, number>) : {};
    parsed[key] = scrollY;
    sessionStorage.setItem(CHAT_SCROLL_STORAGE_KEY, JSON.stringify(parsed));
  } catch {
    // Ignore storage errors
  }
}

interface ShoppingPageProps {
  conversationId?: string;
  conversations: Conversation[];
  budget: Budget | null;
  cartCount?: number;
  language?: PreferredLanguage;
  onLanguageChanged?: (lang: PreferredLanguage) => void;
  onRefreshConversations: () => Promise<Conversation[]>;
  onRefreshMemories: () => Promise<void>;
  onRefreshBudget: () => Promise<void>;
  onRefreshCart?: () => Promise<void>;
  onOpenMobileSidebar: () => void;
}

export default function ShoppingPage({
  conversationId,
  conversations,
  budget,
  cartCount = 0,
  language = "en",
  onLanguageChanged,
  onRefreshConversations,
  onRefreshMemories,
  onRefreshBudget,
  onRefreshCart,
  onOpenMobileSidebar,
}: ShoppingPageProps) {
  const t = getUiText(language);
  const st = getSiteText(language);
  const navigate = useNavigate();

  const [messages, setMessages] = useState<Message[]>([]);
  const [composer, setComposer] = useState("");
  const [lastUserMessage, setLastUserMessage] = useState("");
  const [events, setEvents] = useState<ProgressEventMessage[]>([]);
  const [results, setResults] = useState<ShoppingResult[]>([]);
  const [ordersByRequest, setOrdersByRequest] = useState<
    Record<string, ApproveResult>
  >({});

  const appliedUiActionsRef = useRef<Set<string>>(new Set());
  const onLanguageChangedRef = useRef(onLanguageChanged);
  onLanguageChangedRef.current = onLanguageChanged;
  const onRefreshBudgetRef = useRef(onRefreshBudget);
  onRefreshBudgetRef.current = onRefreshBudget;

  const upsertResult = useCallback((next: ShoppingResult) => {
    if (
      next.ui_actions &&
      !appliedUiActionsRef.current.has(next.request_id)
    ) {
      appliedUiActionsRef.current.add(next.request_id);
      const actions = next.ui_actions;
      if (typeof actions.preferred_language === "string") {
        onLanguageChangedRef.current?.(actions.preferred_language as PreferredLanguage);
      }
      const curPrefs = loadUiPreferences();
      const nextPrefs: UiPreferences = { ...curPrefs };
      let prefsChanged = false;
      for (const key of [
        "theme",
        "cursorGlowEnabled",
        "textSize",
        "highContrast",
        "reducedEffects",
        "reducedMotion",
      ] as const) {
        if (key in actions && actions[key] !== undefined) {
          (nextPrefs as unknown as Record<string, unknown>)[key] = actions[key];
          prefsChanged = true;
        }
      }
      if (prefsChanged) {
        try {
          sessionStorage.setItem("shopwise_ui_prefs", JSON.stringify(nextPrefs));
        } catch {
          // Ignore storage errors
        }
        applyUiPreferences(nextPrefs);
      }
    }
    setResults((prev) => {
      const idx = prev.findIndex((r) => r.request_id === next.request_id);
      if (idx === -1) return [...prev, next];
      const copy = [...prev];
      copy[idx] = next;
      return copy;
    });
  }, []);

  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [listening, setListening] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const aiBusy = streaming || submitting;

  const abortRef = useRef<AbortController | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const transcriptRef = useRef("");
  const sendMessageRef = useRef<(text: string) => Promise<void>>(async () => {});
  const maxSeqRef = useRef<number>(0);
  const skipConvLoadRef = useRef<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const isRestoringScrollRef = useRef(false);
  const restoredForKeyRef = useRef<string | null>(null);
  const scrollKey = conversationId ?? "__draft__";

  useEffect(() => {
    restoredForKeyRef.current = null;
  }, [scrollKey]);

  useEffect(() => {
    if (loading || restoredForKeyRef.current === scrollKey) return;
    if (messages.length === 0 && results.length === 0) return;
    restoredForKeyRef.current = scrollKey;
    const savedY = getSavedChatScroll(scrollKey);
    if (savedY !== null && savedY > 0) {
      isRestoringScrollRef.current = true;
      const rafId = window.requestAnimationFrame(() => {
        window.scrollTo(0, savedY);
        window.setTimeout(() => {
          isRestoringScrollRef.current = false;
        }, 80);
      });
      return () => window.cancelAnimationFrame(rafId);
    }
  }, [loading, scrollKey, messages.length, results.length]);

  useEffect(() => {
    const onScroll = () => {
      if (loading || isRestoringScrollRef.current) return;
      saveChatScroll(scrollKey, window.scrollY);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
    };
  }, [scrollKey, loading]);

  const activeConv = conversations.find((c) => c.id === conversationId);

  const attachToRequest = useCallback(
    async (requestId: string, convId: string) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setStreaming(true);
      setError(null);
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
        upsertResult(finalResult);
        const [msgs] = await Promise.all([
          listMessages(convId),
          onRefreshBudgetRef.current(),
        ]);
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
            (partial) => upsertResult(partial),
            controller.signal
          );
          if (polled && !controller.signal.aborted) {
            upsertResult(polled);
            const [msgs] = await Promise.all([
              listMessages(convId),
              onRefreshBudgetRef.current(),
            ]);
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
    [upsertResult]
  );

  const attachToRequestRef = useRef(attachToRequest);
  attachToRequestRef.current = attachToRequest;

  useEffect(() => {
    if (conversationId && skipConvLoadRef.current === conversationId) {
      skipConvLoadRef.current = null;
      return;
    }

    let active = true;
    abortRef.current?.abort();
    setError(null);
    setResults([]);
    setOrdersByRequest({});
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
        const convReqs = reqs
          .filter((r) => r.conversation_id === conversationId)
          .sort(
            (a, b) =>
              new Date(a.created_at).getTime() -
              new Date(b.created_at).getTime()
          );
        if (convReqs.length > 0) {
          const newest = convReqs[convReqs.length - 1];
          setLastUserMessage(newest.message);
          const finishedReqs = convReqs.filter(
            (r) => r.status !== "queued" && r.status !== "running"
          );
          const loaded = await Promise.all(
            finishedReqs.map((r) => getShoppingRequest(r.request_id))
          );
          if (active) {
            setResults(loaded);
          }
          if (newest.status === "queued" || newest.status === "running") {
            void attachToRequestRef.current(newest.request_id, conversationId);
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
  }, [conversationId]);

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || aiBusy) return;

    const optimisticId = `temp-${Date.now()}`;
    const optimisticMsg: Message = {
      id: optimisticId,
      role: "user",
      content: trimmed,
      created_at: new Date().toISOString(),
    };

    setSubmitting(true);
    setStreaming(true);
    setError(null);
    setLastUserMessage(trimmed);
    setComposer("");
    setMessages((prev) => [...prev, optimisticMsg]);
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
    if (typeof requestAnimationFrame === "function") {
      requestAnimationFrame(() => {
        window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "smooth" });
      });
    }

    try {
      localStorage.setItem("eshtrely_onboarded", "1");
    } catch {
      // Ignore storage errors
    }

    try {
      const accepted = await createShoppingRequest({
        conversation_id: conversationId ?? null,
        message: trimmed,
      });

      if (!conversationId || accepted.conversation_id !== conversationId) {
        skipConvLoadRef.current = accepted.conversation_id;
        restoredForKeyRef.current = accepted.conversation_id;
        navigate(`/shopping/${accepted.conversation_id}`, { replace: true });
      }
      void onRefreshConversations().catch(() => {});
      const msgs = await listMessages(accepted.conversation_id);
      setMessages(msgs);
      if (typeof requestAnimationFrame === "function") {
        requestAnimationFrame(() => {
          window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "smooth" });
        });
      }

      void attachToRequest(accepted.request_id, accepted.conversation_id);
    } catch (err) {
      setStreaming(false);
      setMessages((prev) => prev.filter((m) => m.id !== optimisticId));
      setError(err instanceof Error ? err.message : "Failed to send request.");
    } finally {
      setSubmitting(false);
    }
  };
  sendMessageRef.current = sendMessage;

  useEffect(() => {
    return () => {
      recognitionRef.current?.abort();
      recognitionRef.current = null;
    };
  }, []);

  const toggleVoiceInput = () => {
    if (aiBusy) return;
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      return;
    }

    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setError(
        "Voice input is not supported in this browser. Try Chrome or Edge."
      );
      return;
    }

    setError(null);
    transcriptRef.current = "";
    const recognition = new Ctor();
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.lang = SPEECH_LANG_BY_PREFERENCE[language] ?? "en-US";

    recognition.onresult = (event: SpeechRecognitionEventLike) => {
      let full = "";
      let hasFinal = false;
      for (let i = 0; i < event.results.length; i++) {
        const res = event.results[i];
        full += res[0]?.transcript ?? "";
        if (res.isFinal) hasFinal = true;
      }
      const trimmed = full.trim();
      transcriptRef.current = trimmed;
      setComposer(trimmed);

      if (hasFinal && trimmed) {
        setListening(false);
        recognitionRef.current = null;
        textareaRef.current?.focus();
      }
    };

    recognition.onerror = (event: SpeechRecognitionErrorEventLike) => {
      setListening(false);
      recognitionRef.current = null;
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        setError("Microphone access was denied. Please allow mic permission.");
      } else if (event.error !== "aborted" && event.error !== "no-speech") {
        setError("Could not capture voice input. Please try again.");
      }
    };

    recognition.onend = () => {
      setListening(false);
      recognitionRef.current = null;
      textareaRef.current?.focus();
    };

    recognitionRef.current = recognition;
    setListening(true);
    try {
      recognition.start();
    } catch {
      setListening(false);
      recognitionRef.current = null;
      setError("Could not start voice recognition.");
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

  const resizeRafRef = useRef<number>(0);

  const handleComposerChange = (value: string) => {
    setComposer(value);
    if (typeof requestAnimationFrame !== "function") return;
    cancelAnimationFrame(resizeRafRef.current);
    resizeRafRef.current = requestAnimationFrame(() => {
      const el = textareaRef.current;
      if (el) {
        el.style.height = "auto";
        el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
      }
    });
  };

  const handleAcceptProposal = async (
    requestId: string,
    proposalId: string
  ) => {
    setActionBusy(true);
    setError(null);
    try {
      await acceptProposal(proposalId);
      setResults((prev) =>
        prev.map((r) =>
          r.request_id === requestId
            ? {
                ...r,
                memory_proposals: r.memory_proposals.map((p) =>
                  p.id === proposalId ? { ...p, status: "accepted" } : p
                ),
              }
            : r
        )
      );
      await onRefreshMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept proposal.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleRejectProposal = async (
    requestId: string,
    proposalId: string
  ) => {
    setActionBusy(true);
    setError(null);
    try {
      await rejectProposal(proposalId);
      setResults((prev) =>
        prev.map((r) =>
          r.request_id === requestId
            ? {
                ...r,
                memory_proposals: r.memory_proposals.map((p) =>
                  p.id === proposalId ? { ...p, status: "rejected" } : p
                ),
              }
            : r
        )
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reject proposal.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleToggleOffer = async (
    requestId: string,
    offerId: string,
    currentSelectedIds: string[]
  ) => {
    if (actionBusy || ordersByRequest[requestId]) return;
    setActionBusy(true);
    setError(null);
    const exists = currentSelectedIds.includes(offerId);
    const nextIds = exists
      ? currentSelectedIds.filter((id) => id !== offerId)
      : [...currentSelectedIds, offerId];
    try {
      const updated = await selectOffer(requestId, nextIds);
      upsertResult(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not select offer.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleApprove = async (requestId: string) => {
    setActionBusy(true);
    setError(null);
    try {
      const approved = await approveRequest(requestId);
      setOrdersByRequest((prev) => ({ ...prev, [requestId]: approved }));
      setResults((prev) =>
        prev.map((r) =>
          r.request_id === requestId
            ? { ...r, status: "approved", approval_status: "approved" }
            : r
        )
      );
      await onRefreshBudget();
      await onRefreshCart?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed.");
    } finally {
      setActionBusy(false);
    }
  };

  const handleReject = async (requestId: string) => {
    setActionBusy(true);
    setError(null);
    try {
      await rejectRequest(requestId);
      setResults((prev) =>
        prev.map((r) =>
          r.request_id === requestId
            ? { ...r, status: "rejected", approval_status: "rejected" }
            : r
        )
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rejection failed.");
    } finally {
      setActionBusy(false);
    }
  };

  const latestResult = results[results.length - 1] ?? null;
  const hasLiveOffers = results.some((r) =>
    (r.candidate_offers ?? []).some((o) => !o.is_simulated)
  );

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
          {hasLiveOffers ? (
            <span className="badge badge-success">Live Web Search</span>
          ) : (
            <span className="badge badge-demo">Demo — simulated stores</span>
          )}
          {latestResult?.ai_mode === "mock" && (
            <span className="badge badge-mock">AI: MOCK</span>
          )}
        </div>

        <div className="topbar-right">
          {budget && (
            <Link to="/settings" className="badge tabular">
              {t.budgetLeft}: {formatMoney(budget.remaining_amount, language)}
            </Link>
          )}
          <Link
            to="/cart"
            className="topbar-icon-link"
            aria-label="Cart"
            title="Cart"
            style={{ position: "relative", gap: "5px", width: "auto", padding: "0 10px" }}
          >
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="9" cy="21" r="1" />
              <circle cx="20" cy="21" r="1" />
              <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6" />
            </svg>
            {cartCount > 0 && (
              <span className="badge badge-demo tabular" style={{ padding: "1px 6px", fontSize: "0.72rem" }}>
                {cartCount}
              </span>
            )}
          </Link>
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

          {(() => {
            const matchedByMsgId = new Map<string, ShoppingResult[]>();
            const unmatchedResults: ShoppingResult[] = [];

            if (messages.length === 0) {
              unmatchedResults.push(...results);
            } else {
              // Build conversation turns: each turn starts at a user message and
              // anchors results to its assistant reply (or the user message itself
              // if no assistant message was saved, e.g. on failed requests).
              const turns: Array<{
                userIdx: number;
                anchorIdx: number;
                userTime: number;
              }> = [];
              for (let i = 0; i < messages.length; i++) {
                if (messages[i].role === "user") {
                  let anchorIdx = i;
                  for (let j = i + 1; j < messages.length; j++) {
                    if (messages[j].role === "user") break;
                    if (messages[j].role === "assistant") anchorIdx = j;
                  }
                  turns.push({
                    userIdx: i,
                    anchorIdx,
                    userTime: new Date(messages[i].created_at).getTime(),
                  });
                }
              }

              const claimedTurns = new Set<number>();
              for (const res of results) {
                const reqTime = new Date(res.created_at).getTime();
                let chosenTurnIdx = -1;

                // 1) Prefer exact assistant text match on an unclaimed turn
                for (let tIdx = 0; tIdx < turns.length; tIdx++) {
                  if (claimedTurns.has(tIdx)) continue;
                  const anchorMsg = messages[turns[tIdx].anchorIdx];
                  if (
                    anchorMsg.role === "assistant" &&
                    ((res.clarification_question &&
                      anchorMsg.content === res.clarification_question) ||
                      (res.explanation?.summary &&
                        anchorMsg.content === res.explanation.summary))
                  ) {
                    chosenTurnIdx = tIdx;
                    break;
                  }
                }

                // 2) Otherwise match the closest unclaimed turn whose user message
                // was created at or just before this request
                if (chosenTurnIdx === -1) {
                  for (let tIdx = turns.length - 1; tIdx >= 0; tIdx--) {
                    if (claimedTurns.has(tIdx)) continue;
                    if (turns[tIdx].userTime <= reqTime + 2000) {
                      chosenTurnIdx = tIdx;
                      break;
                    }
                  }
                }

                // 3) Fallback to the first unclaimed turn in chronological order
                if (chosenTurnIdx === -1) {
                  for (let tIdx = 0; tIdx < turns.length; tIdx++) {
                    if (!claimedTurns.has(tIdx)) {
                      chosenTurnIdx = tIdx;
                      break;
                    }
                  }
                }

                if (chosenTurnIdx !== -1) {
                  claimedTurns.add(chosenTurnIdx);
                  const anchorId = messages[turns[chosenTurnIdx].anchorIdx].id;
                  const arr = matchedByMsgId.get(anchorId) ?? [];
                  arr.push(res);
                  matchedByMsgId.set(anchorId, arr);
                } else {
                  unmatchedResults.push(res);
                }
              }
            }

            const renderResultBlock = (res: ShoppingResult) => {
              const memoryProposals = res.memory_proposals ?? [];
              const candidateOffers = res.candidate_offers ?? [];
              const appliedMemories = res.applied_memories ?? [];
              const ignoredMemories = res.ignored_memories ?? [];
              const replanLog = res.replan_log ?? [];
              const reqOrder = ordersByRequest[res.request_id];
              const hasProblem =
                res.status === "failed" || Boolean(res.error_message);
              const isLatestResult =
                res.request_id === latestResult?.request_id;
              const clarificationOrError =
                res.clarification_question ??
                res.error_message ??
                (res.status === "failed"
                  ? "The request could not be completed. Click Retry to try again."
                  : null);
              const needsBudgetLink =
                !budget &&
                Boolean(clarificationOrError?.toLowerCase().includes("budget"));

              return (
                <div
                  key={res.request_id}
                  className="form-stack"
                  style={{ gap: "16px" }}
                >
                  {memoryProposals.length > 0 && (
                    <section className="form-stack">
                      <div className="alert alert-warning" role="note">
                        Nothing is remembered until you accept.
                      </div>
                      {memoryProposals.map((proposal) => (
                        <MemoryCard
                          key={proposal.id}
                          kind="proposal"
                          item={proposal}
                          busy={actionBusy || proposal.status !== "pending"}
                          onAccept={(pid) =>
                            void handleAcceptProposal(res.request_id, pid)
                          }
                          onReject={(pid) =>
                            void handleRejectProposal(res.request_id, pid)
                          }
                        />
                      ))}
                    </section>
                  )}

                  {clarificationOrError && (hasProblem || needsBudgetLink) && (
                    <section className="card form-stack">
                      <p style={{ margin: 0 }}>{clarificationOrError}</p>
                      <div className="row-actions">
                        {needsBudgetLink && (
                          <Link
                            to="/settings"
                            className="btn btn-primary btn-pill"
                          >
                            Set budget in Settings
                          </Link>
                        )}
                        {hasProblem && isLatestResult && lastUserMessage && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-pill"
                            disabled={aiBusy}
                            onClick={() => void sendMessage(lastUserMessage)}
                          >
                            Retry
                          </button>
                        )}
                      </div>
                    </section>
                  )}

                  {candidateOffers.length > 0 && (
                    <div
                      className="form-stack"
                      style={{ gap: "16px" }}
                      dir={language === "ar" ? "rtl" : undefined}
                    >
                      {appliedMemories.length > 0 && (
                        <div className="card" style={{ padding: "12px 16px" }}>
                          <span className="muted">
                            {t.usedPreferences}:{" "}
                            <strong style={{ color: "var(--text)" }}>
                              {appliedMemories.map((m) => m.label).join(" · ")}
                            </strong>
                          </span>
                        </div>
                      )}

                      {ignoredMemories.length > 0 && (
                        <div className="card" style={{ padding: "12px 16px" }}>
                          <span className="muted">
                            {t.notUsedForRequest}:{" "}
                            {ignoredMemories.map((m) => m.label).join(" · ")}
                          </span>
                        </div>
                      )}

                      {replanLog.map((entry) => (
                        <div
                          key={entry.attempt}
                          className="alert alert-warning"
                          role="status"
                        >
                          <strong>
                            Preferred {entry.relaxed_preferences.join(", ")}{" "}
                            relaxed
                          </strong>{" "}
                          — {entry.reason} Required size and colour were kept.
                        </div>
                      ))}

                      <section className="form-stack">
                        <h2 className="section-title">
                          {t.storeComparison} (
                          {t.offersCount(candidateOffers.length)})
                        </h2>
                        <div className="offers-grid">
                          {(() => {
                            const selectedIds =
                              res.selected_offers && res.selected_offers.length > 0
                                ? res.selected_offers.map((s) => s.offer_id)
                                : res.selected_offer?.offer_id
                                  ? [res.selected_offer.offer_id]
                                  : [];
                            return candidateOffers.map((offer) => (
                              <OfferCard
                                key={offer.offer_id}
                                offer={offer}
                                language={language}
                                selected={selectedIds.includes(offer.offer_id)}
                                selectBusy={actionBusy || Boolean(reqOrder)}
                                onSelect={
                                  res.status === "awaiting_approval" ||
                                  res.status === "infeasible"
                                    ? (id) =>
                                        void handleToggleOffer(
                                          res.request_id,
                                          id,
                                          selectedIds
                                        )
                                    : undefined
                                }
                              />
                            ));
                          })()}
                        </div>
                      </section>

                      <BasketSummary
                        result={res}
                        language={language}
                        onApprove={() => void handleApprove(res.request_id)}
                        onReject={() => void handleReject(res.request_id)}
                        onRemoveOffer={
                          res.status === "awaiting_approval" ||
                          res.status === "infeasible"
                            ? (id) => {
                                const selectedIds =
                                  res.selected_offers &&
                                  res.selected_offers.length > 0
                                    ? res.selected_offers.map((s) => s.offer_id)
                                    : res.selected_offer?.offer_id
                                      ? [res.selected_offer.offer_id]
                                      : [];
                                void handleToggleOffer(
                                  res.request_id,
                                  id,
                                  selectedIds
                                );
                              }
                            : undefined
                        }
                        busy={actionBusy}
                        order={reqOrder}
                      />
                    </div>
                  )}
                </div>
              );
            };

            return (
              <>
                {loading ? (
                  <p className="muted">{st.loadingConversation}</p>
                ) : messages.length === 0 ? (
                  <div className="chat-empty-state">
                    <div className="welcome-brand-badge">
                      <span className="brand-mark" aria-hidden="true">
                        <BrandIcon size={20} />
                      </span>
                      <span>Eshtrely · اشتريلي</span>
                    </div>
                    <h2 className="welcome-heading">
                      {st.welcomeHeading}
                    </h2>
                    {conversations.length === 0 &&
                      (() => {
                        try {
                          return localStorage.getItem("eshtrely_onboarded") !== "1";
                        } catch {
                          return true;
                        }
                      })() && (
                        <div
                          className="card form-stack"
                          style={{
                            maxWidth: "600px",
                            textAlign: "start",
                            gap: "10px",
                            marginTop: "8px",
                          }}
                        >
                          <p style={{ margin: 0, fontSize: "0.94rem", lineHeight: 1.55 }}>
                            <strong>English:</strong> Welcome! Tell me your{" "}
                            <strong>name</strong>, your <strong>delivery address + Pass PIN</strong>,
                            and what you&apos;d like to buy. Pick your{" "}
                            <strong>preferred language</strong> below, and feel free to set a{" "}
                            <strong>budget</strong> if you want (optional — I can search all
                            prices too!).
                          </p>
                          <p
                            dir="rtl"
                            style={{ margin: 0, fontSize: "0.94rem", lineHeight: 1.65 }}
                          >
                            <strong>مصري:</strong> أهلاً بيك في <strong>اشتريلي</strong>! قولي{" "}
                            <strong>اسمك إيه</strong>، و<strong>عنوان التوصيل مع رقم سري (PIN)</strong>،
                            وعايز تشتري إيه. اختار <strong>اللغة اللي تحبها</strong> تحت، ولو
                            حابب تحط <strong>ميزانية</strong> قولي (اختياري — لو محددتش هجبلك كل
                            الأسعار عادي!).
                          </p>
                          <div
                            className="row-actions"
                            style={{ flexWrap: "wrap", gap: "8px", marginTop: "4px" }}
                          >
                            {(
                              [
                                ["en", "English"],
                                ["ar", "مصري (Arabic)"],
                                ["fr", "Français"],
                                ["de", "Deutsch"],
                                ["ja", "日本語"],
                              ] as Array<[PreferredLanguage, string]>
                            ).map(([code, label]) => (
                              <button
                                key={code}
                                type="button"
                                className={`btn btn-pill ${
                                  language === code ? "btn-primary" : "btn-secondary"
                                }`}
                                style={{ padding: "5px 12px", fontSize: "0.82rem" }}
                                onClick={async () => {
                                  try {
                                    localStorage.setItem("eshtrely_onboarded", "1");
                                  } catch {
                                    // Ignore storage errors
                                  }
                                  try {
                                    const updated = await putProfile({
                                      preferred_language: code,
                                    });
                                    onLanguageChanged?.(updated.preferred_language);
                                  } catch {
                                    onLanguageChanged?.(code);
                                  }
                                }}
                              >
                                {label}
                              </button>
                            ))}
                            <Link
                              to="/settings"
                              className="btn btn-secondary btn-pill"
                              style={{ padding: "5px 12px", fontSize: "0.82rem" }}
                            >
                              {st.setOptionalBudget}
                            </Link>
                          </div>
                        </div>
                      )}
                  </div>
                ) : (
                  <section className="chat-thread" aria-label="Messages">
                    {messages.map((m) => {
                      const inlineResults = matchedByMsgId.get(m.id) ?? [];
                      return (
                        <div key={m.id} className="form-stack" style={{ gap: "12px" }}>
                          <div
                            className={`message-row ${
                              m.role === "user"
                                ? "message-row-user"
                                : "message-row-assistant"
                            }`}
                          >
                            <div
                              className={`message-bubble ${
                                m.role === "user"
                                  ? "message-user"
                                  : "message-assistant"
                              }`}
                            >
                              {m.role === "assistant" && (
                                <div className="ai-identity">
                                  <BrandIcon size={14} />
                                  <span>{t.brandName}</span>
                                </div>
                              )}
                              <div>{m.content}</div>
                            </div>
                          </div>
                          {inlineResults.map((res) => renderResultBlock(res))}
                        </div>
                      );
                    })}
                  </section>
                )}

                {/* Floating Thinking Indicator (agent progress hidden in background) */}
                {aiBusy && (
                  <div
                    className="thinking-indicator"
                    role="status"
                    aria-live="polite"
                    data-events-count={events.length}
                  >
                    <span className="thinking-dots" aria-hidden="true">
                      <span className="thinking-dot" />
                      <span className="thinking-dot" />
                      <span className="thinking-dot" />
                    </span>
                    <span className="thinking-label">{st.thinkingLabel}</span>
                  </div>
                )}

                {unmatchedResults.map((res) => renderResultBlock(res))}
              </>
            );
          })()}
        </div>
      </div>

      {/* Bottom Floating Pill AI Composer */}
      <form className="composer-dock" onSubmit={handleSubmit}>
        <div className={`composer-pill${aiBusy ? " is-thinking" : ""}`}>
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
            placeholder={
              aiBusy
                ? `${t.brandName} — ${st.thinkingLabel}`
                : listening
                  ? st.listeningLabel
                  : st.composerPlaceholder
            }
            disabled={aiBusy}
          />
          <button
            type="button"
            className={`composer-mic-btn${listening ? " is-listening" : ""}`}
            aria-label={listening ? "Stop voice input" : "Voice input"}
            title={listening ? "Stop voice input" : "Speak to AI"}
            disabled={aiBusy}
            onClick={toggleVoiceInput}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
              <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
              <line x1="12" y1="19" x2="12" y2="22" />
            </svg>
          </button>
          <button
            type="submit"
            className="composer-send-btn"
            aria-label="Send"
            disabled={aiBusy || !composer.trim()}
          >
            {aiBusy ? (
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
