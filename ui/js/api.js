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

// For the fixed drawings below only, never for text from a user or the server
function svg(html) {
  const box = document.createElement("template");
  box.innerHTML = html;
  return box.content.firstElementChild;
}
const LINE = 'viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"';
export const icon = {
  logo: () => svg('<svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true"><circle cx="14" cy="14" r="11.5" fill="none" stroke="#c81458" stroke-width="4" stroke-dasharray="58 14"/><circle cx="14" cy="14" r="4.5" fill="currentColor"/></svg>'),
  download: () => svg(`<svg ${LINE}><path d="M10 3v10M5.500 9l4.500 4.500L14.500 9M4 17h12"/></svg>`),
  back: () => svg(`<svg ${LINE}><path d="M12.500 4l-6 6 6 6"/></svg>`),
  next: () => svg(`<svg ${LINE}><path d="M7.500 4l6 6-6 6"/></svg>`),
  more: () => svg('<svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><circle cx="4" cy="10" r="2"/><circle cx="10" cy="10" r="2"/><circle cx="16" cy="10" r="2"/></svg>'),
};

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

// Like api() with a form, but reports how much was sent (0 to 1); fetch can't do that
export async function upload(path, form, onProgress) {
  const post = () => new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", API + path);
    x.setRequestHeader("Authorization", `Bearer ${me.access_token}`);
    x.upload.onprogress = e => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
    x.onload = () => {
      let body = null;
      try { body = JSON.parse(x.responseText); } catch { /* not JSON */ }
      resolve({ status: x.status, body });
    };
    x.onerror = () => reject(new ApiError(0, "The upload stopped. Check your connection and try again."));
    x.send(form);
  });
  let res = await post();
  if (res.status === 401) {
    if (!await refresh()) return toLogin();
    res = await post();
    if (res.status === 401) return toLogin();
  }
  if (res.status >= 400) throw new ApiError(res.status, errorText(res.status, res.body));
  return res.body;
}

/* ---------- messages and buttons ---------- */

export function toast(text, bad = false) {
  const box = $("toasts") || document.body.appendChild(el("div", { id: "toasts", ariaLive: "polite", popover: "manual" }));
  const note = el("p", { className: bad ? "err" : "" }, !bad && el("span", { className: "tick" }), text);
  box.append(note);
  if (box.matches(":popover-open")) box.hidePopover();
  box.showPopover();   // opened last, so it lies above an open dialog too
  setTimeout(() => note.remove(), bad ? 7000 : 4000);
}

// Runs fn with the button disabled and a spinner on it; shows any error. Returns true when it worked.
export async function busy(button, fn) {
  const content = [...button.childNodes];
  button.disabled = true;
  button.classList.add("working");
  button.replaceChildren(el("span", { className: "spin" }), button.classList.contains("icon") ? "" : "Please wait");
  try {
    await fn();
    return true;
  } catch (e) {
    toast(e.message, true);
    return false;
  } finally {
    button.disabled = false;
    button.classList.remove("working");
    button.replaceChildren(...content);
  }
}

