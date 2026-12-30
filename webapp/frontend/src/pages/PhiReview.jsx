import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Circle, CircleMarker, MapContainer, Polyline, TileLayer, Tooltip } from "react-leaflet";
import { api, fmtTime, num } from "../api.js";
import { Evidence, Pill } from "./common.jsx";
import { OSM } from "./MapPicker.jsx";

function ReportBox({ r, title, cls }) {
  if (!r) return <div className={"box " + cls}><h3>{title}</h3><p className="muted">–</p></div>;
  return (
    <div className={"box " + cls}>
      <h3>{title} <Link to={`/phi/reports/${r.id}`} className="muted">#{r.id}</Link></h3>
      <p style={{ fontSize: 16 }}>{r.description}</p>
      <div className="muted">
        {fmtTime(r.reportedAt)} · lang {r.lang || "?"} · {r.accuracyM != null ? `GPS ±${r.accuracyM} m` : "GPS accuracy not given (engine uses 30 m)"}<br />
        {r.category || "–"} · {r.siteType || "–"} · {r.area || "–"} {r.externalId && `· ${r.externalId}`}
      </div>
    </div>
  );
}

export default function PhiReview() {
  const { id } = useParams();
  const nav = useNavigate();
  const [d, setD] = useState(null);
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => api(`/phi/reviews/${id}`).then(setD).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, [id]);

  const act = async (what) => {
    setBusy(true); setErr("");
    try {
      await api(`/phi/reviews/${id}/${what}`, { method: "POST", body: { note } });
      const q = await api("/phi/queue");
      const next = q.find((x) => String(x.id) !== String(id));
      nav(next ? `/phi/review/${next.id}` : "/phi/queue");
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  if (err && !d) return <div className="card err">{err}</div>;
  if (!d) return <div className="card">Loading…</div>;
  const { review: v, report: r, matched: m, members } = d;
  const pts = [r, ...members].filter((x) => x.lat != null);
  const bounds = pts.length ? pts.map((x) => [x.lat, x.lon]) : null;
  return (
    <>
      <div className="card">
        <div className="toolbar" style={{ justifyContent: "space-between" }}>
          <h1 style={{ margin: 0 }}>Review #{v.id} <span className="pill Possible">{v.kind}</span> <Pill v={v.state} /></h1>
          <Link to="/phi/queue">← queue</Link>
        </div>
        <p className="muted">{v.reason}. Is the new report the same breeding site as incident <Link to={`/phi/incidents/${v.candidateIncidentId}`}>{v.candidateIncidentId}</Link> ({members.length} reports)?
          {d.distanceM != null && <> Distance to the compared report: <b>{d.distanceM} m</b>.</>}</p>
        <div className="side">
          <ReportBox r={r} title="New report (deferred)" cls="new" />
          <ReportBox r={m} title="Compared with (cluster medoid)" cls="old" />
        </div>
      </div>
      <div className="row">
        <div className="card">
          <h2>Map</h2>
          {bounds && (
            <MapContainer bounds={bounds} boundsOptions={{ padding: [40, 40], maxZoom: 19 }} className="map">
              <TileLayer {...OSM} maxZoom={19} />
              {members.map((x) => x.lat != null && (
                <React.Fragment key={x.id}>
                  {x.accuracyM && <Circle center={[x.lat, x.lon]} radius={x.accuracyM} pathOptions={{ color: "#0d6e6e", weight: 1, fillOpacity: 0.05 }} />}
                  <CircleMarker center={[x.lat, x.lon]} radius={x.id === m?.id ? 9 : 6} pathOptions={{ color: "#0d6e6e", fillOpacity: 0.8 }}>
                    <Tooltip>#{x.id} {x.id === m?.id ? "(medoid) " : ""}S={num(x.S, 2)}: {x.description}</Tooltip>
                  </CircleMarker>
                </React.Fragment>
              ))}
              {r.accuracyM && <Circle center={[r.lat, r.lon]} radius={r.accuracyM} pathOptions={{ color: "#b26a00", weight: 1, fillOpacity: 0.08 }} />}
              <CircleMarker center={[r.lat, r.lon]} radius={9} pathOptions={{ color: "#b26a00", fillColor: "#ffb74d", fillOpacity: 1 }}>
                <Tooltip permanent direction="top">new</Tooltip>
              </CircleMarker>
              {m?.lat != null && <Polyline positions={[[r.lat, r.lon], [m.lat, m.lon]]} pathOptions={{ color: "#b26a00", dashArray: "4 4" }} />}
            </MapContainer>
          )}
          <p className="muted">Orange = new report, teal = reports of the candidate incident (big dot = medoid). Circles = GPS accuracy.</p>
        </div>
        <div className="card">
          <h2>Decision</h2>
          {v.state === "pending" ? (
            <>
              <label>Note (optional, saved in the log)</label>
              <textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. same coconut shell pile, checked on site" />
              {err && <p className="err">{err}</p>}
              <p className="toolbar" style={{ marginTop: 12 }}>
                <button className="danger" disabled={busy} onClick={() => act("confirm")}>Confirm duplicate (merge)</button>
                <button className="ok" disabled={busy} onClick={() => act("reject")}>Not a duplicate</button>
              </p>
              <p className="muted">Confirm moves the new report into incident {v.candidateIncidentId}. Not a duplicate keeps it as its own incident.</p>
            </>
          ) : <p>Decided: <b>{v.state}</b> {fmtTime(v.decidedAt)} {v.note && `· ${v.note}`}</p>}
          <h3>Other reports in the candidate incident</h3>
          <table><thead><tr><th>#</th><th>S to new</th><th>Description</th></tr></thead>
            <tbody>{members.map((x) => <tr key={x.id}><td>{x.id}{x.id === m?.id && " ★"}</td><td>{num(x.S, 3)}</td><td>{x.description}<div className="muted">{fmtTime(x.reportedAt)}</div></td></tr>)}</tbody>
          </table>
        </div>
      </div>
      <div className="card">
        <h2>Evidence breakdown (new report vs medoid)</h2>
        <Evidence ex={r.explanation} />
      </div>
    </>
  );
}
