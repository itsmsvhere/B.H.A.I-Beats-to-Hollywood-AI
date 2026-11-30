/* B.H.A.I — shared logic: API client, storage, screenplay utilities, pagination. */

const { useState, useEffect, useRef, useCallback, useMemo, useLayoutEffect, useDeferredValue, Fragment } = React;

/* ── Element types (Final Draft shortcut numbers) ───────────────── */
const ELEMENTS = [
  { type: "heading", label: "Scene Heading", short: "Scene", key: "1", icon: "Scene", placeholder: "INT. LOCATION - DAY" },
  { type: "action", label: "Action", short: "Action", key: "2", icon: "Action", placeholder: "What we see and hear…" },
  { type: "character", label: "Character", short: "Character", key: "3", icon: "Character", placeholder: "NAME" },
  { type: "parenthetical", label: "Parenthetical", short: "Paren", key: "4", icon: "Paren", placeholder: "(beat)" },
  { type: "dialogue", label: "Dialogue", short: "Dialogue", key: "5", icon: "Dialogue", placeholder: "What they say…" },
  { type: "transition", label: "Transition", short: "Transition", key: "6", icon: "Transition", placeholder: "CUT TO:" },
  { type: "shot", label: "Shot", short: "Shot", key: "7", icon: "Shot", placeholder: "CLOSE ON" },
];
const ELEMENT_BY_TYPE = Object.fromEntries(ELEMENTS.map((e) => [e.type, e]));

// What Enter creates after each element (Scrite / Final Draft convention).
const NEXT_ON_ENTER = {
  heading: "action", action: "action", character: "dialogue", parenthetical: "dialogue",
  dialogue: "character", transition: "heading", shot: "action",
};

// What Tab turns the current element into (Scrite's rules, plus Scene Heading → Action).
function nextOnTab(type, tabbedHere) {
  switch (type) {
    case "action": return "character";
    case "character": return tabbedHere ? "transition" : "action";
    case "dialogue": return "parenthetical";
    case "parenthetical": return "dialogue";
    case "shot": return "transition";
    case "transition": return "action";
    case "heading": return "action";
    default: return "action";
  }
}
const TYPE_CYCLE = ["heading", "action", "character", "parenthetical", "dialogue", "transition", "shot"];

const FALLBACK_LANGUAGES = [
  ["English", "English", "en", "latin", true], ["Tamil", "தமிழ்", "ta", "tamil", false],
  ["Hindi", "हिन्दी", "hi", "devanagari", false], ["Spanish", "Español", "es", "latin", true],
  ["French", "Français", "fr", "latin", true], ["German", "Deutsch", "de", "latin", true],
  ["Japanese", "日本語", "ja", "japanese", false], ["Korean", "한국어", "ko", "korean", false],
  ["Mandarin", "中文", "zh", "chinese", false], ["Portuguese", "Português", "pt", "latin", true],
  ["Russian", "Русский", "ru", "cyrillic", true],
].map(([code, native, iso, script, cased]) => ({
  code, native, iso, script, cased, wrap: (iso === "ja" || iso === "zh") ? "char" : "word",
  headingDefault: (iso === "ta" || iso === "hi") ? "english" : "native",
  slugs: { int: "INT.", ext: "EXT.", int_ext: "INT./EXT.", times: ["DAY", "NIGHT"], transitions: ["CUT TO:"] },
}));

const EN_WORDS = {
  int: "INT.", ext: "EXT.", int_ext: "INT./EXT.",
  times: ["DAY", "NIGHT", "MORNING", "AFTERNOON", "EVENING", "DAWN", "DUSK", "CONTINUOUS", "LATER", "MOMENTS LATER", "THE NEXT DAY"],
  transitions: ["CUT TO:", "FADE IN:", "FADE OUT.", "FADE TO BLACK.", "DISSOLVE TO:", "MATCH CUT TO:", "SMASH CUT TO:", "JUMP CUT TO:", "TIME CUT:", "WIPE TO:"],
};
const DEFAULT_SHOTS = ["CLOSE ON", "CLOSE-UP", "EXTREME CLOSE-UP", "WIDE", "ESTABLISHING", "INSERT", "POV", "TWO SHOT", "OVER THE SHOULDER", "AERIAL"];
const DEFAULT_EXTENSIONS = ["V.O.", "O.S.", "O.C.", "CONT'D", "PHONE", "INTO PHONE", "FILTERED", "SUBTITLED", "OVER RADIO", "ON TV"];
const TALL_SCRIPTS = new Set(["tamil", "devanagari", "japanese", "korean", "chinese"]);

