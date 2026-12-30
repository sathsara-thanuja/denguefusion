import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, fmtTime, num } from "../api.js";

export default function PhiQueue() {
  const nav = useNavigate();
  const [state, setState] = useState("pending");
  const [kind, setKind] = useState("");
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { setRows(null); api("/phi/queue", { params: { state, kind } }).then(setRows).catch((e) => setErr(e.message)); }, [state, kind]);
  return (
    <div className="card">
      <h1>Review queue <span className="muted">deferred pairs (Possible Duplicate), highest S first</span></h1>
      <div className="toolbar">
        <select value={state} onChange={(e) => setState(e.target.value)}>
          <option value="pending">Pending</option><option value="confirmed">Confirmed</option>
          <option value="rejected">Rejected</option><option value="merged">Merged</option>
        </select>
        <select value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">All reasons</option><option value="review band">Review band</option>
          <option value="insufficient evidence">Insufficient evidence</option><option value="anti-chaining">Anti-chaining</option>
        </select>
        {rows && <span className="muted">{rows.length} items</span>}
      </div>
      {err && <p className="err">{err}</p>}
      <table>
        <thead><tr><th>#</th><th>S</th><th>E</th><th>f_K</th><th>Reason</th><th>New report</th><th>Candidate</th><th>Reported</th></tr></thead>
        <tbody>
          {rows?.map((r) => (
            <tr key={r.id} className="click" onClick={() => nav(`/phi/review/${r.id}`)}>
              <td>{r.id}</td><td><b>{num(r.score, 3)}</b></td><td>{num(r.coverage)}</td><td>{num(r.linkFraction)}</td>
              <td><span className="pill Possible">{r.kind}</span><div className="muted">{r.reason}</div></td>
              <td>{r.description}<div className="muted">{r.lang}{r.area ? ` · ${r.area}` : ""}</div></td>
              <td>incident {r.candidateIncidentId}<div className="muted">{r.candidateSize} reports</div></td>
              <td className="muted">{fmtTime(r.reportedAt)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows?.length === 0 && <p className="muted">Nothing here.</p>}
    </div>
  );
}
