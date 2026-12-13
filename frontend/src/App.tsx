import {
  Component,
  useCallback,
  useEffect,
  useRef,
  useState,
  type ErrorInfo,
  type ReactNode,
} from "react";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
  useMatch,
  useNavigate,
} from "react-router-dom";
import {
  clearToken,
  getBudget,
  getCart,
  getMe,
  getProfile,
  getToken,
  listConversations,
  listMemories,
} from "./api";
import { getSiteText, type PreferredLanguage } from "./i18n";
import Sidebar from "./components/Sidebar";
import CartPage from "./pages/CartPage";
import LoginPage from "./pages/LoginPage";
import OrdersPage from "./pages/OrdersPage";
import SettingsPage, {
  applyUiPreferences,
  loadUiPreferences,
} from "./pages/SettingsPage";
import ShoppingPage from "./pages/ShoppingPage";
import type { ActiveMemory, Budget, Conversation, User } from "./types";

const AURORA_DOTS = Array.from({ length: 22 }, (_, idx) => ({
  id: idx,
  left: `${((idx * 17 + 7) % 94) + 3}%`,
  size: 4 + (idx % 4) * 2,
  duration: `${14 + (idx % 6) * 3}s`,
  delay: `${-(idx * 1.9)}s`,
  driftX: `${((idx % 5) - 2) * 18}px`,
}));

function AmbientBackdrop() {
  const glowRef = useRef<HTMLDivElement | null>(null);
  const trailRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = glowRef.current;
    const trail = trailRef.current;
    if (!el || !trail || typeof window.matchMedia !== "function") return;

    const coarseQuery = window.matchMedia("(pointer: coarse)");
    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (coarseQuery.matches || motionQuery.matches) return;

    let targetX = window.innerWidth / 2;
    let targetY = window.innerHeight / 2;
    let currentX = targetX;
    let currentY = targetY;
    let trailX = targetX;
    let trailY = targetY;
    let velX = 0;
    let velY = 0;
    let trailVelX = 0;
    let trailVelY = 0;
    let rafId = 0;
    let visible = false;

    const tick = () => {
      const dx = targetX - currentX;
      const dy = targetY - currentY;
      velX = velX * 0.74 + dx * 0.12;
      velY = velY * 0.74 + dy * 0.12;
      currentX += velX;
      currentY += velY;

      const tdx = currentX - trailX;
      const tdy = currentY - trailY;
      trailVelX = trailVelX * 0.84 + tdx * 0.048;
      trailVelY = trailVelY * 0.84 + tdy * 0.048;
      trailX += trailVelX;
      trailY += trailVelY;

      const speed = Math.min(Math.hypot(velX, velY), 38);
      const angle = Math.atan2(velY, velX) * (180 / Math.PI);
      const stretch = 1 + speed * 0.018;
      const squash = 1 - speed * 0.008;

      el.style.transform = `translate3d(${currentX}px, ${currentY}px, 0) rotate(${angle.toFixed(1)}deg) scale(${stretch.toFixed(3)}, ${squash.toFixed(3)})`;
      trail.style.transform = `translate3d(${trailX}px, ${trailY}px, 0)`;

      const moving =
        Math.abs(dx) > 0.25 ||
        Math.abs(dy) > 0.25 ||
        Math.abs(tdx) > 0.25 ||
        Math.abs(tdy) > 0.25 ||
        Math.abs(velX) > 0.1 ||
        Math.abs(velY) > 0.1 ||
        Math.abs(trailVelX) > 0.1 ||
        Math.abs(trailVelY) > 0.1;

      if (moving) {
        rafId = window.requestAnimationFrame(tick);
      } else {
        el.style.transform = `translate3d(${currentX}px, ${currentY}px, 0) scale(1, 1)`;
        rafId = 0;
      }
    };

    const getBaseOpacity = () => {
      const raw = document.documentElement.dataset.cursorGlowOpacity;
      const parsed = raw ? Number.parseFloat(raw) : 0.78;
      return Number.isFinite(parsed) ? parsed : 0.78;
    };

    const onMouseMove = (e: MouseEvent) => {
      targetX = e.clientX;
      targetY = e.clientY;
      const op = getBaseOpacity();
      if (!visible) {
        visible = true;
        currentX = targetX;
        currentY = targetY;
        trailX = targetX;
        trailY = targetY;
      }
      el.style.opacity = String(op);
      trail.style.opacity = String(Math.max(0, op - 0.04));
      if (!rafId) {
        rafId = window.requestAnimationFrame(tick);
      }
    };

    const onMouseLeave = () => {
      visible = false;
      el.style.opacity = "0";
      trail.style.opacity = "0";
    };

    window.addEventListener("mousemove", onMouseMove, { passive: true });
    document.addEventListener("mouseleave", onMouseLeave);

    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      document.removeEventListener("mouseleave", onMouseLeave);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, []);

  return (
    <>
      <div className="aurora-bg" aria-hidden="true">
        <div className="aurora-blob aurora-blob-1" />
        <div className="aurora-blob aurora-blob-2" />
        <div className="aurora-blob aurora-blob-3" />
        <div className="aurora-dots-layer">
          {AURORA_DOTS.map((dot) => (
            <span
              key={dot.id}
              className="aurora-dot"
              style={
                {
                  left: dot.left,
                  width: `${dot.size}px`,
                  height: `${dot.size}px`,
                  animationDuration: dot.duration,
                  animationDelay: dot.delay,
                  "--dot-drift-x": dot.driftX,
                } as React.CSSProperties
              }
            />
          ))}
        </div>
      </div>
      <div ref={trailRef} className="cursor-glow-trail" aria-hidden="true" />
      <div ref={glowRef} className="cursor-glow" aria-hidden="true" />
    </>
  );
}

