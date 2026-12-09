import { useEffect, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { clearToken, getMe } from "../api";
import type { User } from "../types";

export default function NavBar() {
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    let active = true;
    getMe()
      .then((u) => {
        if (active) setUser(u);
      })
      .catch(() => {
        // Handled by global 401 listener or ignored on unmount
      });
    return () => {
      active = false;
    };
  }, []);

  const handleLogout = () => {
    clearToken();
    navigate("/login", { replace: true });
  };

  return (
    <header className="navbar">
      <div className="navbar-inner">
        <div className="navbar-brand">
          <span className="brand-mark" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9L12 3z" />
              <path d="M19 16l.9 2.1L22 19l-2.1.9L19 22l-.9-2.1L16 19l2.1-.9L19 16z" />
            </svg>
          </span>
          <span>Eshtrely · اشتريلي</span>
          <span className="badge badge-demo">Demo — simulated stores</span>
        </div>

        <nav className="navbar-links" aria-label="Main navigation">
          <NavLink
            to="/"
            end
            className={({ isActive }) =>
              `nav-link${isActive ? " active" : ""}`
            }
          >
            Dashboard
          </NavLink>
          <NavLink
            to="/shopping"
            className={({ isActive }) =>
              `nav-link${isActive ? " active" : ""}`
            }
          >
            Shopping
          </NavLink>
          <NavLink
            to="/memory"
            className={({ isActive }) =>
              `nav-link${isActive ? " active" : ""}`
            }
          >
            Memory
          </NavLink>
          <NavLink
            to="/orders"
            className={({ isActive }) =>
              `nav-link${isActive ? " active" : ""}`
            }
          >
            Orders
          </NavLink>
        </nav>

        <div className="navbar-user">
          {user && <span className="user-pill">{user.display_name}</span>}
          <button
            type="button"
            className="btn btn-secondary btn-pill"
            onClick={handleLogout}
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <polyline points="16 17 21 12 16 7" />
              <line x1="21" y1="12" x2="9" y2="12" />
            </svg>
            Logout
          </button>
        </div>
      </div>
    </header>
  );
}
