import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, fmtTime, num } from "../api.js";
import { Evidence, Pill } from "./common.jsx";

export default function PhiReport() {
  const { id } = useParams();
  const [r, setR] = useState(null);
  const [near, setNear] = useState([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    setR(null);
    api(`/phi/reports/${id}`).then(setR).catch((e) => setErr(e.message));
    api(`/phi/reports/${id}/nearby`, { params: { radiusM: 200 } }).then(setNear).catch(() => {});
  }, [id]);
  if (err) return <div className="card err">{err}</div>;
  if (!r) return <div className="card">Loading…</div>;
  return (
    <>
      <div className="card">
        <h1>Report #{r.id} <Pill v={r.decision} /> <span className="muted">{r.trackingCode} {r.externalId && `· ${r.externalId}`}</span></h1>
        <p style={{ fontSize: 16 }}>{r.description}</p>
        <p className="muted">{fmtTime(r.reportedAt)} · lang {r.lang} · {num(r.lat, 6)}, {num(r.lon, 6)} ±{r.accuracyM ?? "?"} m ·
          {" "}{r.category || "–"} / {r.siteType || "–"} / {r.area || "–"}</p>
        <p>Incident <Link to={`/phi/incidents/${r.incidentId}`}>{r.incidentId}</Link> · engine: {r.decisionReason}
          {r.candidateIncidentId && <> · best candidate incident <Link to={`/phi/incidents/${r.candidateIncidentId}`}>{r.candidateIncidentId}</Link></>}
          {r.matchedReportId && <> · compared with <Link to={`/phi/reports/${r.matchedReportId}`}>#{r.matchedReportId}</Link></>}
          {r.phiDecision && <> · PHI: <b>{r.phiDecision}</b></>}</p>
      </div>
      <div className="card"><h2>Evidence on arrival</h2><Evidence ex={r.explanation} /></div>
      <div className="card">
        <h2>Other reports within 200 m (PostGIS)</h2>
        <table><thead><tr><th>#</th><th>m</th><th>Reported</th><th>Description</th><th>Incident</th></tr></thead>
          <tbody>{near.map((x) => <tr key={x.id}><td><Link to={`/phi/reports/${x.id}`}>{x.id}</Link></td><td>{x.distanceM}</td><td className="muted">{fmtTime(x.reportedAt)}</td><td>{x.description}</td><td><Link to={`/phi/incidents/${x.incidentId}`}>{x.incidentId}</Link></td></tr>)}</tbody>
        </table>
      </div>
    </>
  );
}
