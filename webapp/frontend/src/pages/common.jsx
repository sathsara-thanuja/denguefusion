import React from "react";
import { num } from "../api.js";

export const Pill = ({ v }) => (v ? <span className={"pill " + String(v).split(/[ -]/)[0]}>{v}</span> : null);
export const STATUS_COLOR = { "Submitted": "#1565c0", "Being checked": "#b26a00", "Site inspected": "#6a1b9a", "Cleared": "#2e7d32" };

const NAMES = { T: "Text (CCN)", G: "Spatial kernel", M: "Temporal decay", C: "Context fields" };

function featureNote(k, d) {
  if (!d) return "";
  if (k === "T") {
    const parts = [];
    if (d.shared?.length) parts.push(`shared concepts: ${d.shared.join(", ")}`);
    if (d.onlyA?.length || d.onlyB?.length) parts.push(`only new: ${(d.onlyA || []).join(", ") || "–"}; only other: ${(d.onlyB || []).join(", ") || "–"}`);
    parts.push(`${d.langA || "?"} vs ${d.langB || "?"}`);
    if (d.tConcept != null) parts.push(`concept ${num(d.tConcept)} / n-gram ${num(d.tNgram)}`);
    return parts.join(" · ") + (d.reason ? ` · ${d.reason}` : "");
  }
  if (k === "G") return d.distanceM != null || d.dM != null
    ? `d = ${num(d.distanceM ?? d.dM, 1)} m, σ = ${num(d.sigmaM ?? d.sigma, 1)} m, d/σ = ${num(d.dOverSigma)}${d.siteClass ? `, site class ${d.siteClass}` : ""}${d.accuracyDefaulted ? ", GPS accuracy defaulted" : ""}`
    : d.reason || "";
  if (k === "M") return d.deltaDays != null ? `Δt = ${num(d.deltaDays)} days, λ = ${d.lambdaDays} d${d.statusReset ? " · STATUS RESET (earlier report cleared)" : ""}` : d.reason || "";
  if (k === "C") return d.reason ? `${d.reason}${d.differ?.length ? ` · differ: ${d.differ.join(", ")}` : ""}` : "";
  return "";
}

export function Evidence({ ex }) {
  if (!ex || !ex.features) return <p className="muted">No comparison was made (no candidate incident nearby).</p>;
  const gates = ex.gates || {};
  return (
    <div>
      <div className="toolbar">
        <span className="kpi">S = {num(ex.S, 3)}</span>
        <span className="kpi">E = {num(ex.E, 2)} <small>(E_min {ex.eMin})</small></span>
        <span className="muted">θ_low {ex.thetaLow} · θ_high {ex.thetaHigh} · φ {ex.phi} · f_K {num(ex.linkFraction)}</span>
      </div>
      <table>
        <thead><tr><th>Evidence</th><th>Score</th><th>Available</th><th>Weight w′</th><th>w′·s</th><th style={{ width: "40%" }}>Why</th></tr></thead>
        <tbody>
          {["T", "G", "M", "C"].map((k) => {
            const f = ex.features[k];
            return (
              <tr key={k} style={{ opacity: f.mask ? 1 : 0.55 }}>
                <td><b>{k}</b> <span className="muted">{NAMES[k]}</span></td>
                <td><div className="bar" title={f.score}><span style={{ width: `${100 * f.score}%` }} /></div>{num(f.score, 3)}</td>
                <td>{f.mask ? "yes" : "missing"}</td>
                <td>{num(f.weightUsed, 3)} <span className="muted">(base {f.baseWeight})</span></td>
                <td>{num(f.contribution, 3)}</td>
                <td className="muted">{featureNote(k, f.details)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p style={{ marginTop: 10 }}>
        Gates:{" "}
        {[["space", "spatial veto"], ["status", "status reset"], ["conflict", "container conflict"]].map(([g, n]) => (
          <span key={g} className={"gate" + ((gates[g] ?? 1) < 1 ? " fired" : "")}>{n} = {num(gates[g] ?? 1, 2)}</span>
        ))}
        <span className="muted"> · before gates Σw′s = {num(ex.base, 3)} · {ex.comparisons} comparisons, {num(ex.totalMs, 1)} ms</span>
      </p>
      <details><summary>Raw engine details</summary><pre>{JSON.stringify(ex.features, null, 1)}</pre></details>
    </div>
  );
}
