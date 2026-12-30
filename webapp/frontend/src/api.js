// Small fetch wrapper. The login token is kept in localStorage.
const KEY = "df_auth";

export function getAuth() {
  try { return JSON.parse(localStorage.getItem(KEY)) || null; } catch { return null; }
}
export function setAuth(a) {
  if (a) localStorage.setItem(KEY, JSON.stringify(a)); else localStorage.removeItem(KEY);
  window.dispatchEvent(new Event("df-auth"));
}

export async function api(path, { method = "GET", body, params } = {}) {
  const url = new URL("/api" + path, window.location.origin);
  if (params) Object.entries(params).forEach(([k, v]) => v != null && v !== "" && url.searchParams.set(k, v));
  const headers = { "Content-Type": "application/json" };
  const auth = getAuth();
  if (auth?.token) headers.Authorization = `Bearer ${auth.token}`;
  const res = await fetch(url, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && auth) setAuth(null);
  if (!res.ok) {
    const d = data.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join("; ") : `HTTP ${res.status}`);
  }
  return data;
}

export const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString("en-GB", { timeZone: "Asia/Colombo" }) : "");
export const num = (x, d = 2) => (x == null ? "–" : Number(x).toFixed(d));
