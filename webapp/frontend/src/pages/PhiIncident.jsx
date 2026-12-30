import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Circle, CircleMarker, MapContainer, TileLayer, Tooltip } from "react-leaflet";
import { api, fmtTime, num } from "../api.js";
import { Pill } from "./common.jsx";
import { OSM } from "./MapPicker.jsx";
import Steps from "./Steps.jsx";

const STATUSES = ["Submitted", "Being checked", "Site inspected", "Cleared"];

export default function PhiIncident() {
  const { id } = useParams();
  const [d, setD] = useState(null);
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const load = () => api(`/phi/incidents/${id}`).then(setD).catch((e) => setErr(e.message));
  useEffect(() => { setD(null); setErr(""); load(); }, [id]);

  const setStatus = async (status) => {
    setErr(""); setMsg("");
    try { await api(`/phi/incidents/${id}/status`, { method: "POST", body: { status, note } }); setNote(""); setMsg(`Status set to ${status}`); load(); }
    catch (e) { setErr(e.message); }
  };
  const detach = async (rid) => {
    setErr(""); setMsg("");
    try { const r = await api(`/phi/reports/${rid}/detach`, { method: "POST", body: { note } }); setMsg(`Report ${rid} moved to new incident ${r.newIncidentId}`); load(); }
    catch (e) { setErr(e.message); }
  };

  if (err && !d) return <div className="card err">{err}</div>;
  if (!d) return <div className="card">Loading…</div>;
  const { incident: inc, members } = d;
  const pts = members.filter((x) => x.lat != null).map((x) => [x.lat, x.lon]);
  const step = STATUSES.indexOf(inc.status);
  return (
    <>
      <div className="card">
        <h1>Incident {inc.id} <Pill v={inc.status} /> <span className="muted">{inc.reportCount} reports</span></h1>
        <Steps steps={STATUSES} step={step} english />
        <label>Note (optional, saved in the log)</label>
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. site visited, containers removed" />
        <p className="toolbar" style={{ marginTop: 10 }}>
          {STATUSES.slice(1).map((s) => (
            <button key={s} className={s === "Cleared" ? "ok" : "secondary"} disabled={inc.status === s} onClick={() => setStatus(s)}>
              {s === "Cleared" ? "Close as cleared" : `Mark: ${s}`}</button>
          ))}
          {inc.status === "Cleared" && <button className="secondary" onClick={() => setStatus("Being checked")}>Re-open</button>}
        </p>
        {inc.closedAt && <p className="muted">Closed {fmtTime(inc.closedAt)}. New reports here after this time count as a recurrence (status gate).</p>}
        {msg && <p className="okmsg">{msg}</p>}{err && <p className="err">{err}</p>}
        {d.pendingReviews.length > 0 && <p>Pending reviews: {d.pendingReviews.map((v) => <Link key={v.id} to={`/phi/review/${v.id}`} style={{ marginRight: 8 }}>#{v.id}</Link>)}</p>}
      </div>
      <div className="row">
        <div className="card">
          {pts.length > 0 && (
            <MapContainer bounds={pts} boundsOptions={{ padding: [40, 40], maxZoom: 19 }} className="map">
              <TileLayer {...OSM} maxZoom={19} />
              {members.filter((x) => x.lat != null).map((x) => (
                <React.Fragment key={x.id}>
                  {x.accuracyM && <Circle center={[x.lat, x.lon]} radius={x.accuracyM} pathOptions={{ weight: 1, fillOpacity: 0.05 }} />}
                  <CircleMarker center={[x.lat, x.lon]} radius={7} pathOptions={{ color: "#0d6e6e", fillOpacity: 0.8 }}>
                    <Tooltip>#{x.id}: {x.description}</Tooltip>
                  </CircleMarker>
                </React.Fragment>
              ))}
            </MapContainer>
          )}
        </div>
        <div className="card">
          <h2>Action log</h2>
          {d.log.length === 0 && <p className="muted">No actions yet.</p>}
          <table><tbody>{d.log.map((a) => <tr key={a.id}><td className="muted">{fmtTime(a.at)}</td><td>{a.username}</td><td>{a.action}<div className="muted">{a.detail}</div></td></tr>)}</tbody></table>
        </div>
      </div>
      <div className="card">
        <h2>Reports</h2>
        <table>
          <thead><tr><th>#</th><th>Reported</th><th>Description</th><th>Engine decision</th><th>S</th><th>E</th><th></th></tr></thead>
          <tbody>{members.map((x) => (
            <tr key={x.id}>
              <td><Link to={`/phi/reports/${x.id}`}>{x.id}</Link></td><td className="muted">{fmtTime(x.reportedAt)}</td>
              <td>{x.description}<div className="muted">{x.lang} · ±{x.accuracyM ?? "?"} m {x.phiDecision && `· PHI: ${x.phiDecision}`}</div></td>
              <td><Pill v={x.decision} /></td><td>{num(x.score, 3)}</td><td>{num(x.coverage)}</td>
              <td>{members.length > 1 && <button className="link" onClick={() => detach(x.id)} title="Wrongly merged: move to its own incident">Detach</button>}</td>
            </tr>))}
          </tbody>
        </table>
      </div>
    </>
  );
}