let APP_CONFIG = null; // filled from /api/config
function languages() { return (APP_CONFIG && APP_CONFIG.languages) || FALLBACK_LANGUAGES; }
function langInfo(code) {
  const list = languages();
  return list.find((l) => l.code === code) || list.find((l) => l.native === code) || list[0];
}
function isTall(lang) { return TALL_SCRIPTS.has(lang.script); }
function resolveHeadingStyle(style, lang) {
  if (lang.code === "English") return "english";
  if (style === "native" || style === "english") return style;
  return lang.headingDefault || "native";
}
function headingWords(lang, style) {
  return resolveHeadingStyle(style, lang) === "english" ? EN_WORDS : { ...EN_WORDS, ...lang.slugs };
}

/* ── Small utilities ─────────────────────────────────────────────── */
function uid() {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
}
function cx(...parts) { return parts.filter(Boolean).join(" "); }
function hasCase(s) { return s.toLowerCase() !== s.toUpperCase(); }
function upperIfCased(s) { return hasCase(s) ? s.toUpperCase() : s; }
function withIds(elements) { return (elements || []).map((e) => ({ id: e.id || uid(), type: e.type, text: e.text || "" })); }
function plainElements(elements) { return (elements || []).filter((e) => (e.text || "").trim()).map((e) => ({ type: e.type, text: e.text })); }
function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
function wordCount(elements) {
  let n = 0;
  for (const e of elements) n += (e.text || "").trim().split(/\s+/).filter(Boolean).length;
  return n;
}
function characterName(cue) {
  return (cue || "").replace(/\s*[(（][^)）]*[)）]\s*/g, " ").replace(/[:：]\s*$/, "").replace(/\s+/g, " ").trim();
}
function normKey(s) { return (s || "").normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, ""); }
function charactersOf(elements) {
  const map = new Map();
  for (const e of elements) {
    if (e.type !== "character") continue;
    const name = upperIfCased(characterName(e.text));
    const key = normKey(name);
    if (!key) continue;
    const cur = map.get(key);
    if (cur) cur.count += 1; else map.set(key, { name, count: 1 });
  }
  return [...map.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
}
function scenesOf(elements) {
  const out = [];
  elements.forEach((e, i) => {
    if (e.type === "heading") out.push({ index: i, number: out.length + 1, heading: e.text.trim(), id: e.id });
  });
  return out;
}
function sceneRange(elements, index) {
  let start = index;
  while (start > 0 && elements[start].type !== "heading") start--;
  if (elements[start] && elements[start].type !== "heading") start = 0;
  let end = index + 1;
  while (end < elements.length && elements[end].type !== "heading") end++;
  return [start, end];
}
function timeAgo(ts) {
  const s = Math.max(1, Math.round((Date.now() - ts) / 1000));
  if (s < 60) return "just now";
  const m = Math.round(s / 60); if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60); if (h < 24) return `${h} h ago`;
  const d = Math.round(h / 24); if (d < 7) return `${d} day${d > 1 ? "s" : ""} ago`;
  return new Date(ts).toLocaleDateString();
}
function runtimeLabel(pages) {
  const sec = Math.round(pages * 60);
  if (sec < 60) return `${sec}s`;
  const m = Math.floor(sec / 60), s = sec % 60;
  if (m < 60) return s ? `${m}m ${String(s).padStart(2, "0")}s` : `${m}m`;
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`;
}

/* ── Storage (this browser only) ─────────────────────────────────── */
const store = {
  get(key, fallback) {
    try { const v = localStorage.getItem("bhai." + key); return v == null ? fallback : JSON.parse(v); }
    catch (e) { return fallback; }
  },
  set(key, value) {
    try { localStorage.setItem("bhai." + key, JSON.stringify(value)); return true; }
    catch (e) { return false; }
  },
  remove(key) { try { localStorage.removeItem("bhai." + key); } catch (e) { /* ignore */ } },
};

const DEFAULT_SETTINGS = {
  version: 1,
  engine: { mode: "auto", models: { ollama: "", gemini: "", groq: "" } },
  keys: { gemini: "", groq: "" },
  language: "English",
  headingStyle: "auto",
  creativity: 0.5,
  export: { title_page: true, scene_numbers: false, bold_headings: true, paper: "letter" },
};
function loadSettings() {
  const s = store.get("settings", {});
  return {
    ...DEFAULT_SETTINGS, ...s,
    engine: { ...DEFAULT_SETTINGS.engine, ...(s.engine || {}), models: { ...DEFAULT_SETTINGS.engine.models, ...((s.engine || {}).models || {}) } },
    keys: { ...DEFAULT_SETTINGS.keys, ...(s.keys || {}) },
    export: { ...DEFAULT_SETTINGS.export, ...(s.export || {}) },
  };
}
function enginePayload(settings) {
  const models = {}, keys = {};
  for (const [k, v] of Object.entries(settings.engine.models || {})) if (v) models[k] = v;
  for (const [k, v] of Object.entries(settings.keys || {})) if (v && v.trim()) keys[k] = v.trim();
  return { provider: settings.engine.mode || "auto", models, keys };
}

const historyStore = {
  list() { return store.get("history", []); },
  add(entry) {
    let list = [entry, ...this.list().filter((h) => h.id !== entry.id)].slice(0, 40);
    while (list.length && !store.set("history", list)) list = list.slice(0, -1); // storage full: drop oldest
    return list;
  },
  merge(entries) {
    const seen = new Set(), all = [];
    for (const h of [...this.list(), ...entries]) if (h && h.id && !seen.has(h.id)) { seen.add(h.id); all.push(h); }
    let list = all.sort((a, b) => (b.createdAt || 0) - (a.createdAt || 0)).slice(0, 40);
    while (list.length && !store.set("history", list)) list = list.slice(0, -1);
    return list;
  },
  remove(id) { const list = this.list().filter((h) => h.id !== id); store.set("history", list); return list; },
  clear() { store.set("history", []); return []; },
  // Frees space for a script: conversions can be run again, a writer's script can't be retyped.
  dropOldest() {
    const list = this.list();
    if (!list.length) return false;
    const rest = list.slice(0, -1);
    if (rest.length) store.set("history", rest); else store.remove("history");
    return true;
  },
};

const scriptsStore = {
  list() { return store.get("scripts", []).sort((a, b) => b.updatedAt - a.updatedAt); },
  load(id) { return id ? store.get("script." + id, null) : null; },
  meta(id) { return store.get("scripts", []).find((m) => m.id === id) || null; },
  // Store a script exactly as given (restores keep their original timestamps). When the browser's
  // storage is full, the oldest conversions in History make room before a script save gives up.
  put(s) {
    const write = (key, value) => {
      let ok = store.set(key, value);
      while (!ok && historyStore.dropOldest()) ok = store.set(key, value);
      return ok;
    };
    if (!write("script." + s.id, s)) return null;
    const meta = { id: s.id, title: (s.titlePage && s.titlePage.title) || "Untitled Screenplay", language: s.language,
                   updatedAt: s.updatedAt, createdAt: s.createdAt || s.updatedAt, scenes: s.elements.filter((e) => e.type === "heading" && (e.text || "").trim()).length };
    if (!write("scripts", [meta, ...store.get("scripts", []).filter((m) => m.id !== s.id)])) return null;
    return s;
  },
  save(script) { return this.put({ ...script, updatedAt: Date.now() }); },
  create({ title = "", elements, language = "English", titlePage } = {}) {
    const now = Date.now();
    const script = {
      id: uid(), createdAt: now, updatedAt: now, language,
      titlePage: { title: "", credit: "Written by", author: "", source: "", draft_date: "", contact: "", ...(titlePage || {}), ...(title ? { title } : {}) },
      elements: withIds(elements && elements.length ? elements : [{ type: "heading", text: "" }]),
    };
    return this.save(script) || script;
  },
  remove(id) {
    store.remove("script." + id);
    store.set("scripts", store.get("scripts", []).filter((m) => m.id !== id));
  },
  clear() { for (const m of store.get("scripts", [])) store.remove("script." + m.id); store.set("scripts", []); store.remove("writer.current"); },
};

/* ── Backup and restore: one JSON file with every script and the conversion history ── */
const BACKUP_KIND = "bhai-backup";
function makeBackup() {
  const scripts = scriptsStore.list().map((m) => scriptsStore.load(m.id)).filter(Boolean);
  return { kind: BACKUP_KIND, version: 1, app: "B.H.A.I", exportedAt: new Date().toISOString(), scripts, history: historyStore.list() };
}
function restoreBackup(data) {
  if (!data || data.kind !== BACKUP_KIND) throw new Error("That file isn't a B.H.A.I backup.");
  const ids = [];
  let skipped = 0, failed = 0;
  for (const s of Array.isArray(data.scripts) ? data.scripts : []) {
    if (!s || typeof s.id !== "string" || !Array.isArray(s.elements)) { failed += 1; continue; }
    const here = scriptsStore.load(s.id);
    if (here && (here.updatedAt || 0) >= (s.updatedAt || 0)) { skipped += 1; continue; } // this browser's copy is as new or newer
    const elements = s.elements.filter((e) => e && typeof e.text === "string" && ELEMENT_BY_TYPE[e.type])
                               .map(({ id, type, text }) => ({ id, type, text }));
    if (scriptsStore.put({ ...s, elements, updatedAt: s.updatedAt || Date.now() })) ids.push(s.id); else failed += 1;
  }
  const before = historyStore.list().length;
  const history = historyStore.merge(Array.isArray(data.history) ? data.history : []);
  window.dispatchEvent(new CustomEvent("bhai:restored", { detail: { ids } }));
  return { scripts: ids.length, skipped, failed, history: Math.max(0, history.length - before) };
}

function downloadFile(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

/* ── API client ──────────────────────────────────────────────────── */
class ApiError extends Error {
  constructor(info, status) {
    super((info && info.message) || "Something went wrong.");
    this.code = (info && info.code) || "error";
    this.hint = (info && info.hint) || "";
    this.status = status || 0;
    this.info = info || {};
  }
}
async function toApiError(res) {
  let info = null;
  try { const body = await res.json(); info = body.error || body; } catch (e) { /* not JSON */ }
  if (!info || !info.message) info = { code: "http_" + res.status, message: `The server answered ${res.status}.` };
  return new ApiError(info, res.status);
}
function networkError(e) {
  if (e && e.name === "AbortError") return e;
  return new ApiError({ code: "offline", message: "Can't reach the B.H.A.I server.",
                        hint: "Is the B.H.A.I window still open? Start it again with start.bat (Windows) or ./start.sh." });
}
const api = {
  async get(path) {
    let res;
    try { res = await fetch(path); } catch (e) { throw networkError(e); }
    if (!res.ok) throw await toApiError(res);
    return res.json();
  },
  async post(path, body, signal) {
    let res;
    try {
      res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
    } catch (e) { throw networkError(e); }
    if (!res.ok) throw await toApiError(res);
    return res.json();
  },
  async stream(path, body, onEvent, signal) {
    let res;
    try {
      res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
    } catch (e) { throw networkError(e); }
    if (!res.ok) throw await toApiError(res);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    const handle = (line) => {
      if (!line.trim()) return;
      let ev;
      try { ev = JSON.parse(line); } catch (e) { return; }
      if (ev.type === "error") throw new ApiError(ev, 200);
      onEvent(ev);
    };
    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let nl;
        while ((nl = buf.indexOf("\n")) >= 0) { const line = buf.slice(0, nl); buf = buf.slice(nl + 1); handle(line); }
      }
      handle(buf);
    } catch (e) {
      if (e instanceof ApiError || (e && e.name === "AbortError")) throw e;
      throw new ApiError({ code: "stream_broken", message: "The connection to B.H.A.I was interrupted.", hint: "Try again." });
    }
  },
  async download(path, body) {
    let res;
    try {
      res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    } catch (e) { throw networkError(e); }
    if (!res.ok) throw await toApiError(res);
    const name = decodeURIComponent(res.headers.get("X-Filename") || "screenplay");
    downloadFile(await res.blob(), name);
    return name;
  },
};

async function exportScreenplay({ elements, titlePage, language }, format, settings) {
  const screenplay = { title_page: titlePage || {}, elements: plainElements(elements), language };
  return api.download("/api/export", { screenplay, format, options: { ...settings.export } });
}

/* ── Text width, wrapping and pagination (mirrors the PDF exporter) ── */
const WIDE_RE = /[ᄀ-ᅟ⺀-〾ぁ-㏿㐀-䶿一-鿿ꥠ-꥿가-힣豈-﫿︰-﹏＀-｠￠-￦]/;
const MARK_RE = /[\p{Mn}\p{Me}\p{Cf}]/u;
function charWidth(ch) { return MARK_RE.test(ch) ? 0 : WIDE_RE.test(ch) ? 2 : 1; }
function textWidth(s) { let w = 0; for (const ch of s) w += charWidth(ch); return w; }

function wrapWords(text, width) {
  const lines = [];
  for (const para of text.split("\n")) {
    const words = para.split(/\s+/).filter(Boolean);
    if (!words.length) { lines.push(""); continue; }
    let cur = "", curW = 0;
    for (const word of words) {
      const ww = textWidth(word);
      if (ww > width) {
        if (cur) lines.push(cur);
        let piece = "", pw = 0;
        for (const ch of word) {
          const w = charWidth(ch);
          if (piece && pw + w > width) { lines.push(piece); piece = ""; pw = 0; }
          piece += ch; pw += w;
        }
        cur = piece; curW = pw; continue;
      }
      if (!cur) { cur = word; curW = ww; }
      else if (curW + 1 + ww <= width) { cur += " " + word; curW += 1 + ww; }
      else { lines.push(cur); cur = word; curW = ww; }
    }
    lines.push(cur);
  }
  return lines.length ? lines : [""];
}
function wrapChars(text, width) {
  const lines = [];
  for (const para of text.split("\n")) {
    let cur = "", curW = 0;
    for (const ch of para) {
      const w = charWidth(ch);
      if (cur && curW + w > width) { lines.push(cur); cur = ""; curW = 0; if (ch === " ") continue; }
      cur += ch; curW += w;
    }
    lines.push(cur);
  }
  return lines.length ? lines : [""];
}

const GEOMETRY = {
  heading: { left: 1.5, right: 7.5, before: 1, upper: true },
  action: { left: 1.5, right: 7.5, before: 1, upper: false },
  character: { left: 3.7, right: 7.5, before: 1, upper: true },
  parenthetical: { left: 3.0, right: 5.5, before: 0, upper: false },
  dialogue: { left: 2.5, right: 6.0, before: 0, upper: false },
  transition: { left: 5.5, right: 7.5, before: 1, upper: true, align: "R" },
  shot: { left: 1.5, right: 7.5, before: 1, upper: true },
  fade_in: { left: 1.5, right: 7.5, before: 1, upper: true },
};
const FADE_IN_KEYS = new Set(["FADE IN:", "FADE IN", "FUNDIDO DE ENTRADA:", "OUVERTURE EN FONDU :", "AUFBLENDE:", "ИЗ ЗАТЕМНЕНИЯ:", "フェードイン:", "페이드 인:", "淡入：", "ஃபேட் இன்:", "फ़ेड इन:"].map(normKey));
function cellsOf(kind) { const g = GEOMETRY[kind] || GEOMETRY.action; return Math.round((g.right - g.left) * 10); }

function buildBlocks(elements, lang, opts = {}) {
  const wrap = lang.wrap === "char" ? wrapChars : wrapWords;
  const blocks = [];
  let scene = 0;
  elements.forEach((el, index) => {
    let text = (el.text || "").trim();
    if (!text) return;
    let kind = el.type in GEOMETRY ? el.type : "action";
    if (kind === "transition" && FADE_IN_KEYS.has(normKey(text))) kind = "fade_in";
    const g = GEOMETRY[kind];
    if (g.upper) text = upperIfCased(text);
    let number = null;
    if (el.type === "heading") { scene += 1; number = opts.sceneNumbers ? String(scene) : null; }
    blocks.push({ kind, lines: wrap(text, cellsOf(kind)), before: g.before, index, scene: number,
                  bold: opts.boldHeadings !== false && el.type === "heading" });
  });
  return blocks;
}

const SENTENCE_END = /[.!?…।。！？]["'”’)」』）]*$/;

function paginate(blocks, lpp) {
  const pages = [];
  let page = { number: 1, rows: [] };
  let used = 0;
  const newPage = () => { pages.push(page); page = { number: pages.length + 1, rows: [] }; used = 0; };
  const space = (before) => (used > 0 ? before : 0);
  const free = (before) => lpp - used - space(before);
  const put = (rows, before) => {
    for (let k = space(before); k > 0; k--) { page.rows.push(null); used++; }
    for (const r of rows) { page.rows.push(r); used++; }
  };
  const rowsOf = (b) => b.lines.map((t, k) => ({ text: t, kind: b.kind, bold: b.bold, scene: k === 0 ? b.scene : null, index: b.index }));

  function flowing(b) {
    let rows = rowsOf(b), before = b.before;
    while (rows.length) {
      const f = free(before);
      if (rows.length <= f) { put(rows, before); return; }
      if (used > 0 && (f < 2 || rows.length - f < 2)) { newPage(); before = 0; continue; }
      let cut = used > 0 ? Math.max(1, Math.min(f, rows.length - 2)) : f;
      for (let k = cut; k > 1; k--) { if (SENTENCE_END.test(rows[k - 1].text)) { cut = k; break; } }
      put(rows.slice(0, cut), before);
      rows = rows.slice(cut); newPage(); before = 0;
    }
  }

  function speech(unit) {
    const cue = unit[0];
    let rows = [], breakable = [];
    for (const blk of unit) { const r = rowsOf(blk); rows = rows.concat(r); breakable = breakable.concat(r.map(() => blk.kind === "dialogue")); }
    const nCue = cue.lines.length;
    const cueText = cue.lines.join(" ").trim();
    const contd = /CONT'D/.test(cueText) ? cueText : `${cueText} (CONT'D)`;
    let before = cue.before, first = true;
    while (rows.length) {
      const f = free(before);
      if (rows.length <= f) { put(rows, before); return; }
      const limit = f - 1;
      const minRows = first ? nCue + 2 : 3;
      let cut = null, fallback = null;
      for (let k = Math.min(limit, rows.length - 2); k >= minRows; k--) {
        if (!breakable[k - 1]) continue;
        if (fallback == null) fallback = k;
        if (SENTENCE_END.test(rows[k - 1].text)) { cut = k; break; }
      }
      cut = cut || fallback;
      if (cut == null) {
        if (used > 0) { newPage(); before = 0; continue; }
        cut = Math.max(1, limit);
      }
      put(rows.slice(0, cut).concat([{ text: "(MORE)", kind: "more", index: -1 }]), before);
      rows = rows.slice(cut); breakable = breakable.slice(cut);
      newPage();
      rows = [{ text: contd, kind: "contd", index: cue.index }].concat(rows);
      breakable = [false].concat(breakable);
      before = 0; first = false;
    }
  }

  let i = 0;
  while (i < blocks.length) {
    const b = blocks[i];
    if (b.kind === "character") {
      let j = i + 1;
      while (j < blocks.length && (blocks[j].kind === "parenthetical" || blocks[j].kind === "dialogue")) j++;
      speech(blocks.slice(i, j)); i = j; continue;
    }
    if (b.kind === "heading" || b.kind === "shot") {
      const nxt = blocks[i + 1];
      const keep = nxt ? nxt.before + Math.min(2, nxt.lines.length) : 0;
      if (used > 0 && free(b.before) < b.lines.length + keep) newPage();
      put(rowsOf(b), b.before); i++; continue;
    }
    flowing(b); i++;
  }
  if (page.rows.length || !pages.length) pages.push(page);
  return pages;
}

