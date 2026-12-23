// Shared by every page: session, API calls with automatic refresh, header, messages and the photo grid.

const API = "/api/v1";
const HOME = { Admin: "/admin", User: "/events/joined" };

export const $ = id => document.getElementById(id);

// Builds an element. Text always goes in as text, never as HTML.
export function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c !== null && c !== undefined && c !== false));
  return node;
}

/* ---------- small values kept for this tab only ---------- */

export const store = {
  get(key) { try { return JSON.parse(sessionStorage.getItem("snap." + key)); } catch { return null; } },
  set(key, value) { try { sessionStorage.setItem("snap." + key, JSON.stringify(value)); } catch { /* memory only */ } },
  drop(key) { try { sessionStorage.removeItem("snap." + key); } catch { /* nothing saved */ } },
};

let me = store.get("session");   // {user_id, username, role_name, access_token}

export const session = {
  get user() { return me; },
  save(data) {
    me = { user_id: data.user_id, username: data.username, role_name: data.role_name, access_token: data.access_token };
    store.set("session", me);
  },
  rename(username) { me = { ...me, username }; store.set("session", me); },
  clear() { me = null; store.drop("session"); },
};

export const home = () => HOME[me?.role_name] || "/events/joined";

/* ---------- API calls ---------- */

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

// The backend has four error shapes: {error}, {detail: text}, {detail: [validation errors]}, and the rate limiter's {error}
function errorText(status, body) {
  if (status === 429 && /^Rate limit exceeded/i.test(body?.error || "")) return "Too many tries. Please wait a minute and try again.";
  if (Array.isArray(body?.detail)) {
    return body.detail.map(d => {
      const field = String(d.loc?.at(-1) ?? "").replaceAll("_", " ");
      return `${field}: ${String(d.msg).replace(/^Value error, /, "")}`;
    }).join(" ");
  }
  return body?.error || body?.detail || `Something went wrong (${status}).`;
}

