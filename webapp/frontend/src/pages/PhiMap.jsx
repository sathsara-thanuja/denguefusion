import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CircleMarker, MapContainer, Popup, TileLayer, useMapEvents } from "react-leaflet";
import { api, fmtTime } from "../api.js";
import { STATUS_COLOR } from "./common.jsx";
import { COLOMBO, OSM } from "./MapPicker.jsx";

function Bounds({ onChange }) {
  const map = useMapEvents({ moveend: () => onChange(map.getBounds()) });
  useEffect(() => { onChange(map.getBounds()); }, []);
  return null;
}

export default function PhiMap() {
  const nav = useNavigate();
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState("");
  const [bbox, setBbox] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!bbox) return;
    api("/map/incidents", { params: { bbox, status } }).then(setRows).catch((e) => setErr(e.message));
  }, [bbox, status]);
  const onBounds = (b) => setBbox([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((x) => x.toFixed(5)).join(","));
  return (
    <div className="card">
      <div className="toolbar">
        <h1 style={{ margin: 0 }}>Incident map</h1>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>{Object.keys(STATUS_COLOR).map((s) => <option key={s}>{s}</option>)}
        </select>
        <span className="muted">{rows.length} incidents in view · dot size = reports · ring = pending review</span>
        {Object.entries(STATUS_COLOR).map(([s, c]) => <span key={s} className="muted"><span style={{ color: c }}>●</span> {s}</span>)}
      </div>
      {err && <p className="err">{err}</p>}
      <MapContainer center={COLOMBO} zoom={12} className="map tall">
        <TileLayer {...OSM} />
        <Bounds onChange={onBounds} />
        {rows.map((i) => (
          <CircleMarker key={i.id} center={[i.lat, i.lon]} radius={Math.min(4 + 2 * Math.sqrt(i.reportCount), 18)}
            pathOptions={{ color: i.pendingReviews ? "#b26a00" : STATUS_COLOR[i.status], weight: i.pendingReviews ? 3 : 1,
                           fillColor: STATUS_COLOR[i.status], fillOpacity: 0.65 }}>
            <Popup>
              <b>Incident {i.id}</b> · {i.status}<br />{i.reportCount} reports · last {fmtTime(i.lastReportAt)}<br />
              {i.pendingReviews > 0 && <>{i.pendingReviews} pending review(s)<br /></>}
              <button className="link" onClick={() => nav(`/phi/incidents/${i.id}`)}>Open incident →</button>
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}