// Indic and CJK glyphs are taller than a 12-point line; such scripts get 15-point leading
// (the PDF exporter does the same), even when they only appear inside an English script.
// Same ranges as TALL_CHAR_RE in bhai/exporters/layout.py, so the Writer, the stats line and the PDF agree.
const TALL_CHAR_RE = /[\u0900-\u097F\u0B80-\u0BFF\u1100-\u11FF\u3000-\u30FF\u3130-\u318F\u3400-\u9FFF\uA8E0-\uA8FF\uAC00-\uD7AF\uF900-\uFAFF\uFF00-\uFFEF]/;
function needsTallLines(elements, lang) {
  if (isTall(lang)) return true;
  for (const e of elements) if (TALL_CHAR_RE.test(e.text || "")) return true;
  return false;
}
function linesPerPage(tall, paper) {
  const textHeight = paper === "a4" ? (11.69 - 1 - 0.83) * 72 : (11 - 1 - 0.83) * 72;
  return Math.floor(textHeight / (tall ? 15 : 12) + 1e-6);
}

function layoutScreenplay(elements, lang, opts = {}) {
  const blocks = buildBlocks(elements, lang, opts);
  const tall = needsTallLines(elements, lang);
  const lpp = linesPerPage(tall, opts.paper);
  const pages = blocks.length ? paginate(blocks, lpp) : [];
  const last = pages[pages.length - 1];
  const count = pages.length ? pages.length - 1 + Math.max(0.05, last.rows.length / lpp) : 0;
  // which page each element starts on
  const startPage = new Map();
  for (const p of pages) for (const r of p.rows) if (r && r.index >= 0 && !startPage.has(r.index)) startPage.set(r.index, p.number);
  return { pages, pageCount: count, lpp, startPage, tall };
}