async function send(path, { method = "GET", json, form, auth = true } = {}) {
  const headers = {};
  if (auth && me) headers.Authorization = `Bearer ${me.access_token}`;
  if (json) headers["Content-Type"] = "application/json";
  try {
    return await fetch(API + path, { method, headers, credentials: "include", body: json ? JSON.stringify(json) : form });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
}

// Only one refresh at a time, in this tab and in others: sending the same refresh token twice
// looks like theft to the backend, and it then closes the whole login.
let refreshing = null;
function refresh() {
  refreshing ??= (async () => {
    const run = async () => {
      const res = await send("/users/auth/refresh", { method: "POST" });
      if (res.ok) session.save(await res.json());
      else if (res.status !== 401) throw new ApiError(res.status, errorText(res.status, await res.json().catch(() => null)));
      return res.ok;
    };
    return navigator.locks ? navigator.locks.request("snap-refresh", run) : run();
  })().finally(() => { refreshing = null; });
  return refreshing;
}

function toLogin() {
  session.clear();
  const page = location.pathname + location.search;
  location.replace("/users/login?next=" + encodeURIComponent(page));
  return new Promise(() => {});   // the page is leaving; nothing after this should run
}

// options: method, json, form, auth (false for pages used before login), blob (true to get a file)
export async function api(path, options = {}) {
  const { auth = true, blob = false } = options;
  const used = me?.access_token;
  let res = await send(path, options);
  if (res.status === 401 && auth) {
    // Another call may have refreshed already; then the new token only needs a retry
    const ready = (me && me.access_token !== used) || await refresh();
    if (!ready) return toLogin();
    res = await send(path, options);
    if (res.status === 401) return toLogin();
  }
  if (!res.ok) throw new ApiError(res.status, errorText(res.status, await res.json().catch(() => null)));
  return blob ? res.blob() : res.json();
}

/* ---------- messages and buttons ---------- */

export function toast(text, bad = false) {
  const box = $("toasts") || document.body.appendChild(el("div", { id: "toasts", ariaLive: "polite" }));
  const note = el("p", { className: bad ? "err" : "", textContent: text });
  box.append(note);
  setTimeout(() => note.remove(), bad ? 7000 : 4000);
}

// Runs fn with the button disabled and "Please wait…" on it; shows any error. Returns true when it worked.
export async function busy(button, fn) {
  const text = button.textContent;
  button.disabled = true;
  button.textContent = "Please wait…";
  try {
    await fn();
    return true;
  } catch (e) {
    toast(e.message, true);
    return false;
  } finally {
    button.disabled = false;
    button.textContent = text;
  }
}

export function onSubmit(form, fn) {
  form.addEventListener("submit", e => {
    e.preventDefault();
    busy(form.querySelector("button[type=submit], button:not([type])"), () => fn(e));
  });
}

// Calls tick(secondsLeft) every second until the time is over
export function countdown(until, tick) {
  const step = () => {
    const left = Math.max(0, Math.ceil((until - Date.now()) / 1000));
    tick(left);
    if (left === 0) clearInterval(timer);
  };
  const timer = setInterval(step, 1000);
  step();
  return () => clearInterval(timer);
}

export const clock = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/* ---------- page start ---------- */

export async function logout() {
  await api("/users/logout", { method: "POST" });
  session.clear();
  location.replace("/users/login");
}

// For pages that need a login: restores the session from the cookie if needed and draws the header
export async function start({ role } = {}) {
  if (!me && !await refresh().catch(() => false)) return toLogin();
  if (role && me.role_name !== role) { location.replace(home()); return new Promise(() => {}); }
  const links = me.role_name === "Admin"
    ? [["/admin", "Admin"]]   // the backend gives admins only the two lists
    : [["/events/joined", "Dashboard"], ["/users/matched-photos", "My photos"]];
  links.push(["/users/profile", "Profile"]);
  const out = el("button", { className: "plain", textContent: "Log out" });
  out.addEventListener("click", () => busy(out, logout));
  document.body.prepend(el("header", { className: "top" }, el("div", {},
    el("a", { className: "brand", href: home(), textContent: "SnapCircle" }),
    el("nav", {}, ...links.map(([href, name]) => {
      const a = el("a", { href, textContent: name });
      if (href === location.pathname) a.setAttribute("aria-current", "page");
      return a;
    })),
    el("span", { className: "mute small", id: "whoami", textContent: me.username }), out)));
  return me;
}

/* ---------- photos chosen for upload, checked like the backend does ---------- */

export function checkPhotos(files) {
  for (const f of files) {
    if (!["image/jpeg", "image/png"].includes(f.type)) throw new Error(`${f.name}: only JPEG and PNG photos are allowed.`);
    if (f.size > 5 * 1024 * 1024) throw new Error(`${f.name} is larger than 5 MB.`);
  }
}

// Shows small previews of the files chosen in an input; clears the choice when one is not allowed
export function previews(input, box, className = "") {
  input.addEventListener("change", () => {
    box.querySelectorAll("img").forEach(img => URL.revokeObjectURL(img.src));
    box.replaceChildren();
    try {
      checkPhotos(input.files);
      box.append(...[...input.files].map(f => el("img", { className, src: URL.createObjectURL(f), alt: f.name })));
    } catch (e) {
      input.value = "";
      toast(e.message, true);
    }
  });
}

/* ---------- password rules, the same as the backend's ---------- */

const RULES = [
  ["8 to 50 characters", v => v.length >= 8 && v.length <= 50],
  ["a small letter", v => /[a-z]/.test(v)],
  ["a capital letter", v => /[A-Z]/.test(v)],
  ["a number", v => /\d/.test(v)],
  ["one of @ $ ! % * ? &", v => /[@$!%*?&]/.test(v)],
];

export function passwordRules(input, list) {
  const items = RULES.map(([text]) => el("li", { textContent: text }));
  list.append(...items);
  const check = () => {
    const ok = RULES.map(([, test]) => test(input.value));
    items.forEach((li, i) => li.classList.toggle("ok", ok[i]));
    input.setCustomValidity(ok.every(Boolean) ? "" : "Please follow all the password rules.");
  };
  input.addEventListener("input", check);
  check();
}

/* ---------- photos the logged-in user appears in ---------- */

// One entry per photo, even when a face was matched twice in it. Each has event_id taken from its download_url.
export async function myPhotos() {
  const rows = await api(`/users/matched-photos/${me.user_id}`);
  const byId = new Map(rows.map(r => [r.event_photo_id, { ...r, event_id: r.download_url.split("/")[4] }]));
  return [...byId.values()];
}

function saveFile(blob, id) {
  const url = URL.createObjectURL(blob);
  el("a", { href: url, download: `snapcircle-${id}.${blob.type === "image/png" ? "png" : "jpg"}` }).click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

// Shows small copies of the photos and adds only the new ones when called again. Download gets the original.
export function photoGrid(box) {
  const shown = new Set();
  const waiting = [];
  let running = 0;

  async function load({ photo, wait, figure }) {
    try {
      const path = photo.download_url.replace(API, "");
      const small = await api(path + "?size=thumb", { blob: true });
      wait.replaceWith(el("img", { src: URL.createObjectURL(small), alt: "Event photo you are in" }));
      const button = el("button", { className: "btn", textContent: "Download" });
      button.addEventListener("click", () => busy(button, async () => saveFile(await api(path, { blob: true }), photo.event_photo_id)));
      figure.append(button);
    } catch (e) {
      wait.textContent = e.message;
    }
  }
  function next() {
    while (running < 4 && waiting.length) {
      running++;
      load(waiting.shift()).finally(() => { running--; next(); });
    }
  }
  return photos => {
    for (const photo of photos) {
      if (shown.has(photo.event_photo_id)) continue;
      shown.add(photo.event_photo_id);
      const wait = el("div", { className: "wait", textContent: "Loading…" });
      const figure = el("figure", {}, wait);
      box.append(figure);
      waiting.push({ photo, wait, figure });
    }
    next();
    return shown.size;
  };
}

/* ---------- a message left by the previous page ---------- */

export function goWith(message, page) { store.set("flash", message); location.href = page; }

const flash = store.get("flash");
if (flash) { store.drop("flash"); toast(flash); }
