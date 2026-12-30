import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useT } from "../i18n.js";
import { TrackCard } from "./Track.jsx";

export default function MyReports() {
  const { t } = useT();
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api("/my/reports").then(setRows).catch((e) => setErr(e.message)); }, []);
  return (
    <div className="card">
      <h1>{t.myReports}</h1>
      {err && <p className="err">{err}</p>}
      {rows?.length === 0 && <p className="muted">–</p>}
      {rows?.map((d) => <TrackCard key={d.trackingCode} d={d} />)}
    </div>
  );
}