/* Plain-text screenplay, same layout as the server's .txt export (used for Copy). */
function elementsToText(elements, titlePage, lang) {
  const wrap = lang.wrap === "char" ? wrapChars : wrapWords;
  const out = [];
  const center = (s) => " ".repeat(Math.max(0, Math.floor((60 - textWidth(s)) / 2))) + s;
  if (titlePage && (titlePage.title || "").trim()) {
    out.push(center(upperIfCased(titlePage.title.trim())));
    if ((titlePage.author || "").trim()) out.push("", center(titlePage.credit || "Written by"), "", center(titlePage.author.trim()));
    out.push("", "", "");
  }
  let first = true;
  for (const el of elements) {
    let text = (el.text || "").trim();
    if (!text) continue;
    let kind = el.type in GEOMETRY ? el.type : "action";
    if (kind === "transition" && FADE_IN_KEYS.has(normKey(text))) kind = "fade_in";
    const g = GEOMETRY[kind];
    if (g.upper) text = upperIfCased(text);
    if (!first) for (let k = 0; k < g.before; k++) out.push("");
    first = false;
    const lines = wrap(text, cellsOf(kind));
    if (g.align === "R") lines.forEach((ln) => out.push(" ".repeat(Math.max(0, 60 - textWidth(ln))) + ln));
    else { const pad = " ".repeat(Math.round((g.left - 1.5) * 10)); lines.forEach((ln) => out.push(ln ? pad + ln : "")); }
  }
  return out.join("\n").replace(/\s+$/, "") + "\n";
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch (e) {
    const ta = document.createElement("textarea");
    ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
    ta.remove();
    return ok;
  }
}

