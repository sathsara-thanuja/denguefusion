import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, fmtTime } from "../api.js";

export default function PhiLog() {
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState("");
  useEffect(() => { api("/phi/log", { params: { limit: 500 } }).then(setRows).catch((e) => setErr(e.message)); }, []);
  return (
    <div className="card">
      <h1>Action log <span className="muted">every PHI / admin action (NFR-06)</span></h1>
      {err && <p className="err">{err}</p>}
      <table>
        <thead><tr><th>Time</th><th>User</th><th>Action</th><th>Report</th><th>Incident</th><th>Review</th><th>Detail</th></tr></thead>
        <tbody>{rows.map((a) => (
          <tr key={a.id}><td className="muted">{fmtTime(a.at)}</td><td>{a.username}</td><td>{a.action}</td>
            <td>{a.reportId && <Link to={`/phi/reports/${a.reportId}`}>{a.reportId}</Link>}</td>
            <td>{a.incidentId && <Link to={`/phi/incidents/${a.incidentId}`}>{a.incidentId}</Link>}</td>
            <td>{a.reviewId && <Link to={`/phi/review/${a.reviewId}`}>{a.reviewId}</Link>}</td><td className="muted">{a.detail}</td></tr>))}
        </tbody>
      </table>
      {rows.length === 0 && <p className="muted">No actions yet.</p>}
    </div>
  );
}
