import React from "react";
import { Link } from "react-router-dom";
import { useT } from "../i18n.js";

export default function Home() {
  const { t } = useT();
  return (
    <div className="card" style={{ textAlign: "center", padding: 40 }}>
      <h1 style={{ fontSize: 26 }}>{t.appName}</h1>
      <p>{t.tagline}</p>
      <p style={{ display: "flex", gap: 12, justifyContent: "center", marginTop: 24 }}>
        <Link className="btn" to="/report">{t.report}</Link>
        <Link className="btn secondary" to="/track">{t.track}</Link>
      </p>
      <p className="muted" style={{ marginTop: 30 }}>PHI staff: <Link to="/login?next=phi">log in</Link></p>
    </div>
  );
}
