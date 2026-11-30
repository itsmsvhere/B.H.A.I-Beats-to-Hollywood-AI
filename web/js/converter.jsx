/* B.H.A.I — Converter: story → screenplay, streamed live onto the page. */

const SAMPLE_STORY = `The flat hadn't changed.

Sharmili closed the door behind her and didn't switch on the light. The smell was still there — stale cigarettes, old plaster, a room that had been waiting for her to come back and die in it. She dropped her bag near the door, sat on the edge of the bed, and pressed her ribs where the pain lived.

She walked Marine Drive at dusk. She drank at bars where no one asked questions. The cycle held until the night a young man walked into Gokul's Bar like he owned it.

His name was Faizal. He snapped his fingers at the bartender. When she didn't respond fast enough, he leaned in too close. Sharmili watched from the far end of the counter, her glass cold in her hand.

"Leave her."

Two words. Not loud. They carried anyway.

Faizal turned. He took her in — the healing cuts, the uneven posture — and smiled. It wasn't kind. He walked toward her and asked if she knew who he was. She lifted her glass, drank, set it down. "No."

It landed without weight. That bothered him more than anything she could have said. His hand moved toward her shoulder. A body stepped between them — Muthuvel Pandian. Solid. Quiet. He said something too low to carry. Faizal's expression shifted, and he stepped back. At the door he lingered. "You'll regret this."

She picked up her glass. Drank. Didn't watch him leave.`;

const LOAD_STAGES = [
  "Reading the story…", "Blocking scenes…", "Setting INT./EXT. headings…",
  "Casting characters…", "Formatting dialogue…", "Typesetting the page…",
];
const ENGINE_SETUP_CODES = new Set(["no_engine", "engine_unreachable", "model_missing", "missing_key"]);
const EXPORTS = [["pdf", "PDF"], ["fdx", "FDX"], ["docx", "DOCX"], ["txt", "TXT"], ["fountain", "Fountain"]];

function StreamStatus({ progress, count, translating }) {
  const p = progress || {};
  const frac = p.parts ? Math.min(1, ((p.part || 1) - 1 + Math.min(0.95, count / 40)) / p.parts) : 0.04;
  const label = p.queued ? "QUEUED" : p.wait ? "WAITING" : translating ? `TRANSLATING · ${translating.toUpperCase()}`
    : p.parts > 1 ? `WRITING PART ${p.part || 1}/${p.parts}` : "WRITING";
  return (
    <span className={cx("stream-status", (p.wait || p.queued) && "wait")} role="status" aria-live="polite" title={p.wait || p.queued || (p.engine && p.engine.label) || ""}>
      <span className="dot-s"></span>{label}{count ? ` · ${count} BLOCKS` : ""}
      <ProgressBar value={frac} />
    </span>
  );
}

