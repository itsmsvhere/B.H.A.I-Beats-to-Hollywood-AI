/* B.H.A.I — Writer: a Scrite/Celtx-style screenplay editor with an AI partner. */

const HEADING_START_RE = /^(INT|EXT|EST|INT\.?\/EXT|I\/E)[.\s]/i;

function looksLikeHeading(text, words) {
  const t = text.trim();
  if (HEADING_START_RE.test(t)) return true;
  const low = t.toLocaleLowerCase();
  return [words.int, words.ext, words.int_ext].some((p) => p && p !== "INT." && p !== "EXT." && low.startsWith(p.toLocaleLowerCase()));
}
function looksLikeTransition(text, words) {
  const t = text.trim();
  if (!t || t.length > 30) return false;
  if (words.transitions.some((w) => normKey(w) === normKey(t))) return true;
  return hasCase(t) && t === t.toUpperCase() && /\bTO:$/.test(t);
}
function retype(el, type) {
  let text = el.text;
  if (type === "parenthetical" && !/^[(（]/.test(text.trim())) text = `(${text.trim()})`;
  if (el.type === "parenthetical" && type !== "parenthetical") text = text.replace(/^\s*[(（]\s*/, "").replace(/\s*[)）]\s*$/, "");
  return { ...el, type, text };
}

/* Caret position helpers for multi-line elements (a mirror div measures wrapping). */
function caretLines(ta) {
  const cs = getComputedStyle(ta);
  const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2;
  const textHeight = ta.scrollHeight - (parseFloat(cs.paddingTop) || 0) - (parseFloat(cs.paddingBottom) || 0);
  if (textHeight <= lh * 1.5) return { first: true, last: true };
  const m = document.createElement("div");
  for (const p of ["fontFamily", "fontSize", "fontWeight", "letterSpacing", "lineHeight", "textTransform", "wordSpacing", "textAlign"]) m.style[p] = cs[p];
  m.style.position = "absolute"; m.style.visibility = "hidden"; m.style.whiteSpace = "pre-wrap"; m.style.overflowWrap = "break-word";
  m.style.width = ta.clientWidth + "px"; m.style.top = "-9999px"; m.style.left = "0";
  m.textContent = ta.value.slice(0, ta.selectionStart);
  const mark = document.createElement("span"); mark.textContent = "​"; m.appendChild(mark);
  document.body.appendChild(m);
  const top = mark.offsetTop;
  m.remove();
  return { first: top < lh * 0.5, last: top + lh * 1.5 >= textHeight };
}

/* ── One element of the script ────────────────────────────────────── */
const ElementRow = React.memo(function ElementRow({ el, active, sceneNo, pageBreak, smart, handlers, registerRef }) {
  const rowRef = useRef(null);
  const [smartUp, setSmartUp] = useState(false);
  useLayoutEffect(() => {
    if (!smart || !rowRef.current) return;
    const scroller = rowRef.current.closest(".w-scroll");
    if (!scroller) return;
    const r = rowRef.current.getBoundingClientRect(), b = scroller.getBoundingClientRect();
    setSmartUp(b.bottom - r.bottom < 230 && r.top - b.top > 230);
  }, [smart && smart.items.length, el.text]);
  const meta = ELEMENT_BY_TYPE[el.type] || ELEMENT_BY_TYPE.action;
  const taRef = useRef(null);
  useLayoutEffect(() => {
    registerRef(el.id, taRef.current);
    return () => registerRef(el.id, null);
  }, [el.id, registerRef]);
  useLayoutEffect(() => {
    const ta = taRef.current;
    if (!ta || CSS.supports("field-sizing", "content")) return;
    ta.style.height = "auto";
    ta.style.height = ta.scrollHeight + "px";
  }, [el.text, el.type]);
  return (
    <>
      {pageBreak ? <div className="ed-break" aria-hidden="true"><span>PAGE {pageBreak}</span></div> : null}
      <div ref={rowRef} className={cx("ed-row", "t-" + el.type, active && "active")} data-id={el.id}>
        {sceneNo ? <span className="ed-scene-no">{sceneNo}</span> : null}
        <textarea ref={taRef} className="ed-ta" rows={1} value={el.text} spellCheck={el.type === "action" || el.type === "dialogue"}
                  placeholder={active ? meta.placeholder : ""} aria-label={meta.label}
                  onChange={(e) => handlers.change(el.id, e.target.value, e.target.selectionStart)}
                  onKeyDown={(e) => handlers.key(e, el.id)}
                  onFocus={() => handlers.focus(el.id)}
                  onSelect={(e) => handlers.select(el.id, e.target)}
                  onPaste={(e) => handlers.paste(e, el.id)} />
        <span className="ed-type-tag">{meta.short}</span>
        {active && smart && smart.items.length > 0 && (
          <div className={cx("smart", smartUp && "up")} role="listbox" onMouseDown={(e) => e.preventDefault()}>
            <div className="smart-head">{smart.title} · TAB TO ACCEPT</div>
            {smart.items.map((it, k) => (
              <div key={it.label} className={cx("smart-item", k === smart.index && "hl")} role="option" aria-selected={k === smart.index}
                   onClick={() => handlers.pick(el.id, it)}>
                {it.label}
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
});

/* ── AI assist panel ─────────────────────────────────────────────── */
const ASSIST_ACTIONS = [
  { id: "continue", label: "Continue scene", sub: "Write what happens next", icon: "Sparkle", apply: "insert" },
  { id: "rewrite", label: "Rewrite scene", sub: "Sharper, more visual", icon: "Wand", apply: "replace" },
  { id: "dialogue", label: "Punch up dialogue", sub: "Subtext, distinct voices", icon: "Dialogue", apply: "replace" },
  { id: "expand", label: "Expand action", sub: "More cinematic detail", icon: "Expand", apply: "replace" },
  { id: "ideas", label: "Next beat ideas", sub: "Three directions", icon: "Bulb", apply: "ideas" },
  { id: "format", label: "Fix formatting", sub: "Turn rough notes into script", icon: "Action", apply: "replace" },
];

function AssistPanel({ getContext, applyResult, settings, engineStatus, onOpenSettings, setActivity, language }) {
  const toast = useToast();
  const [instruction, setInstruction] = useState("");
  const [run, setRun] = useState(null); // {action, status, elements, partial, ideas, error, ctx}
  const abortRef = useRef(null);
  const ctxNow = getContext();
  const engineReady = engineStatus && engineStatus.selected;

  const start = async (actionId, extraInstruction, translateTo) => {
    const ctx = getContext();
    if (!ctx) return;
    const action = ASSIST_ACTIONS.find((a) => a.id === actionId) || { id: actionId, apply: "replace", label: "Custom" };
    const controller = new AbortController();
    abortRef.current = controller;
    const instr = (extraInstruction != null ? extraInstruction : instruction).trim();
    const state = { action, status: "running", elements: [], partial: null, ideas: [], error: null, ctx, translateTo, instruction: instr };
    setRun(state); setActivity("working");
    const els = [];
    try {
      if (translateTo) {
        const out = ctx.target.map((e) => ({ type: e.type, text: e.text }));
        await api.stream("/api/translate", { elements: out, target_language: translateTo, heading_style: settings.headingStyle,
                                             engine: enginePayload(settings) }, (ev) => {
          if (ev.type === "element") { out[ev.index] = ev.element; setRun((r) => ({ ...r, elements: out.filter((e) => e.text.trim()) })); }
        }, controller.signal);
        setRun((r) => ({ ...r, status: "done", elements: out.filter((e) => e.text.trim()) }));
      } else {
        await api.stream("/api/assist", {
          action: action.id === "custom" ? "custom" : action.id, instruction: instr,
          target: plainElements(ctx.target), before: plainElements(ctx.before), characters: ctx.characters,
          language, heading_style: settings.headingStyle, title: ctx.title, creativity: settings.creativity,
          engine: enginePayload(settings),
        }, (ev) => {
          if (ev.type === "partial") setRun((r) => ({ ...r, partial: ev.element }));
          else if (ev.type === "element") { els.push(ev.element); setRun((r) => ({ ...r, partial: null, elements: els.slice() })); }
          else if (ev.type === "idea") setRun((r) => ({ ...r, ideas: [...r.ideas, ev.text] }));
          else if (ev.type === "partial_text") setRun((r) => ({ ...r, ideaText: ev.text }));
        }, controller.signal);
        setRun((r) => ({ ...r, status: "done", partial: null }));
      }
      setActivity("done");
    } catch (e) {
      if (e && e.name === "AbortError") { setRun((r) => ({ ...r, status: "done", partial: null })); setActivity("ready"); }
      else { setRun((r) => ({ ...r, status: "error", error: { message: e.message, hint: e.hint, code: e.code } })); setActivity("error"); }
    } finally {
      abortRef.current = null;
    }
  };

  const accept = (mode) => {
    if (!run || !run.elements.length) return;
    applyResult(mode, run.elements, run.ctx);
    toast(mode === "insert" ? `Added ${run.elements.length} lines` : "Scene updated · Ctrl+Z to undo");
    setRun(null);
  };

  const resultRef = useRef(null);
  const runKey = run ? run.action.id + (run.translateTo || "") + run.ctx.startId : null;
  useEffect(() => {
    if (runKey && resultRef.current) resultRef.current.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [runKey]);
  const busy = run && run.status === "running";
  const sceneLabel = ctxNow ? (ctxNow.heading || "Opening (no scene heading)") : "—";
  return (
    <section className="panel assist" data-screen-label="AI assist">
      <div className="panel-head">
        <span className="panel-icon"><Icon.Sparkle s={16} /></span>
        <span className="panel-eyebrow">AI ASSIST</span>
        <span className="panel-head-spacer"></span>
        {engineReady && <span className="badge" title={engineStatus.selected.label}>{engineStatus.selected.provider.toUpperCase()}</span>}
      </div>
      <div className="assist-body">
        {!engineReady ? (
          <div className="assist-empty">
            <Icon.Cpu s={26} /><br /><br />
            Connect an AI engine to get suggestions. Everything else in the Writer works without one.<br /><br />
            <button className="btn btn-ghost btn-sm" onClick={() => onOpenSettings("engine")} type="button">Open AI settings</button>
          </div>
        ) : (
          <>
            <div className="assist-scope">
              <span className="as-k">WORKING ON SCENE {ctxNow && ctxNow.sceneNumber ? ctxNow.sceneNumber : ""}</span>
              <span className="as-v">{sceneLabel}</span>
            </div>
            <div className="assist-actions">
              {ASSIST_ACTIONS.map((a) => {
                const I = Icon[a.icon];
                return (
                  <button key={a.id} className="assist-btn" disabled={busy || !ctxNow} onClick={() => start(a.id)} type="button">
                    <I s={16} /><b>{a.label}</b><span>{a.sub}</span>
                  </button>
                );
              })}
            </div>
            <div className="field">
              <label>Direction (optional)</label>
              <textarea className="input" rows={2} value={instruction} onChange={(e) => setInstruction(e.target.value)}
                        placeholder="e.g. make Faizal more menacing, end on a cliffhanger" disabled={busy} />
              <div className="input-row">
                <button className="btn btn-ghost btn-sm" disabled={busy || !instruction.trim() || !ctxNow} onClick={() => start("custom")} type="button"><Icon.Wand /> Apply to scene</button>
                <span style={{ flex: 1 }}></span>
                <Menu placement="up" align="right" disabled={busy || !ctxNow} trigger={({ toggle, disabled }) => (
                  <button className="btn btn-ghost btn-sm" onClick={toggle} disabled={disabled} type="button"><Icon.Globe /> Translate</button>
                )}>
                  <div className="menu-label">TRANSLATE THIS SCENE INTO</div>
                  {languages().map((l) => <MenuItem key={l.code} onClick={() => start("translate", "", l.code)} sub={l.native}>{l.code}</MenuItem>)}
                </Menu>
              </div>
            </div>
            {run && (
              <div className="assist-result" ref={resultRef}>
                <div className="assist-result-head">
                  <span>{run.translateTo ? `TRANSLATION · ${run.translateTo.toUpperCase()}` : run.action.label.toUpperCase()}</span>
                  <span className="grow"></span>
                  {busy ? <button className="btn btn-stop btn-sm" style={{ height: 26 }} onClick={() => abortRef.current && abortRef.current.abort()} type="button"><Icon.Stop s={11} /> Stop</button>
                        : <button className="icon-btn" style={{ width: 26, height: 26 }} onClick={() => setRun(null)} aria-label="Dismiss" type="button"><Icon.X s={13} /></button>}
                </div>
                {run.status === "error" ? (
                  <div style={{ padding: 12 }}><ErrorCard error={run.error} actions={
                    ENGINE_SETUP_CODES.has(run.error.code) ? <button className="btn btn-ghost btn-sm" onClick={() => onOpenSettings("engine")} type="button">Open settings</button>
                      : <button className="btn btn-ghost btn-sm" onClick={() => start(run.action.id, run.instruction, run.translateTo)} type="button">Try again</button>} /></div>
                ) : run.action.apply === "ideas" ? (
                  <div style={{ padding: 12, display: "flex", flexDirection: "column", gap: 10 }}>
                    {!run.ideas.length && <div className="assist-empty">{busy ? "Thinking of directions…" : "No ideas came back. Try again."}</div>}
                    {run.ideas.map((idea, k) => (
                      <div className="idea" key={k}>
                        <span className="idea-n">IDEA {k + 1}</span>
                        <p>{idea}</p>
                        <div><button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => start("continue", `Write this: ${idea}`)} type="button"><Icon.Pen s={13} /> Write this</button></div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <>
                    <MiniPaper elements={run.elements} partial={run.partial} />
                    {!busy && (
                      <div className="assist-result-actions">
                        {run.action.apply === "insert" ? (
                          <button className="btn btn-primary btn-sm" disabled={!run.elements.length} onClick={() => accept("insert")} type="button"><Icon.Check /> Insert after scene</button>
                        ) : (
                          <button className="btn btn-primary btn-sm" disabled={!run.elements.length} onClick={() => accept("replace")} type="button"><Icon.Check /> Replace scene</button>
                        )}
                        {run.action.apply !== "insert" && <button className="btn btn-ghost btn-sm" disabled={!run.elements.length} onClick={() => accept("insert")} type="button">Insert below</button>}
                        <button className="btn btn-ghost btn-sm" onClick={() => start(run.action.id, run.instruction, run.translateTo)} type="button"><Icon.Refresh /> Retry</button>
                      </div>
                    )}
                  </>
                )}
              </div>
            )}
            {!run && <div className="note"><Icon.Info /><span>Suggestions appear here first. Nothing in your script changes until you insert or replace, and Ctrl+Z undoes it.</span></div>}
          </>
        )}
      </div>
    </section>
  );
}

/* ── Modals ──────────────────────────────────────────────────────── */
function TitlePageModal({ open, titlePage, onClose, onSave }) {
  const [tp, setTp] = useState(titlePage);
  useEffect(() => { if (open) setTp(titlePage); }, [open, titlePage]);
  const set = (k) => (e) => setTp((t) => ({ ...t, [k]: e.target.value }));
  return (
    <Modal open={open} onClose={onClose} title="Title page" sub="SCRIPT DETAILS" size="narrow"
           footer={<><button className="btn btn-ghost" onClick={onClose} type="button">Cancel</button>
                     <button className="btn btn-primary" onClick={() => { onSave(tp); onClose(); }} type="button"><Icon.Check /> Save</button></>}>
      <div className="modal-body">
        <div className="field"><label>Title</label><input className="input" value={tp.title || ""} onChange={set("title")} placeholder="Untitled Screenplay" autoFocus /></div>
        <div className="input-row" style={{ alignItems: "flex-start" }}>
          <div className="field" style={{ flex: "0 0 150px" }}><label>Credit</label><input className="input" value={tp.credit || ""} onChange={set("credit")} placeholder="Written by" /></div>
          <div className="field" style={{ flex: 1 }}><label>Author</label><input className="input" value={tp.author || ""} onChange={set("author")} placeholder="Your name or pen name" /></div>
        </div>
        <div className="field"><label>Source</label><input className="input" value={tp.source || ""} onChange={set("source")} placeholder="Based on the novel by…" /></div>
        <div className="input-row" style={{ alignItems: "flex-start" }}>
          <div className="field" style={{ flex: 1 }}><label>Contact</label><textarea className="input" rows={3} value={tp.contact || ""} onChange={set("contact")} placeholder={"Email\nPhone"} /></div>
          <div className="field" style={{ flex: "0 0 170px" }}><label>Draft</label><input className="input" value={tp.draft_date || ""} onChange={set("draft_date")} placeholder="First draft · 2026" /></div>
        </div>
      </div>
    </Modal>
  );
}

function ScriptsModal({ open, onClose, currentId, onOpen, onNew, onImport, onDelete }) {
  const [list, setList] = useState([]);
  useEffect(() => { if (open) setList(scriptsStore.list()); }, [open]);
  return (
    <Modal open={open} onClose={onClose} title="Your scripts" sub="SAVED IN THIS BROWSER" size="narrow"
           footer={<><button className="btn btn-ghost" onClick={onImport} type="button"><Icon.Upload /> Import .fdx / .fountain / .txt</button>
                     <button className="btn btn-primary" onClick={onNew} type="button"><Icon.Plus /> New script</button></>}>
      <div className="modal-body" style={{ gap: 10 }}>
        {!list.length && <div className="empty-small">No scripts yet.</div>}
        {list.map((m) => (
          <div className="history-item" key={m.id}>
            <div className="hi-top">
              <div className="hi-title">{m.title || "Untitled Screenplay"}</div>
              {m.id === currentId ? <span className="badge acc">OPEN</span> : <span className="badge">{(m.language || "English").toUpperCase()}</span>}
            </div>
            <div className="hi-meta"><span>Edited {timeAgo(m.updatedAt)}</span><span>{m.scenes || 0} scenes</span></div>
            <div className="hi-actions">
              <button className="btn btn-ghost btn-sm" disabled={m.id === currentId} onClick={() => onOpen(m.id)} type="button"><Icon.Pen s={14} /> Open</button>
              <span style={{ flex: 1 }}></span>
              <ConfirmButton onConfirm={() => { onDelete(m.id); setList(scriptsStore.list()); }}><Icon.Trash /></ConfirmButton>
            </div>
          </div>
        ))}
      </div>
    </Modal>
  );
}

function ShortcutsModal({ open, onClose }) {
  const rows = [
    ["Enter", "New element: Scene → Action, Character → Dialogue, Dialogue → Character, Transition → Scene"],
    ["Enter on an empty line", "Change it: empty Action becomes a Scene Heading, anything else becomes Action"],
    ["Tab", "Change the element type: Action → Character → Transition, Dialogue ↔ Parenthetical"],
    ["Tab at the end of dialogue", "Add a parenthetical after it"],
    ["Shift + Tab", "Cycle the element type backwards"],
    ["Ctrl/⌘ + 1 … 7", "Scene, Action, Character, Parenthetical, Dialogue, Transition, Shot"],
    ["( in empty dialogue", "Start a parenthetical"],
    ["Tab / Enter in a suggestion list", "Accept a character, location, time or transition"],
    ["Ctrl/⌘ + Z  ·  Ctrl/⌘ + Shift + Z", "Undo · Redo"],
    ["Ctrl/⌘ + S", "Save now (it also saves automatically)"],
    ["Backspace at the start", "Join with the line above (or delete an empty line)"],
    ["Paste several lines", "Formatted automatically into screenplay elements"],
  ];
  return (
    <Modal open={open} onClose={onClose} title="Keyboard shortcuts" sub="WRITER" size="narrow">
      <div className="modal-body"><div className="kbd-grid">{rows.map(([k, v]) => <Fragment key={k}><kbd>{k}</kbd><span>{v}</span></Fragment>)}</div></div>
    </Modal>
  );
}

function TranslateScriptModal({ open, onClose, script, settings, onDone }) {
  const toast = useToast();
  const [target, setTarget] = useState("Tamil");
  const [prog, setProg] = useState(null);
  const abortRef = useRef(null);
  useEffect(() => { if (!open && abortRef.current) abortRef.current.abort(); }, [open]);
  const go = async () => {
    const src = plainElements(script.elements);
    const out = src.map((e) => ({ ...e }));
    const controller = new AbortController();
    abortRef.current = controller;
    setProg({ done: 0, total: src.length });
    try {
      let n = 0;
      await api.stream("/api/translate", { elements: src, target_language: target, heading_style: settings.headingStyle, engine: enginePayload(settings) },
        (ev) => { if (ev.type === "element") { out[ev.index] = ev.element; n += 1; setProg({ done: n, total: src.length }); } }, controller.signal);
      onDone(out, target);
      toast(`Translated into ${target} as a new script`);
      onClose();
    } catch (e) {
      if (!(e && e.name === "AbortError")) toast(e.message, { kind: "error" });
    } finally { abortRef.current = null; setProg(null); }
  };
  return (
    <Modal open={open} onClose={onClose} title="Translate script" sub="CREATES A NEW COPY" size="narrow"
           footer={<><button className="btn btn-ghost" onClick={onClose} type="button">Cancel</button>
                     <button className="btn btn-primary" onClick={go} disabled={!!prog || !script.elements.some((e) => e.text.trim())} type="button"><Icon.Globe /> Translate</button></>}>
      <div className="modal-body">
        <div className="field"><label>Into</label><LanguageDropdown value={target} onChange={setTarget} placement="down" disabled={!!prog} /></div>
        <span className="help" style={{ fontSize: 13, color: "var(--faint)" }}>Your original stays as it is. The translation keeps every scene heading, cue and parenthetical in place.</span>
        {prog && (<><ProgressBar value={prog.total ? prog.done / prog.total : 0} /><span className="status-line">{prog.done} of {prog.total} lines</span></>)}
      </div>
    </Modal>
  );
}

/* ── The Writer ──────────────────────────────────────────────────── */
function loadOrCreateScript() {
  const id = store.get("writer.current", null);
  const existing = scriptsStore.load(id) || (scriptsStore.list()[0] && scriptsStore.load(scriptsStore.list()[0].id));
  const script = existing || scriptsStore.create({});
  script.elements = withIds(script.elements && script.elements.length ? script.elements : [{ type: "heading", text: "" }]);
  store.set("writer.current", script.id);
  return script;
}

function WriterView({ active, settings, engineStatus, onOpenSettings, setActivity, openRequest }) {
  const toast = useToast();
  const initial = useMemo(loadOrCreateScript, []);
  const [doc, setDoc] = useState(() => ({ id: initial.id, titlePage: initial.titlePage || {}, language: initial.language || settings.language, createdAt: initial.createdAt }));
  const [elements, setElements] = useState(initial.elements);
  const [activeId, setActiveId] = useState(initial.elements[0].id);
  const [smart, setSmart] = useState(null);
  const [saveState, setSaveState] = useState("saved");
  const [mode, setMode] = useState("edit");
  const [zoom, setZoom] = useState(() => store.get("writer.zoom", 1));
  const [panels, setPanels] = useState(() => store.get("writer.panels", { side: true, assist: true }));
  const [modal, setModal] = useState(null); // title | scripts | keys | translate
  const scrollRef = useRef(null);
  const fileRef = useRef(null);
  const refs = useRef(new Map());
  const focusReq = useRef(null);
  const hist = useRef({ past: [], future: [], key: null, time: 0 });
  const tabbed = useRef(new Set());
  const dismissed = useRef(null);
  const elsRef = useLatest(elements);
  const docRef = useLatest(doc);
  const activeRef = useLatest(activeId);
  const smartRef = useLatest(smart);
  const width = useElementWidth(scrollRef);
  const fontSize = paperFont(width, zoom, 17);

  const lang = langInfo(doc.language);
  const words = useMemo(() => headingWords(lang, settings.headingStyle), [lang, settings.headingStyle]);
  const deferred = useDeferredValue(elements);
  const layout = useMemo(() => layoutScreenplay(deferred, lang, { sceneNumbers: true, paper: settings.export.paper }), [deferred, lang, settings.export.paper]);
  const scenes = useMemo(() => scenesOf(deferred), [deferred]);
  const characters = useMemo(() => charactersOf(deferred), [deferred]);
  const locations = useMemo(() => locationsOf(deferred, words), [deferred, words]);
  const ctxRef = useLatest({ characters, locations, words });

  // page breaks and scene numbers, keyed by element id
  const { breakBefore, sceneNos, pageOf } = useMemo(() => {
    const pageOf = new Map(), breakBefore = new Map(), sceneNos = new Map();
    let prevPage = 1;
    deferred.forEach((e, i) => {
      const p = layout.startPage.get(i);
      if (p) { if (p > prevPage) breakBefore.set(e.id, p); prevPage = p; }
      pageOf.set(e.id, p || prevPage);
    });
    scenes.forEach((s) => sceneNos.set(s.id, s.number));
    return { breakBefore, sceneNos, pageOf };
  }, [deferred, layout, scenes]);

  /* ── persistence ──
     Each tab remembers which saved version of the script it is showing (sync.savedAt). A save from
     another tab arrives as a "storage" event: with no unsaved edits here, this tab shows the newer
     version at once. If both tabs changed the script, this tab's version is saved as a copy instead
     of being written over the other one. Nothing is ever overwritten silently. */
  const sync = useRef({ savedAt: initial.updatedAt || 0, loaded: null });
  const mounted = useRef(false);
  const saveStateRef = useLatest(saveState);

  // Show a script that came from storage (switching, another tab, a restored backup).
  const showScript = (script) => {
    const els = withIds(script.elements && script.elements.length ? script.elements : [{ type: "heading", text: "" }]);
    const nextDoc = { id: script.id, titlePage: script.titlePage || {}, language: script.language || "English", createdAt: script.createdAt };
    sync.current = { savedAt: script.updatedAt || 0, loaded: { elements: els, doc: nextDoc } };
    setDoc(nextDoc);
    setElements(els);
    setSaveState("saved");
    hist.current = { past: [], future: [], key: null, time: 0 };
    return els;
  };

  const persist = () => {
    const d = docRef.current;
    const els = elsRef.current.map(({ id, type, text }) => ({ id, type, text }));
    const stored = scriptsStore.meta(d.id);
    if (stored && stored.updatedAt > sync.current.savedAt) {
      // Another tab saved this script after this tab loaded it: keep both versions.
      const title = (d.titlePage.title || "Untitled Screenplay") + " (from another tab)";
      const copy = scriptsStore.create({ language: d.language, elements: els, titlePage: { ...d.titlePage, title } });
      const nextDoc = { ...d, id: copy.id, titlePage: copy.titlePage, createdAt: copy.createdAt };
      sync.current = { savedAt: copy.updatedAt, loaded: { elements: elsRef.current, doc: nextDoc } };
      setDoc(nextDoc);
      store.set("writer.current", copy.id);
      setSaveState(scriptsStore.meta(copy.id) ? "saved" : "error");
      toast(`This script was also changed in another tab, so your version was saved as “${title}”. Both are in Scripts.`, { kind: "error" });
      return true;
    }
    const saved = scriptsStore.save({ ...d, elements: els });
    if (saved) sync.current.savedAt = saved.updatedAt;
    setSaveState(saved ? "saved" : "error");
    return !!saved;
  };

  useEffect(() => {
    if (!mounted.current) { mounted.current = true; return; } // the script as it was loaded: nothing to save
    const loaded = sync.current.loaded;
    if (loaded && loaded.elements === elements && loaded.doc === doc) return; // just shown from storage
    sync.current.loaded = null;
    setSaveState("pending");
    const t = setTimeout(persist, 700);
    return () => clearTimeout(t);
  }, [elements, doc]);
  useEffect(() => { store.set("writer.zoom", zoom); }, [zoom]);
  useEffect(() => { store.set("writer.panels", panels); }, [panels]);

  const saveNow = () => (saveStateRef.current === "saved" ? true : persist());

  const loadScript = useCallback((script) => {
    saveNow();
    const els = showScript(script);
    setActiveId(els[0].id);
    focusReq.current = { id: els[els.length - 1].id, caret: "end" };
    store.set("writer.current", script.id);
    if (scrollRef.current) scrollRef.current.scrollTop = 0;
  }, []);

  // Another tab saved the script open here.
  useEffect(() => {
    const onStorage = (e) => {
      if (!e.newValue || e.key !== "bhai.script." + docRef.current.id) return;
      let s;
      try { s = JSON.parse(e.newValue); } catch (err) { return; }
      if (!s || (s.updatedAt || 0) <= sync.current.savedAt) return;
      if (saveStateRef.current === "pending") return; // edits are waiting here: persist() keeps both versions
      const keep = activeRef.current;
      const els = showScript(s);
      setActiveId(els.some((x) => x.id === keep) ? keep : els[0].id);
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  // A restored backup replaced the open script in storage: show that copy without saving over it first.
  useEffect(() => {
    const onRestored = (e) => {
      const ids = (e.detail && e.detail.ids) || [];
      if (!ids.includes(docRef.current.id)) return;
      const s = scriptsStore.load(docRef.current.id);
      if (!s) return;
      setActiveId(showScript(s)[0].id);
    };
    window.addEventListener("bhai:restored", onRestored);
    return () => window.removeEventListener("bhai:restored", onRestored);
  }, []);

  // A screenplay sent from the Converter or history.
  useEffect(() => {
    if (!openRequest) return;
    const created = scriptsStore.create({ title: openRequest.title, elements: openRequest.elements, language: openRequest.language });
    loadScript(created);
    toast("Opened in the Writer as a new script");
  }, [openRequest]);

  /* ── focus management ── */
  const registerRef = useCallback((id, node) => { if (node) refs.current.set(id, node); else refs.current.delete(id); }, []);
  useLayoutEffect(() => {
    const req = focusReq.current;
    if (!req) return;
    const node = refs.current.get(req.id);
    if (!node) return;
    focusReq.current = null;
    node.focus({ preventScroll: true });
    const pos = req.caret === "end" ? node.value.length : req.caret === "start" ? 0 : Math.min(req.caret, node.value.length);
    node.setSelectionRange(pos, req.caretEnd != null ? Math.min(req.caretEnd, node.value.length) : pos);
    keepInView(node, req.center);
  });
  const keepInView = (node, center) => {
    const scroller = scrollRef.current;
    if (!scroller || !node) return;
    const r = node.getBoundingClientRect(), box = scroller.getBoundingClientRect();
    if (center && (r.top < box.top || r.bottom > box.bottom)) { node.scrollIntoView({ block: "center", behavior: "smooth" }); return; }
    const low = box.bottom - box.height * 0.28;
    if (r.bottom > low) scroller.scrollTop += r.bottom - low;
    else if (r.top < box.top + 40) scroller.scrollTop -= box.top + 40 - r.top;
  };
  const focusEl = (id, caret = "end", extra = {}) => { focusReq.current = { id, caret, ...extra }; setActiveId(id); };

  /* ── history (undo/redo) ── */
  const commit = (next, opts = {}) => {
    const h = hist.current;
    const now = Date.now();
    if (!(opts.coalesce && h.key === opts.coalesce && now - h.time < 1200)) {
      h.past.push({ elements: elsRef.current, focus: activeRef.current });
      if (h.past.length > 300) h.past.shift();
    }
    h.key = opts.coalesce || null; h.time = now; h.future = [];
    setElements(next);
  };
  const undo = () => {
    const h = hist.current;
    const prev = h.past.pop();
    if (!prev) return;
    h.future.push({ elements: elsRef.current, focus: activeRef.current }); h.key = null;
    setElements(prev.elements);
    const id = prev.elements.some((e) => e.id === prev.focus) ? prev.focus : prev.elements[0].id;
    focusEl(id, "end");
  };
  const redo = () => {
    const h = hist.current;
    const nxt = h.future.pop();
    if (!nxt) return;
    h.past.push({ elements: elsRef.current, focus: activeRef.current }); h.key = null;
    setElements(nxt.elements);
    const id = nxt.elements.some((e) => e.id === nxt.focus) ? nxt.focus : nxt.elements[0].id;
    focusEl(id, "end");
  };

  /* ── SmartType ── */
  const updateSmart = (el, caretAtEnd) => {
    if (!el || !caretAtEnd || (dismissed.current && dismissed.current === el.id + "|" + el.text)) { setSmart(null); return; }
    const s = smartSuggestions(el, ctxRef.current);
    setSmart(s ? { ...s, id: el.id, index: 0 } : null);
  };
  const applySmart = (id, item) => {
    const els = elsRef.current;
    const i = els.findIndex((e) => e.id === id);
    if (i < 0) return;
    const next = els.slice();
    next[i] = { ...els[i], text: item.value };
    commit(next, { coalesce: "smart" + id });
    focusEl(id, "end");
    // Scene headings chain: INT. → location → time of day. Everything else is complete.
    if (next[i].type === "heading" && item.value.endsWith(" ")) {
      dismissed.current = null;
      updateSmart(next[i], true);
    } else {
      dismissed.current = id + "|" + item.value;
      setSmart(null);
    }
  };

  /* ── editing operations ── */
  const setTypeOf = (id, type) => {
    const els = elsRef.current;
    const i = els.findIndex((e) => e.id === id);
    if (i < 0 || els[i].type === type) { focusEl(id, "end"); return; }
    const next = els.slice();
    next[i] = retype(els[i], type);
    commit(next);
    if (type === "parenthetical") focusEl(id, Math.max(1, next[i].text.length - 1));
    else focusEl(id, "end");
  };

  const handlers = useMemo(() => ({
    change(id, value, caret) {
      const els = elsRef.current;
      const i = els.findIndex((e) => e.id === id);
      if (i < 0) return;
      const next = els.slice();
      next[i] = { ...els[i], text: value };
      commit(next, { coalesce: "type" + id });
      if (dismissed.current && !dismissed.current.startsWith(id + "|")) dismissed.current = null;
      updateSmart(next[i], caret >= value.length);
      const node = refs.current.get(id);
      if (node) requestAnimationFrame(() => keepInView(node, false));
    },
    focus(id) {
      setActiveId(id);
      const el = elsRef.current.find((e) => e.id === id);
      const node = refs.current.get(id);
      updateSmart(el, node ? node.selectionStart >= node.value.length : false);
    },
    select(id, node) {
      const s = smartRef.current;
      if (s && s.id === id && node.selectionStart < node.value.length) setSmart(null);
    },
    pick(id, item) { applySmart(id, item); },
    async paste(e, id) {
      const text = e.clipboardData.getData("text/plain");
      if (!text || text.split("\n").filter((l) => l.trim()).length < 2) return;
      e.preventDefault();
      try {
        const res = await api.post("/api/parse", { text });
        const parsed = withIds(res.elements);
        if (!parsed.length) return;
        const els = elsRef.current;
        const i = els.findIndex((x) => x.id === id);
        const next = els.slice();
        const replaceCurrent = i >= 0 && !els[i].text.trim();
        next.splice(replaceCurrent ? i : i + 1, replaceCurrent ? 1 : 0, ...parsed);
        commit(next);
        focusEl(parsed[parsed.length - 1].id, "end");
        toast(`Pasted ${parsed.length} screenplay elements`);
      } catch (err) { toast(err.message, { kind: "error" }); }
    },
    key(e, id) {
      if (e.nativeEvent.isComposing || e.keyCode === 229) return; // IME composition (Tamil, Japanese, …)
      const els = elsRef.current;
      const i = els.findIndex((x) => x.id === id);
      if (i < 0) return;
      const el = els[i];
      const ta = e.target;
      const start = ta.selectionStart, end = ta.selectionEnd;
      const text = el.text;
      const mod = e.ctrlKey || e.metaKey;
      const s = smartRef.current;
      if (s && s.id === id && s.items.length && !mod) {
        if (e.key === "ArrowDown") { e.preventDefault(); setSmart({ ...s, index: (s.index + 1) % s.items.length }); return; }
        if (e.key === "ArrowUp") { e.preventDefault(); setSmart({ ...s, index: (s.index - 1 + s.items.length) % s.items.length }); return; }
        if ((e.key === "Tab" && !e.shiftKey) || e.key === "Enter") { e.preventDefault(); applySmart(id, s.items[s.index]); return; }
        if (e.key === "Escape") { e.preventDefault(); dismissed.current = id + "|" + text; setSmart(null); return; }
      }
      if (mod && /^[1-7]$/.test(e.key)) { e.preventDefault(); setTypeOf(id, ELEMENTS[Number(e.key) - 1].type); return; }
      if (mod && !e.altKey && (e.key === "z" || e.key === "Z")) { e.preventDefault(); if (e.shiftKey) redo(); else undo(); return; }
      if (mod && (e.key === "y" || e.key === "Y")) { e.preventDefault(); redo(); return; }
      if (mod && (e.key === "s" || e.key === "S")) { e.preventDefault(); if (saveNow()) toast("Saved in this browser"); return; }

      if (e.key === "Enter" && !e.shiftKey && !mod && !e.altKey) {
        e.preventDefault();
        if (!text.trim()) {
          setTypeOf(id, el.type === "action" ? "heading" : "action");
          return;
        }
        let type = el.type;
        if (type === "action" && looksLikeHeading(text, ctxRef.current.words)) type = "heading";
        else if (type === "action" && looksLikeTransition(text, ctxRef.current.words)) type = "transition";
        const next = els.slice();
        // only a closing bracket after the caret counts as "at the end" (e.g. "(quietly|)")
        const atEnd = start >= text.length || (start === end && /^[\s)）]*$/.test(text.slice(end)));
        if (atEnd) {
          const ne = { id: uid(), type: NEXT_ON_ENTER[type] || "action", text: "" };
          next[i] = { ...el, type };
          next.splice(i + 1, 0, ne);
          commit(next);
          focusEl(ne.id, "start");
        } else {
          const left = text.slice(0, start).replace(/\s+$/, "");
          const right = text.slice(end).replace(/^\s+/, "");
          const ne = { id: uid(), type: el.type === "character" || el.type === "heading" ? NEXT_ON_ENTER[el.type] : el.type, text: right };
          next[i] = { ...el, type, text: left };
          next.splice(i + 1, 0, ne);
          commit(next);
          focusEl(ne.id, "start");
        }
        tabbed.current.delete(id);
        setSmart(null);
        return;
      }
      if (e.key === "Tab" && !mod && !e.altKey) {
        e.preventDefault();
        if (e.shiftKey) {
          const k = TYPE_CYCLE.indexOf(el.type);
          setTypeOf(id, TYPE_CYCLE[(k - 1 + TYPE_CYCLE.length) % TYPE_CYCLE.length]);
          return;
        }
        if (text.trim() && start >= text.length && (el.type === "dialogue" || el.type === "action")) {
          const ne = el.type === "dialogue" ? { id: uid(), type: "parenthetical", text: "()" } : { id: uid(), type: "character", text: "" };
          const next = els.slice();
          next.splice(i + 1, 0, ne);
          commit(next);
          focusEl(ne.id, ne.type === "parenthetical" ? 1 : "start");
          return;
        }
        const nt = nextOnTab(el.type, tabbed.current.has(id));
        tabbed.current.add(id);
        setTypeOf(id, nt);
        return;
      }
      if (e.key === "Backspace" && start === 0 && end === 0) {
        if (!text) {
          if (els.length === 1) return;
          e.preventDefault();
          const next = els.slice(); next.splice(i, 1);
          commit(next);
          focusEl(i > 0 ? els[i - 1].id : els[1].id, i > 0 ? "end" : "start");
          return;
        }
        if (i > 0) {
          e.preventDefault();
          const prev = els[i - 1];
          const next = els.slice();
          next[i - 1] = { ...prev, text: prev.text + text };
          next.splice(i, 1);
          commit(next);
          focusEl(prev.id, prev.text.length);
        }
        return;
      }
      if (e.key === "Delete" && start === text.length && end === text.length && i < els.length - 1) {
        e.preventDefault();
        const nx = els[i + 1];
        const next = els.slice();
        next[i] = { ...el, text: text + nx.text };
        next.splice(i + 1, 1);
        commit(next);
        focusEl(id, text.length);
        return;
      }
      if (e.key === "ArrowUp" && !e.shiftKey && !mod && i > 0 && caretLines(ta).first) { e.preventDefault(); focusEl(els[i - 1].id, "end"); return; }
      if (e.key === "ArrowDown" && !e.shiftKey && !mod && i < els.length - 1 && caretLines(ta).last) { e.preventDefault(); focusEl(els[i + 1].id, "start"); return; }
      if (e.key === "(" && el.type === "dialogue" && !text.trim()) {
        e.preventDefault();
        const next = els.slice(); next[i] = { ...el, type: "parenthetical", text: "()" };
        commit(next); focusEl(id, 1);
      }
    },
  }), []);

  /* ── AI assist plumbing ── */
  const getContext = useCallback(() => {
    const els = elsRef.current;
    let idx = els.findIndex((e) => e.id === activeRef.current);
    if (idx < 0) idx = els.length - 1;
    const [start, end] = sceneRange(els, idx);
    const target = els.slice(start, end);
    if (!target.length) return null;
    const heading = target[0].type === "heading" ? upperIfCased(target[0].text.trim()) : "";
    const sceneNumber = heading ? els.slice(0, start + 1).filter((e) => e.type === "heading").length : 0;
    return { target, before: els.slice(Math.max(0, start - 40), start), startId: target[0].id, endId: target[target.length - 1].id,
             heading, sceneNumber, characters: charactersOf(els).map((c) => c.name), title: docRef.current.titlePage.title || "" };
  }, []);

  const applyResult = (mode, newEls, ctx) => {
    const els = elsRef.current;
    const s = els.findIndex((e) => e.id === ctx.startId);
    const eIdx = els.findIndex((e) => e.id === ctx.endId);
    const incoming = withIds(newEls);
    const next = els.slice();
    if (mode === "replace" && s >= 0 && eIdx >= s) next.splice(s, eIdx - s + 1, ...incoming);
    else {
      const at = eIdx >= 0 ? eIdx + 1 : next.length;
      // don't leave an empty line hanging between the scene and the new text
      if (at > 0 && !next[at - 1].text.trim()) next.splice(at - 1, 1, ...incoming);
      else next.splice(at, 0, ...incoming);
    }
    commit(next);
    focusEl(incoming[incoming.length - 1].id, "end", { center: true });
  };

  /* ── script-level actions ── */
  const newScript = () => { loadScript(scriptsStore.create({ language: settings.language })); setModal(null); toast("New script"); };
  const openScript = (id) => { const s = scriptsStore.load(id); if (s) { loadScript(s); setModal(null); } };
  const deleteScript = (id) => {
    scriptsStore.remove(id);
    if (id === doc.id) { const rest = scriptsStore.list(); loadScript(rest.length ? scriptsStore.load(rest[0].id) : scriptsStore.create({})); }
  };
  const importFile = async (file) => {
    if (!file) return;
    try {
      const content = await file.text();
      const res = await api.post("/api/import", { filename: file.name, content });
      const tp = res.screenplay.title_page || {};
      const created = scriptsStore.create({ elements: res.screenplay.elements, language: doc.language,
                                            titlePage: { ...tp, title: tp.title || file.name.replace(/\.[^.]+$/, "") } });
      loadScript(created);
      setModal(null);
      toast(`Imported ${file.name} · ${res.stats.scenes} scenes`);
    } catch (e) { toast(e.message, { kind: "error" }); }
  };
  const doExport = async (fmt) => {
    try {
      const name = await exportScreenplay({ elements, titlePage: { credit: "Written by", ...doc.titlePage }, language: doc.language }, fmt, settings);
      toast(`Downloaded ${name}`);
    } catch (e) { toast(e.message, { kind: "error" }); }
  };
  const copyScript = async () => {
    const ok = await copyText(elementsToText(elements, doc.titlePage, lang));
    toast(ok ? "Script copied as plain text" : "Couldn't copy", ok ? {} : { kind: "error" });
  };
  const jumpTo = (id) => { setMode("edit"); focusEl(id, "end", { center: true }); };
  const switchMode = (m) => {
    setMode(m);
    if (m === "preview") { if (scrollRef.current) scrollRef.current.scrollTop = 0; }
    else focusEl(activeRef.current, "end", { center: true });
  };

  /* ── derived display ── */
  const activeEl = elements.find((e) => e.id === activeId) || elements[0];
  const curPage = pageOf.get(activeEl.id) || 1;
  const totalPages = Math.max(1, Math.ceil(layout.pageCount || 1));
  const activeScene = useMemo(() => {
    const idx = deferred.findIndex((e) => e.id === activeId);
    if (idx < 0) return null;
    for (let k = idx; k >= 0; k--) if (deferred[k].type === "heading") return deferred[k].id;
    return null;
  }, [deferred, activeId]);
  const enterHint = activeEl.text.trim() ? (NEXT_ON_ENTER[activeEl.type] || "action") : (activeEl.type === "action" ? "heading" : "action");
  const tabHint = activeEl.text.trim() && (activeEl.type === "dialogue" || activeEl.type === "action")
    ? (activeEl.type === "dialogue" ? "+ Paren" : "+ Character")
    : ELEMENT_BY_TYPE[nextOnTab(activeEl.type, tabbed.current.has(activeEl.id))].short;
  const sceneSeconds = (i) => {
    const s = scenes[i];
    if (!s) return "";
    const startP = layout.startPage.get(s.index) || 1;
    const nxt = scenes[i + 1];
    const endP = nxt ? (layout.startPage.get(nxt.index) || startP) : layout.pageCount + 1;
    return runtimeLabel(Math.max(0.1, endP - startP || 0.25));
  };

  const cls = cx("writer", !panels.side && "no-side", !panels.assist && "no-assist");
  return (
    <div className={cls}>
      {panels.side && (
        <section className="panel w-side" data-screen-label="Scenes">
          <div className="w-script">
            <div className="w-script-title" onClick={() => setModal("title")} title="Edit title page">
              <b>{doc.titlePage.title || "Untitled Screenplay"}</b>
              <span>{(doc.titlePage.author ? `BY ${doc.titlePage.author} · ` : "")}{lang.code.toUpperCase()}</span>
            </div>
            <Menu placement="down" align="right" trigger={({ toggle }) => (
              <button className="icon-btn" onClick={toggle} aria-label="Script menu" type="button"><Icon.Menu /></button>
            )}>
              <MenuItem icon={<Icon.Plus />} onClick={newScript}>New script</MenuItem>
              <MenuItem icon={<Icon.File />} onClick={() => setModal("scripts")}>Open…</MenuItem>
              <MenuItem icon={<Icon.Upload />} onClick={() => fileRef.current && fileRef.current.click()}>Import .fdx / .fountain / .txt</MenuItem>
              <div className="menu-sep"></div>
              <MenuItem icon={<Icon.Pen />} onClick={() => setModal("title")}>Title page…</MenuItem>
              <MenuItem icon={<Icon.Globe />} onClick={() => setModal("translate")}>Translate script…</MenuItem>
              <MenuItem icon={<Icon.Keyboard />} onClick={() => setModal("keys")}>Keyboard shortcuts</MenuItem>
            </Menu>
          </div>
          <div className="w-sec-head">SCENES <span className="n">{scenes.length}</span></div>
          <div className="scene-list">
            <button className="scene-item title-row" onClick={() => setModal("title")} type="button">
              <span className="sn">[#]</span><span className="sh">TITLE PAGE</span><span className="sd"></span>
            </button>
            {scenes.map((s, i) => (
              <button key={s.id} className="scene-item" aria-current={activeScene === s.id} onClick={() => jumpTo(s.id)} type="button" title={s.heading}>
                <span className="sn">{s.number}.</span>
                <span className="sh">{s.heading || "(untitled scene)"}</span>
                <span className="sd">{sceneSeconds(i)}</span>
              </button>
            ))}
            {!scenes.length && <div className="empty-small" style={{ padding: "18px 10px" }}>Scenes appear here as you write scene headings.</div>}
          </div>
          <div className="w-sec-head">CHARACTERS <span className="n">{characters.length}</span></div>
          <div className="char-list">
            {characters.map((c) => <span key={c.name} className="char-chip">{c.name} <b>{c.count}</b></span>)}
            {!characters.length && <span className="help" style={{ fontSize: 12, color: "var(--ghost)" }}>None yet</span>}
          </div>
        </section>
      )}

      <section className="panel w-main" data-screen-label="Script editor">
        <div className="w-toolbar">
          <button className="icon-btn" aria-pressed={panels.side} onClick={() => setPanels((p) => ({ ...p, side: !p.side }))} title="Scenes panel" type="button"><Icon.Sidebar /></button>
          <div className="el-bar" role="toolbar" aria-label="Element type">
            {ELEMENTS.map((m) => {
              const I = Icon[m.icon];
              return (
                <button key={m.type} className="el-btn" aria-pressed={activeEl.type === m.type} disabled={mode !== "edit"}
                        onMouseDown={(e) => e.preventDefault()} onClick={() => setTypeOf(activeEl.id, m.type)}
                        title={`${m.label} (Ctrl+${m.key})`} type="button">
                  <I s={15} /><span className="el-label">{m.short}</span>
                </button>
              );
            })}
          </div>
          {mode === "edit" && <span className="hint-chip"><kbd>TAB</kbd><b>{tabHint}</b><kbd>ENTER</kbd><b>{ELEMENT_BY_TYPE[enterHint].short}</b></span>}
          <span className="tb-spacer"></span>
          <button className="icon-btn" onClick={undo} title="Undo (Ctrl+Z)" type="button" disabled={mode !== "edit"}><Icon.Undo /></button>
          <button className="icon-btn" onClick={redo} title="Redo (Ctrl+Shift+Z)" type="button" disabled={mode !== "edit"}><Icon.Redo /></button>
          <span className="tb-sep"></span>
          <Segmented value={mode} onChange={switchMode} options={[{ value: "edit", label: "Write", icon: <Icon.Pen s={13} /> }, { value: "preview", label: "Pages", icon: <Icon.Eye s={13} /> }]} />
          <Menu placement="down" align="right" trigger={({ toggle }) => (
            <button className="btn btn-ghost btn-sm" onClick={toggle} type="button"><Icon.Download /> Export <Icon.Chev s={12} /></button>
          )}>
            <div className="menu-label">DOWNLOAD AS</div>
            <MenuItem onClick={() => doExport("pdf")} sub=".pdf">PDF</MenuItem>
            <MenuItem onClick={() => doExport("fdx")} sub=".fdx">Final Draft</MenuItem>
            <MenuItem onClick={() => doExport("docx")} sub=".docx">Word</MenuItem>
            <MenuItem onClick={() => doExport("fountain")} sub=".fountain">Fountain</MenuItem>
            <MenuItem onClick={() => doExport("txt")} sub=".txt">Plain text</MenuItem>
            <div className="menu-sep"></div>
            <MenuItem icon={<Icon.Copy />} onClick={copyScript}>Copy as text</MenuItem>
          </Menu>
          <button className="icon-btn" aria-pressed={panels.assist} onClick={() => setPanels((p) => ({ ...p, assist: !p.assist }))} title="AI assist panel" type="button"><Icon.Sparkle /></button>
        </div>
        <div className="w-scroll" ref={scrollRef}>
          {mode === "edit" ? (
            <div className={cx("ed-paper", layout.tall && "tall")} style={{ "--paper-font": fontSize + "px" }}
                 onMouseDown={(e) => {
                   if (e.target === e.currentTarget) { e.preventDefault(); const last = elsRef.current[elsRef.current.length - 1]; focusEl(last.id, "end"); }
                 }}>
              {elements.map((el) => (
                <ElementRow key={el.id} el={el} active={el.id === activeId} sceneNo={sceneNos.get(el.id)} pageBreak={breakBefore.get(el.id)}
                            smart={smart && smart.id === el.id ? smart : null} handlers={handlers} registerRef={registerRef} />
              ))}
            </div>
          ) : (
            <ScreenplayPages elements={deferred} lang={lang} titlePage={doc.titlePage} showTitle={settings.export.title_page}
                             opts={settings.export} fontSize={fontSize} />
          )}
        </div>
        <div className="w-status">
          <span>Page <b>{curPage}</b> of <b>{totalPages}</b></span>
          <span>≈ <b>{runtimeLabel(layout.pageCount)}</b></span>
          <span><b>{wordCount(deferred).toLocaleString()}</b> words</span>
          <span><b>{scenes.length}</b> scenes</span>
          <select className="lang-mini" value={doc.language} title="Script language"
                  onChange={(e) => setDoc((d) => ({ ...d, language: e.target.value }))}>
            {languages().map((l) => <option key={l.code} value={l.code}>{l.code}</option>)}
          </select>
          <span className="grow"></span>
          <span className={cx("saved", saveState === "saved" && "ok")}>
            {saveState === "saved" ? <><Icon.Check s={11} /> Saved</> : saveState === "error" ? "Not saved: browser storage is full" : "Saving…"}
          </span>
          <span className="zoom">
            <button onClick={() => setZoom((z) => clamp(Math.round((z - 0.1) * 10) / 10, 0.6, 1.6))} aria-label="Zoom out" type="button"><Icon.Minus s={12} /></button>
            <span>{Math.round(zoom * 100)}%</span>
            <button onClick={() => setZoom((z) => clamp(Math.round((z + 0.1) * 10) / 10, 0.6, 1.6))} aria-label="Zoom in" type="button"><Icon.Plus s={12} /></button>
          </span>
          <button className="link-btn" style={{ fontSize: 11 }} onClick={() => setModal("keys")} type="button">Shortcuts</button>
        </div>
      </section>

      {panels.assist && (
        <AssistPanel getContext={getContext} applyResult={applyResult} settings={settings} engineStatus={engineStatus}
                     onOpenSettings={onOpenSettings} setActivity={setActivity} language={doc.language} />
      )}

      <input ref={fileRef} type="file" accept=".fdx,.fountain,.spmd,.txt,.text,.md" style={{ display: "none" }}
             onChange={(e) => { importFile(e.target.files[0]); e.target.value = ""; }} />
      <TitlePageModal open={modal === "title"} titlePage={doc.titlePage} onClose={() => setModal(null)}
                      onSave={(tp) => setDoc((d) => ({ ...d, titlePage: tp }))} />
      <ScriptsModal open={modal === "scripts"} onClose={() => setModal(null)} currentId={doc.id} onOpen={openScript}
                    onNew={newScript} onImport={() => fileRef.current && fileRef.current.click()} onDelete={deleteScript} />
      <ShortcutsModal open={modal === "keys"} onClose={() => setModal(null)} />
      <TranslateScriptModal open={modal === "translate"} onClose={() => setModal(null)} script={{ elements }} settings={settings}
                            onDone={(els, target) => loadScript(scriptsStore.create({
                              elements: els, language: target,
                              titlePage: { ...doc.titlePage, title: `${doc.titlePage.title || "Untitled"} (${target})` } }))} />
    </div>
  );
}
