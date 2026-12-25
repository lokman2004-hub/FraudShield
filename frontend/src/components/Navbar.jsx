import { request } from "../api/client";
import { useRef, useState, useEffect } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  ShieldCheck,
  LayoutDashboard,
  Files,
  TriangleAlert,
  Upload,
  Menu,
  X,
} from "lucide-react";
import "@fontsource-variable/inter/index.css";
import "./Navbar.css";

const links = [
  ["/tableau-de-bord", "Vue d’ensemble", LayoutDashboard],
  ["/imports", "Imports", Files],
  ["/alertes", "Alertes", TriangleAlert],
];
function Navbar({ user }) {
  const [open, setOpen] = useState(false);
  const [failed, fail] = useState(false);
  async function logout() {
    try {
      await request("/auth/logout", { method: "POST" });
      location.replace("/connexion");
    } catch {
      fail(true);
    }
  }
  const toggle = useRef(null);
  return (
    <header
      className="topbar"
      onKeyDown={(e) => {
        if (open && e.key === "Escape") {
          setOpen(false);
          toggle.current.focus();
        }
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <div className="topbar-inner">
        <Link className="wordmark" to="/tableau-de-bord">
          <ShieldCheck aria-hidden="true" />
          FraudShield
        </Link>
        <Link className="upload-link" to="/imports">
          <Upload aria-hidden="true" />
          Importer un CSV
        </Link>
        <button
          type="button"
          className="menu-toggle"
          ref={toggle}
          aria-controls="workspace-links"
          aria-expanded={open}
          aria-label={open ? "Fermer le menu" : "Ouvrir le menu"}
          onClick={() => setOpen(!open)}
        >
          {open ? <X /> : <Menu />}
        </button>
        <nav
          id="workspace-links"
          aria-label="Navigation principale"
          className={open ? "expanded" : ""}
        >
          {links.map(([path, title, Icon]) => (
            <NavLink key={path} to={path} onClick={() => setOpen(false)}>
              <Icon aria-hidden="true" />
              {title}
            </NavLink>
          ))}
          <details className="account">
            <summary>Mon compte</summary>
            <div>
              {user.email}
              <button onClick={logout}>Se déconnecter</button>
              {failed && <span role="alert">Échec de la déconnexion.</span>}
            </div>
          </details>
        </nav>
      </div>
    </header>
  );
}

export default function WorkspaceLayout() {
  const location = useLocation();
  const [user, setUser] = useState(null);
  const [error, fail] = useState("");
  useEffect(() => {
    let active = true;
    request("/auth/me")
      .then((data) => {
        if (active) setUser(data);
      })
      .catch((e) => {
        if (active) fail(e.message);
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (!user) return;
    const timer = setTimeout(
      () => window.location.replace("/connexion"),
      Math.max(0, Date.parse(user.expiration) - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [user]);
  if (error)
    return (
      <p role="alert">
        {error}{" "}
        <button onClick={() => window.location.reload()}>Réessayer</button>
      </p>
    );
  if (!user) return <p role="status">Vérification de la session…</p>;
  return (
    <div className="workspace">
      <Navbar user={user} key={location.key} />
      <Outlet />
    </div>
  );
}
