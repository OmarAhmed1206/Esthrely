import { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  clearToken,
  deleteMemory,
  formatMoney,
  updateMemory,
} from "../api";
import BrandIcon from "./BrandIcon";
import MemoryCard from "./MemoryCard";
import type {
  ActiveMemory,
  Budget,
  ConstraintType,
  Conversation,
  MemoryValue,
  User,
} from "../types";

const PINNED_STORAGE_KEY = "shopwise_pinned_conversations";
const HIDDEN_STORAGE_KEY = "shopwise_hidden_conversations";
const CONV_PAGE_SIZE = 8;

function loadIdList(key: string): string[] {
  try {
    const raw = localStorage.getItem(key);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        return parsed.filter((id): id is string => typeof id === "string");
      }
    }
  } catch {
    // Ignore storage errors
  }
  return [];
}

function saveIdList(key: string, ids: string[]): void {
  try {
    localStorage.setItem(key, JSON.stringify(ids));
  } catch {
    // Ignore storage errors
  }
}

import { getSiteText, getUiText, type PreferredLanguage } from "../i18n";

interface SidebarProps {
  user: User | null;
  budget: Budget | null;
  cartCount?: number;
  language?: PreferredLanguage;
  conversations: Conversation[];
  activeConversationId?: string;
  memories: ActiveMemory[];
  memoriesLoading: boolean;
  onRefreshMemories: () => Promise<void>;
  onNewConversation: () => void;
  newConversationCooldown: boolean;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export default function Sidebar({
  user,
  budget,
  cartCount = 0,
  language = "en",
  conversations,
  activeConversationId,
  memories,
  memoriesLoading,
  onRefreshMemories,
  onNewConversation,
  newConversationCooldown,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [pinnedIds, setPinnedIds] = useState<string[]>(() =>
    loadIdList(PINNED_STORAGE_KEY)
  );
  const [hiddenIds, setHiddenIds] = useState<string[]>(() =>
    loadIdList(HIDDEN_STORAGE_KEY)
  );
  const [visibleCount, setVisibleCount] = useState(CONV_PAGE_SIZE);
  const [deleteTarget, setDeleteTarget] = useState<Conversation | null>(null);
  const [memoriesExpanded, setMemoriesExpanded] = useState(true);
  const [manageOpen, setManageOpen] = useState(false);
  const [logoutConfirmOpen, setLogoutConfirmOpen] = useState(false);
  const [memoryBusy, setMemoryBusy] = useState(false);
  const [memoryError, setMemoryError] = useState<string | null>(null);

  const hiddenSet = new Set(hiddenIds);
  const visibleConversations = conversations.filter((c) => !hiddenSet.has(c.id));
  const query = search.trim().toLowerCase();
  const filteredConversations = query
    ? visibleConversations.filter((c) => c.title.toLowerCase().includes(query))
    : visibleConversations;

  const convById = new Map(filteredConversations.map((c) => [c.id, c]));
  const pinnedConversations = pinnedIds
    .map((id) => convById.get(id))
    .filter((c): c is Conversation => Boolean(c));
  const pinnedSet = new Set(pinnedIds);
  const recentConversations = filteredConversations.filter(
    (c) => !pinnedSet.has(c.id)
  );
  const displayedRecent = recentConversations.slice(0, visibleCount);
  const hasMoreRecent = recentConversations.length > visibleCount;

  const togglePin = (id: string) => {
    setPinnedIds((prev) => {
      const next = prev.includes(id)
        ? prev.filter((p) => p !== id)
        : [id, ...prev];
      saveIdList(PINNED_STORAGE_KEY, next);
      return next;
    });
  };

  const handleConfirmDeleteConv = () => {
    if (!deleteTarget) return;
    const id = deleteTarget.id;
    setHiddenIds((prev) => {
      const next = prev.includes(id) ? prev : [...prev, id];
      saveIdList(HIDDEN_STORAGE_KEY, next);
      return next;
    });
    setPinnedIds((prev) => {
      const next = prev.filter((p) => p !== id);
      saveIdList(PINNED_STORAGE_KEY, next);
      return next;
    });
    setDeleteTarget(null);
    if (activeConversationId === id) {
      navigate("/shopping", { replace: true });
    }
  };

  const handleConfirmLogout = () => {
    setLogoutConfirmOpen(false);
    clearToken();
    onCloseMobile();
    navigate("/login", { replace: true });
  };

  const handleSelectConversation = (id: string) => {
    onCloseMobile();
    navigate(`/shopping/${id}`);
  };

  const handleSaveMemory = async (
    id: string,
    payload: { value: MemoryValue; constraint_type: ConstraintType }
  ) => {
    setMemoryBusy(true);
    setMemoryError(null);
    try {
      await updateMemory(id, payload);
      await onRefreshMemories();
    } catch (err) {
      setMemoryError(
        err instanceof Error ? err.message : "Failed to update memory."
      );
    } finally {
      setMemoryBusy(false);
    }
  };

  const handleDeleteMemory = async (id: string) => {
    setMemoryBusy(true);
    setMemoryError(null);
    try {
      await deleteMemory(id);
      await onRefreshMemories();
    } catch (err) {
      setMemoryError(
        err instanceof Error ? err.message : "Failed to delete memory."
      );
    } finally {
      setMemoryBusy(false);
    }
  };

  const initials = user?.display_name
    ? user.display_name
        .split(" ")
        .map((p) => p[0])
        .join("")
        .slice(0, 2)
        .toUpperCase()
    : "SW";

  const renderConversationRow = (c: Conversation, isPinned: boolean) => (
    <li key={c.id} className="sidebar-conv-row">
      <button
        type="button"
        className={`sidebar-conv-item${
          c.id === activeConversationId ? " is-active" : ""
        }`}
        onClick={() => handleSelectConversation(c.id)}
      >
        <svg
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.75"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
        </svg>
        <span className="sidebar-conv-title">{c.title}</span>
      </button>
      <button
        type="button"
        className={`sidebar-pin-btn${isPinned ? " is-pinned" : ""}`}
        aria-label={isPinned ? `Unpin ${c.title}` : `Pin ${c.title}`}
        title={isPinned ? "Unpin conversation" : "Pin conversation"}
        onClick={() => togglePin(c.id)}
      >
        <svg
          width="13"
          height="13"
          viewBox="0 0 24 24"
          fill={isPinned ? "currentColor" : "none"}
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M12 17v5" />
          <path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z" />
        </svg>
      </button>
      <button
        type="button"
        className="sidebar-pin-btn"
        aria-label={`Delete ${c.title}`}
        title="Delete conversation"
        onClick={() => setDeleteTarget(c)}
      >
        <svg
          width="13"
          height="13"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M3 6h18" />
          <path d="M8 6V4h8v2" />
          <path d="M19 6l-1 14H6L5 6" />
        </svg>
      </button>
    </li>
  );

  return (
    <>
      {mobileOpen && (
        <div
          className="sidebar-backdrop"
          aria-hidden="true"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={`workspace-sidebar${collapsed ? " is-collapsed" : ""}${
          mobileOpen ? " is-mobile-open" : ""
        }`}
        aria-label="Workspace sidebar"
      >
        {/* A. ShopWise AI Identity */}
        <div className="sidebar-header">
          <div className="sidebar-brand">
            <span className="brand-mark" aria-hidden="true">
              <BrandIcon size={17} />
            </span>
            {!collapsed && <span className="sidebar-brand-name">Eshtrely · اشتريلي</span>}
          </div>

          <button
            type="button"
            className="sidebar-icon-btn desktop-only"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={onToggleCollapse}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              {collapsed ? (
                <path d="m9 18 6-6-6-6" />
              ) : (
                <path d="m15 18-6-6 6-6" />
              )}
            </svg>
          </button>

          <button
            type="button"
            className="sidebar-icon-btn mobile-only"
            aria-label="Close sidebar"
            onClick={onCloseMobile}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* B. New Conversation (local draft + cooldown) */}
        <div className="sidebar-section">
          <button
            type="button"
            className="sidebar-new-btn"
            disabled={newConversationCooldown}
            onClick={() => {
              onCloseMobile();
              onNewConversation();
            }}
            title="New conversation"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" aria-hidden="true">
              <path d="M12 5v14M5 12h14" />
            </svg>
            {!collapsed && (
              <span>
                {newConversationCooldown
                  ? getSiteText(language).ready
                  : getSiteText(language).newConversation}
              </span>
            )}
          </button>
        </div>

        {/* Scrollable Middle: Pinned + Recent Conversations + AI Memories */}
        {!collapsed && (
          <div className="sidebar-scroll">
            {visibleConversations.length > 0 && (
              <div className="sidebar-search-wrap">
                <label htmlFor="conv-search" className="sr-only">
                  {getSiteText(language).searchConversations}
                </label>
                <input
                  id="conv-search"
                  type="search"
                  className="sidebar-search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder={getSiteText(language).searchConversations}
                />
              </div>
            )}

            {pinnedConversations.length > 0 && (
              <section className="sidebar-group" aria-label="Pinned conversations">
                <div className="sidebar-group-title">Pinned</div>
                <ul className="sidebar-list">
                  {pinnedConversations.map((c) => renderConversationRow(c, true))}
                </ul>
              </section>
            )}

            {/* C. Conversation History */}
            <section className="sidebar-group" aria-label={getSiteText(language).yourConversations}>
              <div className="sidebar-group-title">{getSiteText(language).yourConversations}</div>

              {recentConversations.length === 0 ? (
                <p className="sidebar-empty">
                  {visibleConversations.length === 0
                    ? getSiteText(language).noConversationsYet
                    : pinnedConversations.length > 0 && !query
                      ? getSiteText(language).allPinned
                      : getSiteText(language).noMatchingConvs}
                </p>
              ) : (
                <>
                  <ul className="sidebar-list">
                    {displayedRecent.map((c) => renderConversationRow(c, false))}
                  </ul>
                  {hasMoreRecent && (
                    <button
                      type="button"
                      className="sidebar-load-more-btn"
                      onClick={() =>
                        setVisibleCount((prev) => prev + CONV_PAGE_SIZE)
                      }
                    >
                      Load more ({recentConversations.length - visibleCount} more)
                    </button>
                  )}
                </>
              )}
            </section>

            {/* D. Your AI Memories */}
            <section className="sidebar-group" aria-label="Your AI Memories">
              <button
                type="button"
                className="sidebar-collapse-header"
                aria-expanded={memoriesExpanded}
                onClick={() => setMemoriesExpanded((prev) => !prev)}
              >
                <span className="sidebar-group-title" style={{ margin: 0 }}>
                  {getSiteText(language).aiMemories}
                </span>
                <span className="sidebar-count-wrap">
                  <span className="sidebar-count">{memories.length}</span>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    {memoriesExpanded ? (
                      <path d="m18 15-6-6-6 6" />
                    ) : (
                      <path d="m6 9 6 6 6-6" />
                    )}
                  </svg>
                </span>
              </button>

              {memoriesExpanded && (
                <div className="sidebar-memories-body">
                  {memoriesLoading ? (
                    <p className="sidebar-empty">{getSiteText(language).loadingMemories}</p>
                  ) : memories.length === 0 ? (
                    <p className="sidebar-empty">
                      {getSiteText(language).noMemoriesYet}
                    </p>
                  ) : (
                    <ul className="sidebar-memory-list">
                      {memories.map((mem) => (
                        <li key={mem.id} className="sidebar-memory-item">
                          <span className="sidebar-memory-label">
                            {mem.label}
                          </span>
                          <span
                            className={`sidebar-memory-tag ${
                              mem.constraint_type === "required"
                                ? "tag-required"
                                : "tag-preferred"
                            }`}
                          >
                            {mem.constraint_type === "required"
                              ? getSiteText(language).requiredTag
                              : getSiteText(language).preferredTag}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}

                  <button
                    type="button"
                    className="sidebar-manage-btn"
                    onClick={() => {
                      setMemoryError(null);
                      setManageOpen(true);
                    }}
                  >
                    {getSiteText(language).manageMemories}
                  </button>
                </div>
              )}
            </section>
          </div>
        )}

        {/* E. Bottom Sidebar Area */}
        <div className="sidebar-footer">
          {!collapsed && budget && (
            <NavLink
              to="/settings"
              onClick={onCloseMobile}
              className="sidebar-budget-pill tabular"
            >
              <span>{getUiText(language).remainingBudget}</span>
              <strong>{formatMoney(budget.remaining_amount, language)}</strong>
            </NavLink>
          )}

          <NavLink
            to="/cart"
            onClick={onCloseMobile}
            className={({ isActive }) =>
              `sidebar-footer-link${isActive ? " is-active" : ""}`
            }
            title="Cart"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="9" cy="21" r="1" />
              <circle cx="20" cy="21" r="1" />
              <path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6" />
            </svg>
            {!collapsed && (
              <span style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                <span>{getSiteText(language).cart}</span>
                {cartCount > 0 && (
                  <span className="sidebar-count tabular">{cartCount}</span>
                )}
              </span>
            )}
          </NavLink>

          <NavLink
            to="/orders"
            onClick={onCloseMobile}
            className={({ isActive }) =>
              `sidebar-footer-link${isActive ? " is-active" : ""}`
            }
            title={getSiteText(language).orders}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z" />
              <path d="M3 6h18" />
              <path d="M16 10a4 4 0 0 1-8 0" />
            </svg>
            {!collapsed && <span>{getSiteText(language).orders}</span>}
          </NavLink>

          <NavLink
            to="/settings"
            onClick={onCloseMobile}
            className={({ isActive }) =>
              `sidebar-footer-link${isActive ? " is-active" : ""}`
            }
            title={getSiteText(language).settings}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z" />
              <circle cx="12" cy="12" r="3" />
            </svg>
            {!collapsed && <span>{getSiteText(language).settings}</span>}
          </NavLink>

          <div className="sidebar-user-row">
            <div className="sidebar-avatar" aria-hidden="true">
              {initials}
            </div>
            {!collapsed && (
              <div className="sidebar-user-meta">
                <div className="sidebar-user-name">
                  {user?.display_name ?? "Account"}
                </div>
                {user?.email && (
                  <div className="sidebar-user-email">{user.email}</div>
                )}
              </div>
            )}
            <button
              type="button"
              className="sidebar-icon-btn"
              aria-label="Logout"
              title="Logout"
              onClick={() => setLogoutConfirmOpen(true)}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
                <polyline points="16 17 21 12 16 7" />
                <line x1="21" y1="12" x2="9" y2="12" />
              </svg>
            </button>
          </div>
        </div>
      </aside>

      {/* Delete Conversation Confirmation Modal */}
      {deleteTarget && (
        <div
          className="modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-conv-title"
        >
          <div
            className="modal-card card form-stack"
            style={{ maxWidth: "400px" }}
          >
            <h2
              id="delete-conv-title"
              className="section-title"
              style={{ fontSize: "1.15rem" }}
            >
              Delete conversation?
            </h2>
            <p className="muted" style={{ margin: 0 }}>
              Remove <strong>{deleteTarget.title}</strong> from your sidebar.
            </p>
            <div className="row-actions" style={{ justifyContent: "flex-end" }}>
              <button
                type="button"
                className="btn btn-secondary btn-pill"
                onClick={() => setDeleteTarget(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger btn-pill"
                onClick={handleConfirmDeleteConv}
              >
                Confirm delete
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Logout Confirmation Modal */}
      {logoutConfirmOpen && (
        <div
          className="modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-labelledby="logout-confirm-title"
        >
          <div
            className="modal-card card form-stack"
            style={{ maxWidth: "400px" }}
          >
            <h2
              id="logout-confirm-title"
              className="section-title"
              style={{ fontSize: "1.15rem" }}
            >
              {getSiteText(language).logoutTitle}
            </h2>
            <p className="muted" style={{ margin: 0 }}>
              {getSiteText(language).logoutBody}
            </p>
            <div className="row-actions" style={{ justifyContent: "flex-end" }}>
              <button
                type="button"
                className="btn btn-secondary btn-pill"
                onClick={() => setLogoutConfirmOpen(false)}
              >
                {getSiteText(language).cancel}
              </button>
              <button
                type="button"
                className="btn btn-danger btn-pill"
                onClick={handleConfirmLogout}
              >
                {getSiteText(language).confirmLogout}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Manage Memories Modal */}
      {manageOpen && (
        <div
          className="modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-labelledby="manage-memories-title"
        >
          <div className="modal-card card form-stack">
            <div className="modal-header">
              <div>
                <h2
                  id="manage-memories-title"
                  className="section-title"
                  style={{ fontSize: "1.2rem" }}
                >
                  Manage AI Memories
                </h2>
                <p className="muted" style={{ margin: "2px 0 0" }}>
                  Only accepted preferences are stored in PostgreSQL.
                </p>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-pill"
                onClick={() => setManageOpen(false)}
              >
                Close
              </button>
            </div>

            {memoryError && (
              <div className="alert alert-error" role="alert">
                {memoryError}
              </div>
            )}

            {memories.length === 0 ? (
              <p className="muted" style={{ margin: 0 }}>
                No active memories saved yet. Ask the AI to remember your
                preferences in a conversation.
              </p>
            ) : (
              <div className="form-stack">
                {memories.map((memory) => (
                  <MemoryCard
                    key={memory.id}
                    kind="active"
                    item={memory}
                    busy={memoryBusy}
                    onSave={handleSaveMemory}
                    onDelete={handleDeleteMemory}
                  />
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