/* ── SmartType suggestions (character names, locations, times, transitions) ── */
function smartSuggestions(el, ctx) {
  if (!el) return null;
  const text = el.text || "";
  if (!text.trim()) return null; // on an empty line Tab changes the element type instead
  const low = (s) => s.toLocaleLowerCase();
  const filter = (items, prefix) => {
    const p = low(prefix.trim());
    return items.filter((it) => low(it).startsWith(p) && low(it) !== p).slice(0, 7);
  };
  if (el.type === "character") {
    const open = text.lastIndexOf("(");
    if (open >= 0 && text.indexOf(")", open) < 0) {
      const items = filter(DEFAULT_EXTENSIONS, text.slice(open + 1));
      return items.length ? { title: "EXTENSION", items: items.map((x) => ({ label: `(${x})`, value: text.slice(0, open).trimEnd() + ` (${x})` })) } : null;
    }
    const items = filter(ctx.characters.map((c) => c.name), text);
    return items.length ? { title: "CHARACTERS", items: items.map((x) => ({ label: x, value: x })) } : null;
  }
  if (el.type === "transition") {
    const items = filter(ctx.words.transitions, text);
    return items.length ? { title: "TRANSITIONS", items: items.map((x) => ({ label: x, value: x })) } : null;
  }
  if (el.type === "shot") {
    const items = filter(DEFAULT_SHOTS, text);
    return items.length ? { title: "SHOTS", items: items.map((x) => ({ label: x, value: x })) } : null;
  }
  if (el.type === "heading") {
    const w = ctx.words;
    const prefixes = [w.int, w.ext, w.int_ext, ...(w.int !== "INT." ? ["INT.", "EXT."] : [])];
    const prefix = prefixes.slice().sort((a, b) => b.length - a.length).find((p) => low(text).startsWith(low(p)));
    if (!prefix) {
      const items = filter(prefixes, text);
      return items.length ? { title: "SCENE", items: items.map((x) => ({ label: x, value: x + " " })) } : null;
    }
    const rest = text.slice(prefix.length);
    const dash = rest.lastIndexOf(" - ");
    if (dash < 0) {
      const items = filter(ctx.locations, rest.trim());
      return items.length ? { title: "LOCATIONS", items: items.map((x) => ({ label: x, value: `${prefix} ${x} - ` })) } : null;
    }
    const items = filter(w.times, rest.slice(dash + 3));
    return items.length ? { title: "TIME", items: items.map((x) => ({ label: x, value: text.slice(0, prefix.length + dash + 3) + x })) } : null;
  }
  return null;
}

