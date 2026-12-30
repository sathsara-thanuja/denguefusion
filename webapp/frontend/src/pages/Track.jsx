import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, fmtTime } from "../api.js";
import { useT } from "../i18n.js";
import Steps from "./Steps.jsx";

export default function Track() {
  const { t } = useT();
  const { code } = useParams();
  const nav = useNavigate();
  const [input, setInput] = useState(code || "");
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!code) return;
    setErr(""); setData(null);
    api(`/reports/track/${encodeURIComponent(code)}`).then(setData).catch((e) => setErr(e.message));
  }, [code]);

  return (
    <div className="card">
      <h1>{t.track}</h1>
      <form className="toolbar" onSubmit={(e) => { e.preventDefault(); nav(`/track/${input.trim().toUpperCase()}`); }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="DF-XXXXXX" style={{ maxWidth: 220 }} aria-label={t.enterCode} />
        <button>{t.find}</button>
      </form>
      {err && <p className="err">{err}</p>}
      {data && <TrackCard d={data} />}
    </div>
  );
}

export function TrackCard({ d }) {
  const { t } = useT();
  return (
    <div style={{ borderTop: "1px solid var(--line)", paddingTop: 12, marginTop: 12 }}>
      <div className="muted">{d.trackingCode} · {t.reportedOn} {fmtTime(d.reportedAt)}</div>
      <p>{d.description}</p>
      <Steps steps={d.steps} step={d.step} />
      {d.reportsAtSameSite > 1 && <p className="muted">{d.reportsAtSameSite} {t.sameSite}</p>}
    </div>
  );
}
