import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { STATUS_COLOR } from "./common.jsx";

const Kpi = ({ label, value, sub }) => (
  <div className="card" style={{ margin: 0 }}><div className="muted">{label}</div><div className="kpi">{value ?? "–"} {sub && <small>{sub}</small>}</div></div>
);

export default function PhiDashboard() {
  const [s, setS] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api("/phi/stats").then(setS).catch((e) => setErr(e.message)); }, []);
  if (err) return <div className="card err">{err}</div>;
  if (!s) return <div className="card">Loading…</div>;
  const e = s.engine, ms = s.engineMs;
  const maxInc = Math.max(1, ...Object.values(s.incidentsByStatus));
  return (
    <>
      <div className="grid3" style={{ marginBottom: 16 }}>
        <Kpi label="Reports" value={s.reports} />
        <Kpi label="Incidents (clusters)" value={s.incidents} sub={`${s.inspectionsAvoided} inspections avoided`} />
        <Kpi label="Pending PHI reviews" value={s.reviews.pending || 0} />
        <Kpi label="Duplicate check time (mean)" value={ms.mean != null ? `${ms.mean} ms` : "–"} sub={ms.p95 != null ? `p95 ${ms.p95} ms` : ""} />
        <Kpi label="Checks under 2 s (NFR-01)" value={`${ms.under2s} / ${ms.n}`} />
        <Kpi label="Engine decisions" value={s.decisions.Duplicate || 0} sub={`dup · ${s.decisions["Possible Duplicate"] || 0} deferred · ${s.decisions["Non-Duplicate"] || 0} new`} />
      </div>
      <div className="row">
        <div className="card">
          <h2>Incidents by status</h2>
          <table><tbody>{Object.entries(s.incidentsByStatus).map(([k, v]) => (
            <tr key={k}><td style={{ width: 140 }}>{k}</td><td><div className="bar"><span style={{ width: `${100 * v / maxInc}%`, background: STATUS_COLOR[k] }} /></div></td><td style={{ width: 60 }}>{v}</td></tr>))}
          </tbody></table>
          <h3>Pending reviews by reason</h3>
          <table><tbody>{Object.entries(s.pendingByKind).map(([k, v]) => <tr key={k}><td>{k}</td><td>{v}</td></tr>)}</tbody></table>
        </div>
        <div className="card">
          <h2>Frozen engine settings</h2>
          <table><tbody>
            <tr><td>Engine</td><td>G-MSTEF {e.engineVersion}, method {e.method} (frozen {e.frozenAt}, tuned on {e.tunedOn})</td></tr>
            <tr><td>Weights</td><td>{Object.entries(e.weights).map(([k, v]) => `${k} ${v}`).join(" · ")}</td></tr>
            <tr><td>Three-way</td><td>θ_low {e.thetaLow} · θ_high {e.thetaHigh} · E_min {e.eMin} · φ {e.phi}</td></tr>
            <tr><td>Other</td><td>λ {e.lambdaDays} d · κ {e.kappa} · ρ {e.rho} · gates {e.gates.join(", ")}</td></tr>
            <tr><td>Lexicon</td><td>{e.lexicon} · CCN fitted on train split in {e.fitSeconds} s</td></tr>
          </tbody></table>
        </div>
      </div>
    </>
  );
}
