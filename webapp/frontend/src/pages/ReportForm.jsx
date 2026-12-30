import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { useT } from "../i18n.js";
import MapPicker from "./MapPicker.jsx";

export default function ReportForm() {
  const { t, lang } = useT();
  const [vocab, setVocab] = useState(null);
  const [f, setF] = useState({ description: "", category: "", siteType: "", area: "" });
  const [loc, setLoc] = useState(null);       // {lat, lon}
  const [acc, setAcc] = useState(null);       // metres, null = hand-placed pin
  const [fly, setFly] = useState(null);
  const [gps, setGps] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);

  useEffect(() => { api("/vocab").then(setVocab).catch((e) => setErr(e.message)); }, []);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const useGps = () => {
    if (!navigator.geolocation) return setGps(t.gpsFailed);
    setGps(t.gpsWorking);
    navigator.geolocation.getCurrentPosition(
      (p) => { setLoc({ lat: p.coords.latitude, lon: p.coords.longitude }); setAcc(Math.round(p.coords.accuracy));
               setFly([p.coords.latitude, p.coords.longitude]); setGps(""); },
      () => setGps(t.gpsFailed), { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
  };

  const submit = async (e) => {
    e.preventDefault();
    setErr("");
    if (f.description.trim().length < 3) return setErr(t.needDescription);
    if (!loc) return setErr(t.needLocation);
    setBusy(true);
    try {
      const r = await api("/reports", { method: "POST", body: { ...f, lat: loc.lat, lon: loc.lon, accuracyM: acc, lang } });
      setDone(r);
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };

  if (done) return (
    <div className="card" style={{ textAlign: "center" }}>
      <h1>{t.thanks}</h1>
      <p>{t.yourCode}</p>
      <div className="code">{done.trackingCode}</div>
      <p className="muted">{t.keepCode}</p>
      {done.linkedToExisting && <p>{t.linked}</p>}
      <p style={{ display: "flex", gap: 10, justifyContent: "center" }}>
        <Link className="btn" to={`/track/${done.trackingCode}`}>{t.checkStatus}</Link>
        <button className="secondary" onClick={() => { setDone(null); setF({ description: "", category: "", siteType: "", area: "" }); setLoc(null); setAcc(null); }}>{t.report}</button>
      </p>
    </div>
  );

  const opts = (o) => Object.entries(o || {}).map(([k, v]) => <option key={k} value={k}>{v[lang] || v.en}</option>);
  return (
    <form className="card" onSubmit={submit}>
      <h1>{t.report}</h1>
      <label>{t.description}</label>
      <textarea value={f.description} onChange={set("description")} placeholder={t.descriptionHint} maxLength={2000} />
      <label>{t.location}</label>
      <div className="toolbar">
        <button type="button" className="secondary" onClick={useGps}>📍 {t.useGps}</button>
        <span className="muted">{gps || t.pinHint}</span>
      </div>
      <MapPicker value={loc} accuracy={acc} fly={fly} onPick={(la, lo) => { setLoc({ lat: la, lon: lo }); setAcc(null); }} />
      {loc && <p className="muted">{loc.lat.toFixed(6)}, {loc.lon.toFixed(6)} · {acc != null ? `${t.accuracy} ±${acc} m` : t.pinManual}</p>}
      <div className="grid3">
        <div><label>{t.category}</label><select value={f.category} onChange={set("category")}><option value="">{t.choose}</option>{opts(vocab?.categories)}</select></div>
        <div><label>{t.siteType}</label><select value={f.siteType} onChange={set("siteType")}><option value="">{t.choose}</option>{opts(vocab?.siteTypes)}</select></div>
        <div><label>{t.area}</label><select value={f.area} onChange={set("area")}><option value="">{t.choose}</option>{opts(vocab?.areas)}</select></div>
      </div>
      {err && <p className="err">{err}</p>}
      <p style={{ marginTop: 16 }}><button disabled={busy}>{busy ? t.sending : t.submit}</button></p>
    </form>
  );
}