function ConverterView({ active, settings, engineStatus, onOpenSettings, onEnginesChanged, onOpenInWriter, onHistory, setActivity, loadRequest }) {
  const toast = useToast();
  const cfg = APP_CONFIG || {};
  const maxChars = (cfg.limits && cfg.limits.max_story_chars) || 40000;
  const minChars = (cfg.limits && cfg.limits.min_story_chars) || 50;
  const saved = useMemo(() => store.get("converter", null), []);
  const [story, setStory] = useState(saved && typeof saved.story === "string" ? saved.story : SAMPLE_STORY);
  const [title, setTitle] = useState((saved && saved.title) || "");
  const [lang, setLang] = useState((saved && saved.language) || settings.language);
  const [result, setResult] = useState(saved && saved.result && saved.result.elements && saved.result.elements.length ? saved.result : null);
  const [status, setStatus] = useState(saved && saved.result && saved.result.elements && saved.result.elements.length ? "done" : "ready");
  const [partial, setPartial] = useState(null);
  const [progress, setProgress] = useState(null);
  const [warnings, setWarnings] = useState([]);
  const [error, setError] = useState(null);
  const [copied, setCopied] = useState(false);
  const [freshFrom, setFreshFrom] = useState(Infinity);
  const [translating, setTranslating] = useState(null);
  const abortRef = useRef(null);
  const bodyRef = useRef(null);
  const stickRef = useRef(true);
  const width = useElementWidth(bodyRef);
  const fontSize = paperFont(width, 1, 15);

  const working = status === "working";
  const elements = (result && result.elements) || [];
  const hasOutput = elements.length > 0;
  const outLang = langInfo((result && result.language) || lang);
  const titlePage = useMemo(() => ({ title: (result && result.title) || title.trim() || "Untitled Screenplay" }), [result, title]);
  const layoutStats = useMemo(() => (hasOutput ? layoutScreenplay(elements, outLang, { paper: settings.export.paper }) : null),
                              [elements, outLang, hasOutput, settings.export.paper]);

  // Persist the draft so a refresh never loses work.
  useEffect(() => {
    const t = setTimeout(() => store.set("converter", { story, title, language: lang, result: working ? null : result }), 400);
    return () => clearTimeout(t);
  }, [story, title, lang, result, working]);

  // Open an item from history.
  useEffect(() => {
    if (!loadRequest) return;
    const h = loadRequest.item;
    setStory(h.story || ""); setTitle(h.title || ""); setLang(h.language || "English");
    setResult({ elements: h.elements, language: h.language, title: h.title, stats: h.stats, engine: h.engine, story: h.story });
    setStatus("done"); setError(null); setWarnings([]); setFreshFrom(Infinity);
  }, [loadRequest]);

  // Keep the newest line in view while streaming, unless the reader scrolled away.
  useEffect(() => {
    const box = bodyRef.current;
    if (!working || !stickRef.current || !box) return;
    const lines = box.querySelectorAll(".pg-el");
    const last = lines[lines.length - 1];
    if (!last) return;
    const top = last.getBoundingClientRect().bottom - box.getBoundingClientRect().top + box.scrollTop;
    const want = Math.max(0, top - box.clientHeight * 0.62);
    if (want > box.scrollTop) { box.scrollTop = want; lastAutoScroll.current = box.scrollTop; }
  }, [elements.length, partial, working]);

  const lastAutoScroll = useRef(0);
  const onScroll = () => {
    const el = bodyRef.current;
    if (!el || !working) return;
    // the reader scrolled up by hand: stop following until the next run
    if (el.scrollTop < lastAutoScroll.current - 40) stickRef.current = false;
  };

  const runStream = async (path, body, { onElement, translatingTo }) => {
    const controller = new AbortController();
    abortRef.current = controller;
    setStatus("working"); setActivity("working"); setError(null); setWarnings([]); setPartial(null);
    setProgress(null); setTranslating(translatingTo || null); stickRef.current = true; lastAutoScroll.current = 0;
    if (bodyRef.current) bodyRef.current.scrollTop = 0;
    let done = null;
    try {
      await api.stream(path, body, (ev) => {
        if (ev.type === "start") setProgress({ part: 0, parts: ev.parts, engine: ev.engine });
        else if (ev.type === "progress") setProgress((p) => ({ ...(p || {}), part: ev.part, parts: ev.parts, wait: null, queued: null }));
        else if (ev.type === "wait") setProgress((p) => ({ ...(p || {}), wait: ev.message }));
        else if (ev.type === "queued") setProgress((p) => ({ ...(p || {}), queued: ev.message }));
        else if (ev.type === "partial") setPartial(ev.element);
        else if (ev.type === "element") { setPartial(null); onElement(ev); }
        else if (ev.type === "warning") setWarnings((w) => [...w, ev.message]);
        else if (ev.type === "done") done = ev;
      }, controller.signal);
      return { ok: true, done };
    } catch (e) {
      if (e && e.name === "AbortError") return { ok: false, aborted: true };
      return { ok: false, error: { message: e.message, hint: e.hint, code: e.code } };
    } finally {
      abortRef.current = null; setPartial(null); setProgress(null); setTranslating(null);
    }
  };

  const convert = async () => {
    const text = story.trim();
    if (text.length < minChars) {
      setStatus("error");
      setError({ message: `Please paste a longer story — at least ${minChars} characters. (Currently ${text.length}.)` });
      return;
    }
    if (text.length > maxChars) {
      setStatus("error");
      setError({ message: `That's ${text.length.toLocaleString()} characters; the limit is ${maxChars.toLocaleString()}.`, hint: "Convert it a chapter at a time." });
      return;
    }
    const els = [];
    const base = { elements: [], language: lang, title: title.trim(), stats: null, engine: null, story: text };
    setResult(base); setFreshFrom(0);
    const outcome = await runStream("/api/convert", {
      story: text, language: lang, heading_style: settings.headingStyle, creativity: settings.creativity,
      title: title.trim(), engine: enginePayload(settings),
    }, { onElement: (ev) => { els.push(ev.element); setResult((r) => ({ ...r, elements: els.slice() })); } });
    if (outcome.ok) {
      const final = { ...base, elements: els, stats: outcome.done, engine: outcome.done && outcome.done.engine };
      setResult(final); setStatus("done"); setActivity("done");
      onHistory({ id: uid(), createdAt: Date.now(), title: title.trim(), language: lang, story: text, elements: els,
                  stats: outcome.done, engine: outcome.done && outcome.done.engine });
      toast(`Screenplay ready · ${outcome.done ? outcome.done.pages.toFixed(1) : "?"} pages · ${outcome.done ? outcome.done.runtime : ""}`);
    } else if (outcome.aborted) {
      setResult({ ...base, elements: els });
      setStatus(els.length ? "done" : "ready"); setActivity("ready");
      toast(els.length ? "Stopped. Kept what was written so far." : "Stopped.");
    } else {
      setResult({ ...base, elements: els });
      setError(outcome.error); setStatus(els.length ? "done" : "error");
      const setup = ENGINE_SETUP_CODES.has(outcome.error.code);
      setActivity(setup ? "ready" : "error");
      if (setup) onEnginesChanged();
    }
  };

  const translate = async (target) => {
    if (!hasOutput) return;
    const source = elements.map((e) => ({ type: e.type, text: e.text }));
    const out = source.map((e) => ({ ...e }));
    setFreshFrom(Infinity);
    const outcome = await runStream("/api/translate", {
      elements: source, target_language: target, heading_style: settings.headingStyle, engine: enginePayload(settings),
    }, { translatingTo: target, onElement: (ev) => { out[ev.index] = ev.element; setResult((r) => ({ ...r, elements: out.slice() })); } });
    if (outcome.ok) {
      const base = result || {};
      const final = { ...base, elements: out, language: target, title: base.title };
      setResult(final); setLang(target); setStatus("done"); setActivity("done");
      onHistory({ id: uid(), createdAt: Date.now(), title: (base.title || "Untitled") + ` (${target})`, language: target,
                  story: base.story || story, elements: out, stats: null, engine: outcome.done && outcome.done.engine });
      toast(`Translated into ${target}`);
    } else if (outcome.aborted) {
      setResult((r) => ({ ...r, elements: source })); setStatus("done"); setActivity("ready"); toast("Translation stopped");
    } else {
      setResult((r) => ({ ...r, elements: source })); setStatus("done"); setActivity("error");
      setError(outcome.error);
    }
  };

  const stop = () => { if (abortRef.current) abortRef.current.abort(); };

  const clearAll = () => {
    setStory(""); setTitle(""); setResult(null); setStatus("ready"); setError(null); setWarnings([]);
    setCopied(false); setActivity("ready");
  };

  const doCopy = async () => {
    const ok = await copyText(elementsToText(elements, titlePage, outLang));
    if (ok) { setCopied(true); setTimeout(() => setCopied(false), 1800); toast("Screenplay copied to clipboard"); }
    else toast("Couldn't copy. Try a download instead.", { kind: "error" });
  };

  const doExport = async (fmt) => {
    try {
      const name = await exportScreenplay({ elements, titlePage, language: outLang.code }, fmt, settings);
      toast(`Downloaded ${name}`);
    } catch (e) { toast(e.message, { kind: "error" }); }
  };

  // Ctrl/Cmd + Enter converts (only while this tab is showing)
  const convertRef = useLatest(convert);
  useEffect(() => {
    if (!active) return undefined;
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !working) { e.preventDefault(); convertRef.current(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, working]);

  const chars = story.length;
  const ccClass = chars > maxChars ? "charcount over" : chars > maxChars * 0.85 ? "charcount warn" : "charcount";
  const needsEngine = !working && !hasOutput && engineStatus && !engineStatus.selected && engineStatus.error
    && ENGINE_SETUP_CODES.has(engineStatus.error.code);
  const pages = layoutStats ? layoutStats.pageCount : 0;

  let body;
  if (working && !hasOutput && !partial) {
    body = (
      <>
        <div className="loading">
          <div className="loader-ring">
            <svg width="54" height="54" viewBox="0 0 54 54" fill="none">
              <circle cx="27" cy="27" r="23" stroke="var(--border)" strokeWidth="3" />
              <circle cx="27" cy="27" r="23" stroke="var(--acc)" strokeWidth="3" strokeLinecap="round" strokeDasharray="40 120" />
            </svg>
          </div>
          <div>
            <div className="load-stage">{(progress && (progress.queued || progress.wait)) || "Reading the story…"}</div>
            <div className="load-sub" style={{ marginTop: 6 }}>{progress && progress.engine ? `${progress.engine.label} is writing your screenplay` : "B.H.A.I is writing your screenplay"}</div>
            {progress && progress.engine && progress.engine.local && <div className="load-sub" style={{ marginTop: 4 }}>The first run loads the model into memory; it gets faster after that.</div>}
          </div>
          <div className="load-bar"><span></span></div>
        </div>
      </>
    );
  } else if (hasOutput || (working && partial)) {
    body = (
      <>
        {error && <div className="notice" role="alert"><b>{error.message}</b>{error.hint ? ` ${error.hint}` : ""}</div>}
        {!working && warnings.map((w, i) => <div key={i} className="notice">{w}</div>)}
        <ScreenplayPages elements={elements} lang={outLang} partial={working ? partial : null}
                         opts={settings.export} fontSize={fontSize} freshFrom={freshFrom}
                         titlePage={titlePage} showTitle={false} />
      </>
    );
  } else if (status === "error" && error) {
    body = ENGINE_SETUP_CODES.has(error.code) ? (
      <EngineOnboarding status={engineStatus} onOpenSettings={onOpenSettings} onPullDone={onEnginesChanged} />
    ) : (
      <ErrorCard error={error} actions={<button className="btn btn-ghost btn-sm" onClick={convert} type="button"><Icon.Refresh /> Try again</button>} />
    );
  } else if (needsEngine) {
    body = <EngineOnboarding status={engineStatus} onOpenSettings={onOpenSettings} onPullDone={onEnginesChanged} />;
  } else {
    body = (
      <div className="empty">
        <div className="empty-mark"><Icon.Pages s={66} /></div>
        <h3>Your screenplay will appear here</h3>
        <p>Paste a story, choose a language, and hit <kbd>Convert</kbd>. We'll typeset it with industry-standard scene headings, action, and dialogue.</p>
        {!story.trim() && <button className="link-btn" onClick={() => setStory(SAMPLE_STORY)} type="button">Try the sample story</button>}
      </div>
    );
  }

  return (
    <div className="workspace">
      {/* INPUT */}
      <section className="panel" data-screen-label="Story input">
        <div className="panel-head">
          <span className="panel-icon"><Icon.Book s={16} /></span>
          <span className="panel-eyebrow">STORY</span>
          <span className="panel-head-spacer"></span>
          <span className={ccClass}><b>{chars.toLocaleString()}</b> / {maxChars.toLocaleString()}</span>
        </div>
        <div className="input-body">
          <input className="title-input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title (optional)" disabled={working} spellCheck={false} />
          <textarea className="story-area" value={story} maxLength={maxChars + 2000} onChange={(e) => setStory(e.target.value)} disabled={working}
                    placeholder={"Paste your story or scene here…\n\nDescribe what happens, who speaks, where it takes place. B.H.A.I turns it into a properly formatted screenplay. Any language works."}
                    spellCheck={false} />
        </div>
        <div className="input-foot">
          <LanguageDropdown value={lang} onChange={setLang} disabled={working} />
          <div className="foot-actions">
            {working ? (
              <button className="btn btn-stop btn-grow" onClick={stop} type="button"><Icon.Stop /> Stop</button>
            ) : (
              <button className="btn btn-primary btn-grow" onClick={convert} disabled={chars === 0} type="button" title="Ctrl + Enter">
                <Icon.Convert s={17} /> Convert to Screenplay
              </button>
            )}
            <button className="btn btn-ghost" onClick={clearAll} disabled={working} title="Clear story" type="button">
              <Icon.Clear s={16} /> Clear
            </button>
          </div>
        </div>
      </section>

      {/* OUTPUT */}
      <section className="panel" data-screen-label="Screenplay output">
        <div className="panel-head">
          <span className="panel-icon"><Icon.Film s={16} /></span>
          <span className="panel-eyebrow">SCREENPLAY</span>
          <span className="panel-head-spacer"></span>
          {working && <StreamStatus progress={progress} count={elements.length} translating={translating} />}
          {hasOutput && !working && (
            <span className="format-badge">{outLang.code.toUpperCase()} · {pages.toFixed(1)} PAGES · ≈{runtimeLabel(pages)} · {elements.length} BLOCKS</span>
          )}
        </div>
        <div className="output-body" ref={bodyRef} onScroll={onScroll} style={{ flexDirection: "column", alignItems: "center" }}>
          {body}
        </div>
        <div className="output-foot">
          <span className="foot-label">EXPORT</span>
          <button className={"chip" + (copied ? " copied" : "")} onClick={doCopy} disabled={!hasOutput || working} type="button">
            {copied ? <><Icon.Check s={14} /> Copied</> : <><Icon.Copy s={15} /> Copy</>}
          </button>
          {EXPORTS.map(([fmt, label]) => (
            <button key={fmt} className="chip" onClick={() => doExport(fmt)} disabled={!hasOutput || working} type="button">{label}</button>
          ))}
          <span className="foot-spacer"></span>
          <Menu placement="up" align="right" disabled={!hasOutput || working} trigger={({ toggle, disabled }) => (
            <button className="chip" onClick={toggle} disabled={disabled} type="button" title="Translate the screenplay"><Icon.Globe /> Translate</button>
          )}>
            <div className="menu-label">TRANSLATE THE SCREENPLAY INTO</div>
            {languages().filter((l) => l.code !== outLang.code).map((l) => (
              <MenuItem key={l.code} onClick={() => translate(l.code)} sub={l.native}>{l.code}</MenuItem>
            ))}
          </Menu>
          <button className="chip chip-acc" onClick={() => onOpenInWriter({ title: titlePage.title, elements, language: outLang.code })}
                  disabled={!hasOutput || working} type="button" title="Open in the Writer to edit"><Icon.Pen s={14} /> Edit in Writer</button>
        </div>
      </section>
    </div>
  );
}
