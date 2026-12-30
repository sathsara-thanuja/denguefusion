import React, { useEffect, useState } from "react";
import { Link, NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { getAuth, setAuth } from "./api.js";
import { LANGS, LangContext, T } from "./i18n.js";
import Home from "./pages/Home.jsx";
import ReportForm from "./pages/ReportForm.jsx";
import Track from "./pages/Track.jsx";
import Login from "./pages/Login.jsx";
import MyReports from "./pages/MyReports.jsx";
import PhiQueue from "./pages/PhiQueue.jsx";
import PhiReview from "./pages/PhiReview.jsx";
import PhiMap from "./pages/PhiMap.jsx";
import PhiIncidents from "./pages/PhiIncidents.jsx";
import PhiIncident from "./pages/PhiIncident.jsx";
import PhiReport from "./pages/PhiReport.jsx";
import PhiLog from "./pages/PhiLog.jsx";
import PhiDashboard from "./pages/PhiDashboard.jsx";
import AdminUsers from "./pages/AdminUsers.jsx";

function useAuth() {
  const [auth, set] = useState(getAuth());
  useEffect(() => {
    const f = () => set(getAuth());
    window.addEventListener("df-auth", f);
    return () => window.removeEventListener("df-auth", f);
  }, []);
  return auth;
}

function Phi({ auth, children, admin }) {
  const role = auth?.user?.role;
  if (!role) return <Navigate to="/login?next=phi" replace />;
  if (admin ? role !== "admin" : !["phi", "admin"].includes(role)) return <div className="card">This page is for {admin ? "admins" : "PHI staff"} only.</div>;
  return children;
}

export default function App() {
  const [lang, setLangState] = useState(localStorage.getItem("df_lang") || "si");
  const setLang = (l) => { localStorage.setItem("df_lang", l); setLangState(l); };
  const auth = useAuth();
  const nav = useNavigate();
  const t = T[lang];
  const role = auth?.user?.role;
  const staff = role === "phi" || role === "admin";

  return (
    <LangContext.Provider value={{ lang, setLang }}>
      <header className="top">
        <Link to="/" className="brand">🦟 {t.appName}</Link>
        <nav>
          {!staff && <NavLink to="/report">{t.report}</NavLink>}
          {!staff && <NavLink to="/track">{t.track}</NavLink>}
          {role === "citizen" && <NavLink to="/my">{t.myReports}</NavLink>}
          {staff && <>
            <NavLink to="/phi/queue">Review queue</NavLink>
            <NavLink to="/phi/map">Incident map</NavLink>
            <NavLink to="/phi/incidents">Incidents</NavLink>
            <NavLink to="/phi/dashboard">Dashboard</NavLink>
            <NavLink to="/phi/log">Action log</NavLink>
            {role === "admin" && <NavLink to="/admin/users">Users</NavLink>}
          </>}
        </nav>
        <div className="right">
          {!staff && (
            <select value={lang} onChange={(e) => setLang(e.target.value)} aria-label="language">
              {Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          )}
          {auth ? (
            <button className="link" onClick={() => { setAuth(null); nav("/"); }}>
              {auth.user.username} · {staff ? "Log out" : t.logout}
            </button>
          ) : (
            <NavLink to="/login">{t.login}</NavLink>
          )}
        </div>
      </header>
      <main>
        <Routes>
          <Route path="/" element={staff ? <Navigate to="/phi/queue" /> : <Home />} />
          <Route path="/report" element={<ReportForm />} />
          <Route path="/track" element={<Track />} />
          <Route path="/track/:code" element={<Track />} />
          <Route path="/login" element={<Login />} />
          <Route path="/my" element={<MyReports />} />
          <Route path="/phi/queue" element={<Phi auth={auth}><PhiQueue /></Phi>} />
          <Route path="/phi/review/:id" element={<Phi auth={auth}><PhiReview /></Phi>} />
          <Route path="/phi/map" element={<Phi auth={auth}><PhiMap /></Phi>} />
          <Route path="/phi/incidents" element={<Phi auth={auth}><PhiIncidents /></Phi>} />
          <Route path="/phi/incidents/:id" element={<Phi auth={auth}><PhiIncident /></Phi>} />
          <Route path="/phi/reports/:id" element={<Phi auth={auth}><PhiReport /></Phi>} />
          <Route path="/phi/dashboard" element={<Phi auth={auth}><PhiDashboard /></Phi>} />
          <Route path="/phi/log" element={<Phi auth={auth}><PhiLog /></Phi>} />
          <Route path="/admin/users" element={<Phi auth={auth} admin><AdminUsers /></Phi>} />
          <Route path="*" element={<div className="card">Page not found. <Link to="/">Home</Link></div>} />
        </Routes>
      </main>
    </LangContext.Provider>
  );
}
