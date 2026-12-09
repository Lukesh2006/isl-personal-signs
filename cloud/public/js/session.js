// Logins with the hosted PocketBase, and calls to this site's API with the login token.
const SESSION_KEY = "ps-session";
let configPromise = null;

export function config() {
  if (!configPromise) {
    configPromise = fetch("/api/config").then(async (response) => {
      if (!response.ok) throw new Error("The server is not reachable right now. Please try again shortly.");
      const data = await response.json();
      if (!data.pocketbase_url) throw new Error("The server is not set up yet (no PocketBase address).");
      return data;
    });
    configPromise.catch(() => { configPromise = null; });
  }
  return configPromise;
}

export function session() {
  try { return JSON.parse(localStorage.getItem(SESSION_KEY) || "null"); } catch (_) { return null; }
}

function remember(data) {
  const value = { token: data.token, record: { id: data.record.id, email: data.record.email, name: data.record.name || "" } };
  try { localStorage.setItem(SESSION_KEY, JSON.stringify(value)); } catch (_) { /* private mode: this tab only */ }
  memorySession = value;
  return value;
}
let memorySession = null;

export function current() { return session() || memorySession; }

export function logout() {
  try { localStorage.removeItem(SESSION_KEY); } catch (_) {}
  memorySession = null;
}

// PocketBase errors carry per-field messages; turn them into one readable sentence.
function readableError(data, fallback) {
  const fields = data && data.data ? Object.entries(data.data) : [];
  if (fields.length) {
    const [field, info] = fields[0];
    const names = { email: "Email", password: "Password", passwordConfirm: "Password", name: "Name" };
    const message = (info && info.message) || "is not valid";
    if (field === "email" && /unique|already/i.test(message + (info.code || ""))) return "An account with this email already exists. Sign in instead.";
    return `${names[field] || field}: ${message}`;
  }
  if (data && /failed to authenticate/i.test(data.message || "")) return "Wrong email or password.";
  return (data && data.message) || fallback;
}

async function pocketbase(path, body) {
  const { pocketbase_url: base } = await config();
  let response;
  try {
    response = await fetch(base + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch (_) {
    throw new Error("Can't reach the account server. Check your internet connection.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(readableError(data, "Something went wrong. Please try again."));
  return data;
}

export async function signIn(email, password) {
  return remember(await pocketbase("/api/collections/users/auth-with-password", { identity: email.trim(), password }));
}

export async function signUp(name, email, password) {
  await pocketbase("/api/collections/users/records", {
    name: name.trim(), email: email.trim(), password, passwordConfirm: password, emailVisibility: false,
  });
  return signIn(email, password);
}

export async function requestPasswordReset(email) {
  await pocketbase("/api/collections/users/request-password-reset", { email: email.trim() });
}

/** Check the saved login is still valid (and get a fresh token). Returns null when it is not. */
export async function refresh() {
  const saved = current();
  if (!saved) return null;
  const { pocketbase_url: base } = await config();
  try {
    const response = await fetch(base + "/api/collections/users/auth-refresh", { method: "POST", headers: { Authorization: saved.token } });
    if (response.status === 401 || response.status === 403 || response.status === 404) { logout(); return null; }
    if (!response.ok) return saved; // server hiccup: keep the login and try again later
    return remember(await response.json());
  } catch (_) {
    return saved; // offline: keep the login
  }
}

/** Call this site's API as the logged-in person. A rejected login goes back to the login page. */
export async function api(path, options = {}) {
  const saved = current();
  const headers = { ...(options.headers || {}) };
  if (saved) headers.Authorization = "Bearer " + saved.token;
  let response;
  try {
    response = await fetch(path, { ...options, headers });
  } catch (_) {
    throw new Error("Can't reach the server. Check your internet connection.");
  }
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) {
    logout();
    location.replace("/login?expired=1");
    throw new Error("Please log in again.");
  }
  if (!response.ok) throw new Error(data.detail || `The server answered ${response.status}.`);
  return data;
}