function locationsOf(elements, words) {
  const prefixes = [words.int_ext, words.int, words.ext, "INT./EXT.", "INT.", "EXT.", "I/E."].filter(Boolean).sort((a, b) => b.length - a.length);
  const set = new Map();
  for (const e of elements) {
    if (e.type !== "heading") continue;
    let t = upperIfCased(e.text.trim());
    const p = prefixes.find((x) => t.toLocaleLowerCase().startsWith(x.toLocaleLowerCase()));
    if (p) t = t.slice(p.length);
    const loc = t.split(" - ")[0].trim();
    if (loc) set.set(normKey(loc), loc);
  }
  return [...set.values()];
}

/* ── Hooks ───────────────────────────────────────────────────────── */
function useLatest(value) {
  const ref = useRef(value);
  ref.current = value;
  return ref;
}
function useElementWidth(ref) {
  const [w, setW] = useState(0);
  useLayoutEffect(() => {
    if (!ref.current) return undefined;
    const el = ref.current;
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el);
    setW(el.clientWidth);
    return () => ro.disconnect();
  }, [ref]);
  return w;
}
// Paper is 85 characters wide; 1ch = 0.6em in Courier, so the page is 51em.
function paperFont(width, zoom = 1, max = 16, min = 9) {
  if (!width) return 14;
  return clamp(((width - 52) / 51) * zoom, min, max * zoom);
}
