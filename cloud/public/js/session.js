// Logins with Supabase Auth, and calls to this site's API with the login token.
const SESSION_KEY = "ps-session";
let configPromise = null;

export function config() {
  if (!configPromise) {
    configPromise = fetch("/api/config").then(async (response) => {
      if (!response.ok) throw new Error("The server is not reachable right now. Please try again shortly.");
      const data = await response.json();
      if (!data.supabase_url || !data.supabase_key) throw new Error("The server is not set up yet (no Supabase address or key).");
      return data;
    });
    configPromise.catch(() => { configPromise = null; });
  }
  return configPromise;
}

let memorySession = null;

export function session() {
  try { return JSON.parse(localStorage.getItem(SESSION_KEY) || "null"); } catch (_) { return null; }
}

export function current() { return session() || memorySession; }

function remember(data) {
  const user = data.user || {};
  const value = {
    token: data.access_token,
    refresh: data.refresh_token,
    expires_at: data.expires_at || Math.floor(Date.now() / 1000) + (data.expires_in || 3600),
    record: { id: user.id, email: user.email, name: (user.user_metadata && user.user_metadata.name) || "" },
  };
  try { localStorage.setItem(SESSION_KEY, JSON.stringify(value)); } catch (_) { /* private mode: this tab only */ }
  memorySession = value;
  return value;
}

export function logout() {
  try { localStorage.removeItem(SESSION_KEY); } catch (_) {}
  memorySession = null;
}

// Supabase answers errors in a few shapes; turn them into one readable sentence.
function readableError(data, fallback) {
  const code = (data && (data.error_code || data.code || data.error)) || "";
  const text = (data && (data.msg || data.message || data.error_description)) || "";
  if (/invalid_credentials|invalid_grant/.test(code) || /invalid login credentials/i.test(text)) return "Wrong email or password.";
  if (/email_not_confirmed/.test(code) || /email not confirmed/i.test(text)) return "Please confirm your email first: open the link we sent you, then sign in.";
  if (/user_already_exists|email_exists/.test(code) || /already registered/i.test(text)) return "An account with this email already exists. Sign in instead.";
  if (/weak_password/.test(code)) return text || "That password is too weak. Try a longer one.";
  if (/rate_limit/.test(code) || /rate limit/i.test(text)) return "Too many tries just now. Please wait a few minutes and try again.";
  return text || fallback;
}

async function auth(path, { method = "POST", body, token } = {}) {
  const { supabase_url: base, supabase_key: key } = await config();
  const headers = { "Content-Type": "application/json", apikey: key };
  if (token) headers.Authorization = "Bearer " + token;
  let response;
  try {
    response = await fetch(base + "/auth/v1" + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch (_) {
    throw new Error("Can't reach the account server. Check your internet connection.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(readableError(data, "Something went wrong. Please try again."));
    error.status = response.status;
    throw error;
  }
  return data;
}

export async function signIn(email, password) {
  return remember(await auth("/token?grant_type=password", { body: { email: email.trim(), password } }));
}

/** Returns the session, or null when Supabase wants the email confirmed first. */
export async function signUp(name, email, password) {
  const data = await auth("/signup", { body: { email: email.trim(), password, data: { name: name.trim() } } });
  if (data.access_token) return remember(data);
  // With "Confirm email" on, Supabase also answers this way for an email that is already
  // registered (so nobody can probe which emails have accounts).
  return null;
}

export async function requestPasswordReset(email) {
  await auth("/recover", { body: { email: email.trim(), redirect_to: location.origin + "/login" } });
}

/** Use the tokens from a password-reset link (#access_token=…&type=recovery). */
export function sessionFromLink() {
  const params = new URLSearchParams(location.hash.slice(1));
  if (!params.get("access_token")) return null;
  history.replaceState(null, "", location.pathname + location.search);
  return {
    type: params.get("type") || "",
    data: { access_token: params.get("access_token"), refresh_token: params.get("refresh_token"),
            expires_in: Number(params.get("expires_in")) || 3600, expires_at: Number(params.get("expires_at")) || 0 },
  };
}

export async function setNewPassword(link, password) {
  const user = await auth("/user", { method: "PUT", token: link.access_token, body: { password } });
  return remember({ ...link, user });
}

let refreshing = null;

/** Check the saved login is still valid (and get a fresh token). Returns null when it is not. */
export function refresh() {
  if (!refreshing) {
    refreshing = (async () => {
      const saved = current();
      if (!saved || !saved.refresh) { logout(); return null; }
      try {
        return remember(await auth("/token?grant_type=refresh_token", { body: { refresh_token: saved.refresh } }));
      } catch (error) {
        if (error.status && error.status < 500) { logout(); return null; }
        return saved; // offline or a server hiccup: keep the login and try again later
      }
    })().finally(() => { refreshing = null; });
  }
  return refreshing;
}

async function freshSession() {
  const saved = current();
  if (saved && saved.expires_at && saved.expires_at - Date.now() / 1000 < 120) return refresh();
  return saved;
}

/** Call this site's API as the logged-in person. A rejected login goes back to the login page. */
export async function api(path, options = {}, retried = false) {
  const saved = await freshSession();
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
    if (!retried && saved && (await refresh())) return api(path, options, true);
    logout();
    location.replace("/login?expired=1");
    throw new Error("Please log in again.");
  }
  if (!response.ok) throw new Error(data.detail || `The server answered ${response.status}.`);
  return data;
}
