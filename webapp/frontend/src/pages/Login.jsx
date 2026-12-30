import React, { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, setAuth } from "../api.js";
import { useT } from "../i18n.js";

export default function Login() {
  const { t } = useT();
  const nav = useNavigate();
  const [sp] = useSearchParams();
  const [mode, setMode] = useState("login");
  const [f, setF] = useState({ username: "", password: "", fullName: "" });
  const [err, setErr] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const go = async (e) => {
    e.preventDefault(); setErr("");
    try {
      const r = await api(mode === "login" ? "/auth/login" : "/auth/register", { method: "POST", body: f });
      setAuth(r);
      nav(["phi", "admin"].includes(r.user.role) ? "/phi/queue" : "/report");
    } catch (e2) { setErr(e2.message); }
  };
  return (
    <form className="card" style={{ maxWidth: 420, margin: "0 auto" }} onSubmit={go}>
      <h1>{mode === "login" ? t.login : t.register}</h1>
      <label>{t.username}</label><input value={f.username} onChange={set("username")} autoComplete="username" />
      <label>{t.password}</label><input type="password" value={f.password} onChange={set("password")} autoComplete={mode === "login" ? "current-password" : "new-password"} />
      {mode === "register" && <><label>{t.fullName}</label><input value={f.fullName} onChange={set("fullName")} /></>}
      {err && <p className="err">{err}</p>}
      <p style={{ marginTop: 16 }}><button>{mode === "login" ? t.login : t.register}</button></p>
      {sp.get("next") !== "phi" && (
        <p className="muted">
          <button type="button" className="link" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? t.register : t.login}</button> · {t.noAccount} <Link to="/report">{t.report}</Link>
        </p>
      )}
    </form>
  );
}
