import { useEffect, useState } from "react";
import { api, Me, session } from "./api";
import Contracts from "./pages/Contracts";
import Countries from "./pages/Countries";
import HeatMap from "./pages/HeatMap";
import Login from "./pages/Login";
import Methodology from "./pages/Methodology";
import Privacy from "./pages/Privacy";
import Register from "./pages/Register";
import Report from "./pages/Report";
import VendorDetail from "./pages/VendorDetail";

const NAV = [
  { path: "register", label: "Risk register", icon: "▤" },
  { path: "heatmap", label: "Heat map", icon: "▦" },
  { path: "countries", label: "Country risk", icon: "◍" },
  { path: "privacy", label: "Privacy", icon: "◈" },
  { path: "contracts", label: "Contracts", icon: "▧" },
  { path: "report", label: "Executive report", icon: "◧" },
  { path: "methodology", label: "Methodology", icon: "∑" },
];

function useRoute(): string[] {
  const read = () => (window.location.hash.replace(/^#\/?/, "") || "register").split("?")[0].split("/");
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const on = () => { setRoute(read()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

export const go = (path: string) => { window.location.hash = `#/${path}`; };

export default function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [checking, setChecking] = useState(Boolean(session.get()));
  const route = useRoute();

  useEffect(() => {
    if (session.get()) api.me().then(setMe).catch(() => session.clear()).finally(() => setChecking(false));
    const out = () => setMe(null);
    window.addEventListener("viq:signed-out", out);
    return () => window.removeEventListener("viq:signed-out", out);
  }, []);

  if (checking) return null;
  if (!me) return <Login onSignedIn={() => api.me().then(setMe)} />;

  const can = (p: string) => me.permissions.includes(p);
  const [page, id] = route;
  const signOut = async () => { await api.logout().catch(() => undefined); session.clear(); setMe(null); };

  return (
    <div className="shell">
      <aside className="side">
        <div className="brand"><span className="logo" aria-hidden>V</span>VendorIQ</div>
        <nav>
          {NAV.map((n) => (
            <a key={n.path} href={`#/${n.path}`} className={page === n.path || (page === "vendors" && n.path === "register") ? "active" : ""}>
              <span className="icon" aria-hidden>{n.icon}</span>{n.label}
            </a>
          ))}
        </nav>
        <div className="side-foot">Third-party risk · v0.1</div>
      </aside>
      <main>
        <header className="top">
          <div className="org">
            <strong>{me.tenant_name}</strong>
            {me.is_sample && <span className="sample-tag">Fictional sample data</span>}
          </div>
          <div className="who">
            <span>{me.user.display_name}</span>
            <span className="role">{me.user.role.replace("_", " ")}</span>
            <button className="ghost" onClick={signOut}>Sign out</button>
          </div>
        </header>
        <div className="content">
          {page === "register" && <Register />}
          {page === "vendors" && id && <VendorDetail id={id} canReassess={can("vendors:edit")} />}
          {page === "heatmap" && <HeatMap />}
          {page === "countries" && <Countries />}
          {page === "privacy" && <Privacy />}
          {page === "contracts" && <Contracts canReview={can("contracts:review")} />}
          {page === "report" && <Report canExport={can("reports:export")} />}
          {page === "methodology" && <Methodology />}
        </div>
      </main>
    </div>
  );
}
