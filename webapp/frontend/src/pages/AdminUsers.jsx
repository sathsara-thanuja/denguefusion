import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function AdminUsers() {
  const [rows, setRows] = useState([]);
  const [f, setF] = useState({ username: "", password: "", fullName: "", role: "phi" });
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const load = () => api("/admin/users").then(setRows).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const add = async (e) => {
    e.preventDefault(); setErr(""); setMsg("");
    try { const u = await api("/admin/users", { method: "POST", body: f }); setMsg(`Created ${u.username} (${u.role})`); setF({ ...f, username: "", password: "", fullName: "" }); load(); }
    catch (e2) { setErr(e2.message); }
  };
  return (
    <div className="row">
      <div className="card">
        <h1>Users</h1>
        <table><thead><tr><th>#</th><th>Username</th><th>Name</th><th>Role</th></tr></thead>
          <tbody>{rows.map((u) => <tr key={u.id}><td>{u.id}</td><td>{u.username}</td><td>{u.fullName}</td><td>{u.role}</td></tr>)}</tbody></table>
      </div>
      <form className="card" onSubmit={add}>
        <h2>Add user</h2>
        <label>Username</label><input value={f.username} onChange={set("username")} />
        <label>Password (min 6)</label><input type="password" value={f.password} onChange={set("password")} />
        <label>Full name</label><input value={f.fullName} onChange={set("fullName")} />
        <label>Role</label><select value={f.role} onChange={set("role")}><option value="phi">PHI</option><option value="admin">Admin</option><option value="citizen">Citizen</option></select>
        {err && <p className="err">{err}</p>}{msg && <p className="okmsg">{msg}</p>}
        <p style={{ marginTop: 12 }}><button>Create</button></p>
      </form>
    </div>
  );
}
