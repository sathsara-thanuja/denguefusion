import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, fmtTime } from "../api.js";
import { Pill, STATUS_COLOR } from "./common.jsx";

export default function PhiIncidents() {
  const nav = useNavigate();
  const [status, setStatus] = useState("");
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api("/phi/incidents", { params: { status, limit: 500 } }).then(setRows).catch((e) => setErr(e.message)); }, [status]);
  return (
    <div className="card">
      <div className="toolbar">
        <h1 style={{ margin: 0 }}>Incidents</h1>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>{Object.keys(STATUS_COLOR).map((s) => <option key={s}>{s}</option>)}
        </select>
        {rows && <span className="muted">{rows.length} shown (latest activity first)</span>}
      </div>
      {err && <p className="err">{err}</p>}
      <table>
        <thead><tr><th>Incident</th><th>Status</th><th>Reports</th><th>Created</th><th>Updated</th></tr></thead>
        <tbody>{rows?.map((i) => (
          <tr key={i.id} className="click" onClick={() => nav(`/phi/incidents/${i.id}`)}>
            <td>{i.id}</td><td><Pill v={i.status} /></td><td>{i.reportCount}</td>
            <td className="muted">{fmtTime(i.createdAt)}</td><td className="muted">{fmtTime(i.updatedAt)}</td>
          </tr>))}
        </tbody>
      </table>
    </div>
  );
}