function WorkspaceShell({
  view,
  forceDraft = false,
  conversationId,
}: {
  view: "shopping" | "settings" | "orders" | "cart";
  forceDraft?: boolean;
  conversationId?: string;
}) {
  const navigate = useNavigate();

  const [user, setUser] = useState<User | null>(null);
  const [budget, setBudget] = useState<Budget | null>(null);
  const [cartCount, setCartCount] = useState<number>(0);
  const [language, setLanguage] = useState<PreferredLanguage>("en");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [memories, setMemories] = useState<ActiveMemory[]>([]);
  const [memoriesLoading, setMemoriesLoading] = useState(true);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [newConvCooldown, setNewConvCooldown] = useState(false);
  const cooldownTimerRef = useRef<number | null>(null);

  const refreshConversations = useCallback(async () => {
    const convs = await listConversations();
    setConversations(convs);
    return convs;
  }, []);

  const refreshMemories = useCallback(async () => {
    setMemoriesLoading(true);
    try {
      const mems = await listMemories();
      setMemories(mems);
    } finally {
      setMemoriesLoading(false);
    }
  }, []);

  const refreshBudget = useCallback(async () => {
    const b = await getBudget();
    setBudget(b);
  }, []);

  const refreshCart = useCallback(async () => {
    try {
      const c = await getCart();
      setCartCount(c.total_items);
    } catch {
      // Ignore cart load failures
    }
  }, []);

  useEffect(() => {
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
    document.documentElement.lang = language;
  }, [language]);

  useEffect(() => {
    if (!getToken()) return;
    let active = true;

    Promise.all([
      getMe(),
      getBudget(),
      getProfile().catch(() => ({ preferred_language: "en" as const })),
      listConversations(),
      listMemories(),
      getCart().catch(() => null),
    ])
      .then(([u, b, p, convs, mems, cartData]) => {
        if (!active) return;
        setUser(u);
        setBudget(b);
        setLanguage(p?.preferred_language ?? "en");
        setConversations(convs);
        setMemories(mems);
        if (cartData) setCartCount(cartData.total_items);
      })
      .catch(() => {
        // 401 handled globally by shopwise:unauthorized
      })
      .finally(() => {
        if (active) setMemoriesLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    return () => {
      if (cooldownTimerRef.current !== null) {
        window.clearTimeout(cooldownTimerRef.current);
      }
    };
  }, []);

  if (!getToken()) {
    return <Navigate to="/login" replace />;
  }

  const handleNewConversation = () => {
    if (newConvCooldown) return;
    setNewConvCooldown(true);
    if (cooldownTimerRef.current !== null) {
      window.clearTimeout(cooldownTimerRef.current);
    }
    cooldownTimerRef.current = window.setTimeout(() => {
      setNewConvCooldown(false);
      cooldownTimerRef.current = null;
    }, 1500);
    navigate("/shopping");
  };

  const activeConversationId =
    view === "shopping" && !forceDraft
      ? conversationId ?? conversations[0]?.id
      : undefined;

  return (
    <div className="workspace-shell">
      <Sidebar
        user={user}
        budget={budget}
        cartCount={cartCount}
        language={language}
        conversations={conversations}
        activeConversationId={activeConversationId}
        memories={memories}
        memoriesLoading={memoriesLoading}
        onRefreshMemories={refreshMemories}
        onNewConversation={handleNewConversation}
        newConversationCooldown={newConvCooldown}
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((c) => !c)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <main className="workspace-main">
        {view === "shopping" && (
          <ShoppingPage
            conversationId={activeConversationId}
            conversations={conversations}
            budget={budget}
            cartCount={cartCount}
            language={language}
            onLanguageChanged={(lang) => setLanguage(lang)}
            onRefreshConversations={refreshConversations}
            onRefreshMemories={refreshMemories}
            onRefreshBudget={refreshBudget}
            onRefreshCart={refreshCart}
            onOpenMobileSidebar={() => setMobileOpen(true)}
          />
        )}

        {view === "settings" && (
          <div className="workspace-scroll-page">
            <div className="workspace-topbar">
              <button
                type="button"
                className="mobile-menu-btn"
                aria-label="Open menu"
                onClick={() => setMobileOpen(true)}
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <line x1="3" y1="6" x2="21" y2="6" />
                  <line x1="3" y1="12" x2="21" y2="12" />
                  <line x1="3" y1="18" x2="21" y2="18" />
                </svg>
              </button>
              <span className="topbar-title">{getSiteText(language).settings}</span>
            </div>
            <SettingsPage
              onBudgetChanged={(b) => setBudget(b)}
              onLanguageChanged={(lang) => setLanguage(lang)}
            />
          </div>
        )}

        {view === "orders" && (
          <div className="workspace-scroll-page">
            <div className="workspace-topbar">
              <button
                type="button"
                className="mobile-menu-btn"
                aria-label="Open menu"
                onClick={() => setMobileOpen(true)}
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <line x1="3" y1="6" x2="21" y2="6" />
                  <line x1="3" y1="12" x2="21" y2="12" />
                  <line x1="3" y1="18" x2="21" y2="18" />
                </svg>
              </button>
              <span className="topbar-title">{getSiteText(language).orders}</span>
            </div>
            <OrdersPage language={language} />
          </div>
        )}

        {view === "cart" && (
          <div className="workspace-scroll-page">
            <div className="workspace-topbar">
              <button
                type="button"
                className="mobile-menu-btn"
                aria-label="Open menu"
                onClick={() => setMobileOpen(true)}
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <line x1="3" y1="6" x2="21" y2="6" />
                  <line x1="3" y1="12" x2="21" y2="12" />
                  <line x1="3" y1="18" x2="21" y2="18" />
                </svg>
              </button>
              <span className="topbar-title">{getSiteText(language).cart}</span>
            </div>
            <CartPage language={language} onCartChanged={setCartCount} />
          </div>
        )}
      </main>
    </div>
  );
}

function WorkspaceRouter() {
  const location = useLocation();
  const convMatch = useMatch("/shopping/:conversationId");
  const path = location.pathname;

  if (path === "/memory") {
    return <Navigate to="/" replace />;
  }
  if (path === "/settings") {
    return <WorkspaceShell view="settings" />;
  }
  if (path === "/orders") {
    return <WorkspaceShell view="orders" />;
  }
  if (path === "/cart") {
    return <WorkspaceShell view="cart" />;
  }
  if (path === "/shopping") {
    return <WorkspaceShell view="shopping" forceDraft />;
  }
  if (convMatch?.params.conversationId) {
    return (
      <WorkspaceShell
        view="shopping"
        conversationId={convMatch.params.conversationId}
      />
    );
  }
  if (path === "/") {
    return <WorkspaceShell view="shopping" />;
  }
  return <Navigate to="/" replace />;
}

export function AppRoutes() {
  const navigate = useNavigate();

  useEffect(() => {
    applyUiPreferences(loadUiPreferences());
    const onUnauthorized = () => {
      clearToken();
      navigate("/login", { replace: true });
    };
    window.addEventListener("shopwise:unauthorized", onUnauthorized);
    return () => {
      window.removeEventListener("shopwise:unauthorized", onUnauthorized);
    };
  }, [navigate]);

  return (
    <>
      <AmbientBackdrop />
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="*" element={<WorkspaceRouter />} />
      </Routes>
    </>
  );
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

class AppErrorBoundary extends Component<
  { children: ReactNode },
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error.message || "Unexpected rendering error.",
    };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("ShopWise UI error:", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          style={{
            minHeight: "100vh",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: "24px",
          }}
        >
          <div className="card form-stack" style={{ maxWidth: "460px" }}>
            <h1 className="page-title">Something went wrong</h1>
            <p className="muted" style={{ margin: 0 }}>
              {this.state.message}
            </p>
            <div className="row-actions">
              <button
                type="button"
                className="btn btn-primary btn-pill"
                onClick={() => {
                  this.setState({ hasError: false, message: "" });
                  window.location.assign("/shopping");
                }}
              >
                Reload workspace
              </button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export default function App() {
  return (
    <AppErrorBoundary>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AppErrorBoundary>
  );
}