// Asks before something that can't be undone. Resolves to true or false.
export function ask(title, text, yes) {
  return new Promise(resolve => {
    const box = el("dialog", { ariaLabel: title },
      el("h2", { textContent: title }), el("p", { className: "mute", textContent: text }),
      el("div", { className: "row" },
        el("button", { className: "danger", textContent: yes, onclick: () => finish(true) }),
        el("button", { className: "plain", textContent: "Keep", autofocus: true, onclick: () => finish(false) })));
    const finish = answer => { box.close(); box.remove(); resolve(answer); };
    box.addEventListener("cancel", e => { e.preventDefault(); finish(false); });   // the Escape key
    document.body.append(box);
    box.showModal();
  });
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

/* ---------- people and dates ---------- */

const COLOURS = ["#f2a71b", "#bfe3ee", "#f6c9d8", "#cfe5d3", "#e3d3f0", "#f3dcc0"];

// A round picture with the first letters of a username
export function avatar(name, tag = "span", props = {}) {
  const parts = name.split(/[_\d]+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts[1][0] : (parts[0] || name).slice(0, 2);
  const node = el(tag, { className: "face", textContent: letters.toUpperCase(), ...props });
  node.style.background = COLOURS[[...name].reduce((sum, c) => sum + c.charCodeAt(0), 0) % COLOURS.length];
  return node;
}

export const day = date => new Date(date).toLocaleDateString([], { day: "numeric", month: "long", year: "numeric" });

/* ---------- page start ---------- */

// Every tab keeps its own access token, so the other open tabs must be told about a logout
const tabs = new BroadcastChannel("snap-logout");

function leave() {
  session.clear();
  location.replace("/users/login");
}

tabs.onmessage = () => { if (me) leave(); };   // tabs without a login, such as Register, stay where they are

export async function logout() {
  await api("/users/logout", { method: "POST" });
  tabs.postMessage("logout");
  leave();
}

// For pages that need a login: restores the session from the cookie if needed and draws the header
export async function start({ role } = {}) {
  if (!me && !await refresh().catch(() => false)) return toLogin();
  if (role && me.role_name !== role) { location.replace(home()); return new Promise(() => {}); }
  const admin = me.role_name === "Admin";   // the backend gives admins only the two lists
  const links = admin ? [["/admin", "Admin"]] : [["/events/joined", "Events"], ["/users/matched-photos", "My photos"]];
  document.body.prepend(el("header", { className: "top" }, el("div", {},
    el("a", { className: "brand", href: home() }, icon.logo(), "SnapCircle"),
    el("nav", {}, ...links.map(([href, name]) => {
      const a = el("a", { href, textContent: name });
      if (href === location.pathname) a.setAttribute("aria-current", "page");
      return a;
    })),
    avatar(me.username, "a", { href: "/users/profile", id: "whoami", ariaLabel: "Your profile" }))));
  return me;
}

/* ---------- photos chosen for upload, checked like the backend does ---------- */

// Says what is wrong with a file, or "" when it can be uploaded
export function photoProblem(file) {
  if (!["image/jpeg", "image/png"].includes(file.type)) return `${file.name} is not a JPEG or PNG photo.`;
  if (file.size > 5 * 1024 * 1024) return `${file.name} is ${(file.size / 1048576).toFixed(1)} MB. The limit is 5 MB.`;
  return "";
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

// Draws a code input as six boxes; the real input lies over them, so typing, pasting and autofill work as usual
export function codeBoxes(input, boxes) {
  const draw = () => {
    input.value = input.value.replace(/\D/g, "");
    [...boxes.children].forEach((box, i) => {
      box.textContent = input.value[i] || "";
      box.classList.toggle("here", i === Math.min(input.value.length, 5));
    });
  };
  input.addEventListener("input", draw);
  draw();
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

// Puts an event's group photo into its box; the box keeps its plain colour when there is none
export async function cover(box, eventId, size = "thumb") {
  try {
    const blob = await api(`/events/${eventId}/group-photo?size=${size}`, { blob: true });
    box.prepend(el("img", { src: URL.createObjectURL(blob), alt: "" }));
  } catch { /* the plain colour stays */ }
}

const pathOf = photo => photo.download_url.replace(API, "");
const download = (button, photo) => busy(button, async () => saveFile(await api(pathOf(photo), { blob: true }), photo.event_photo_id));

// Opens one photo in full size, with the others behind Previous and Next
function openViewer(photos, start) {
  let at = start, url;
  const title = el("strong", { className: "big" }), place = el("p", { role: "status" }), shot = el("div", { className: "shot" });
  const button = (className, label, ...inside) => el("button", { type: "button", className, ariaLabel: label }, ...inside);
  const save = button("plain low", "Download this photo", icon.download(), "Download");
  const close = button("close low", "Close", "Close");
  const back = button("icon", "Previous photo", icon.back()), next = button("icon", "Next photo", icon.next());
  const box = el("dialog", { className: "viewer", ariaLabel: "Photo" },
    el("header", {}, el("div", {}, title, place), el("div", { className: "row" }, save, close)),
    el("div", { className: "stage" }, back, shot, next));

  async function show(i) {
    at = (i + photos.length) % photos.length;
    const photo = photos[at];
    title.textContent = photo.event_name || "Photo";
    place.textContent = `${at + 1} of ${photos.length}`;
    shot.replaceChildren(el("span", { className: "spin" }));
    try {
      const blob = await api(pathOf(photo), { blob: true });
      if (photos[at] !== photo || !box.open) return;   // another photo was chosen meanwhile
      URL.revokeObjectURL(url);
      url = URL.createObjectURL(blob);
      shot.replaceChildren(el("img", { src: url, alt: "Event photo you are in" }));
    } catch (e) {
      if (photos[at] === photo) shot.replaceChildren(el("p", { textContent: e.message }));
    }
  }
  back.hidden = next.hidden = photos.length < 2;
  back.addEventListener("click", () => show(at - 1));
  next.addEventListener("click", () => show(at + 1));
  save.addEventListener("click", () => download(save, photos[at]));
  const shut = () => { box.close(); box.remove(); URL.revokeObjectURL(url); };
  close.addEventListener("click", shut);
  box.addEventListener("cancel", e => { e.preventDefault(); shut(); });   // the Escape key
  box.addEventListener("keydown", e => {
    if (photos.length > 1 && e.key === "ArrowLeft") show(at - 1);
    if (photos.length > 1 && e.key === "ArrowRight") show(at + 1);
  });
  document.body.append(box);
  box.showModal();
  show(at);
}

// Shows small copies of the photos; Download and the viewer get the original.
// add() puts in only photos that are not there yet. A photo whose file is gone is left out and counted in `missing`.
export function photoGrid(box, onChange = () => {}) {
  const tiles = new Map();   // photo id -> {photo, figure}
  const waiting = [];
  let running = 0, missing = 0;
  const visible = () => [...box.children].map(f => tiles.get(f.dataset.id)).filter(t => t && !t.figure.hidden);

  async function load(tile) {
    const { photo, figure } = tile;
    figure.classList.add("sk");
    try {
      const small = await api(pathOf(photo) + "?size=thumb", { blob: true });
      const open = el("button", { type: "button", className: "open", ariaLabel: "Open this photo" },
        el("img", { src: URL.createObjectURL(small), alt: "Event photo you are in" }));
      const save = el("button", { type: "button", className: "icon", ariaLabel: "Download this photo" }, icon.download());
      open.addEventListener("click", () => { const list = visible().map(t => t.photo); openViewer(list, list.indexOf(photo)); });
      save.addEventListener("click", () => download(save, photo));
      figure.prepend(open);
      figure.append(save);
    } catch (e) {
      if (e.status === 404 || e.status === 403) {
        tile.gone = true;
        figure.remove();
        missing++;
        onChange();
      } else {
        const retry = el("button", { type: "button", className: "retry" }, "Could not load", el("u", { textContent: "Try again" }));
        retry.addEventListener("click", () => { retry.remove(); waiting.push(tile); next(); });
        figure.append(retry);
      }
    } finally {
      figure.classList.remove("sk");
    }
  }
  function next() {
    while (running < 4 && waiting.length) {
      running++;
      load(waiting.shift()).finally(() => { running--; next(); });
    }
  }
  return {
    get missing() { return missing; },
    count: (test = () => true) => [...tiles.values()].filter(t => !t.gone && test(t.photo)).length,
    // Returns how many photos were new to the grid; `fresh` puts them first with a "New" mark
    add(photos, fresh = false) {
      const added = photos.filter(p => !tiles.has(p.event_photo_id));
      for (const photo of added) {
        const figure = el("figure", { className: "tile sk" }, fresh && el("span", { className: "new", textContent: "New" }));
        figure.dataset.id = photo.event_photo_id;
        tiles.set(photo.event_photo_id, { photo, figure });
        if (fresh) box.prepend(figure); else box.append(figure);
        waiting.push(tiles.get(photo.event_photo_id));
      }
      next();
      onChange();
      return added.length;
    },
    filter(test) { for (const { photo, figure } of tiles.values()) figure.hidden = !test(photo); },
  };
}

export const missingText = n => n === 1 ? "1 older photo is no longer available, so it is not shown."
  : `${n} older photos are no longer available, so they are not shown.`;

export const skeletons = n => Array.from({ length: n }, () => el("div", { className: "tile sk" }));

/* ---------- a message left/* ---------- a message left by the previous page ---------- */

export function goWith(message, page) { store.set("flash", message); location.href = page; }

const flash = store.get("flash");
if (flash) { store.drop("flash"); toast(flash); }
