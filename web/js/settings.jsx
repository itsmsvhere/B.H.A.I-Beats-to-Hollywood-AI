/* B.H.A.I — Settings: AI engine, writing defaults, export options, data. */

function ConfirmButton({ children, onConfirm, className = "btn btn-ghost btn-sm" }) {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!armed) return undefined;
    const t = setTimeout(() => setArmed(false), 4000);
    return () => clearTimeout(t);
  }, [armed]);
  return (
    <button type="button" className={armed ? "btn btn-danger btn-sm" : className}
            onClick={() => { if (armed) { setArmed(false); onConfirm(); } else setArmed(true); }}>
      {armed ? "Click again to confirm" : children}
    </button>
  );
}

function fmtBytes(n) {
  if (!n) return "";
  const gb = n / 1e9;
  return gb >= 1 ? `${gb.toFixed(1)} GB` : `${Math.round(n / 1e6)} MB`;
}

function OllamaCard({ status, settings, update, refresh, active }) {
  const toast = useToast();
  const o = status && status.ollama;
  const [pulling, setPulling] = useState(null);
  const installed = (o && o.models ? o.models.filter((m) => m.chat !== false) : []);
  const installedNames = installed.map((m) => m.name);
  const recommended = (o && o.recommended) || [];
  const pull = async (name) => {
    setPulling({ name, status: "starting", completed: 0, total: 0 });
    try {
      await api.stream("/api/ollama/pull", { model: name }, (ev) => {
        if (ev.type === "progress") setPulling({ name, status: ev.status, completed: ev.completed || 0, total: ev.total || 0 });
      });
      toast(`${name} downloaded`);
      update((s) => ({ ...s, engine: { ...s.engine, models: { ...s.engine.models, ollama: name } } }));
      refresh();
    } catch (e) {
      toast(e.message, { kind: "error" });
    } finally {
      setPulling(null);
    }
  };
  return (
    <div className="engine-card" data-active={active}>
      <div className="engine-card-head">
        <div className="engine-logo"><Icon.Cpu /></div>
        <div className="ec-title">
          <b>Ollama · on this computer</b>
          <span>Free and private. Works offline once a model is downloaded.</span>
        </div>
        <button className="icon-btn" onClick={refresh} title="Check again" type="button"><Icon.Refresh /></button>
      </div>
      <div className="engine-card-body">
        <div className="status-line">
          <span className={cx("dot-s", o && o.available ? (installed.length ? "ok" : "warn") : "bad")}></span>
          {o && o.available
            ? `Running · version ${o.version}${installed.length ? ` · ${installed.length} model${installed.length > 1 ? "s" : ""}` : " · no models yet"}`
            : `Not detected at ${(o && o.url) || "http://127.0.0.1:11434"}`}
        </div>
        {!(o && o.available) && (
          <ol className="steps">
            <li>Download Ollama from <a className="link-btn" href="https://ollama.com/download" target="_blank" rel="noreferrer">ollama.com/download</a> and install it.</li>
            <li>Open the Ollama app. It runs quietly in the background.</li>
            <li>Click <b>Check again</b> above, then download the recommended model below.</li>
          </ol>
        )}
        {o && o.available && installed.length > 0 && (
          <div className="field">
            <label>Model</label>
            <select className="input mono" value={settings.engine.models.ollama || ""}
                    onChange={(e) => update((s) => ({ ...s, engine: { ...s.engine, models: { ...s.engine.models, ollama: e.target.value } } }))}>
              <option value="">Automatic ({o.default_model} if installed)</option>
              {installed.map((m) => <option key={m.name} value={m.name}>{m.name}{m.parameters ? ` · ${m.parameters}` : ""}{m.size ? ` · ${fmtBytes(m.size)}` : ""}</option>)}
            </select>
          </div>
        )}
        {o && o.available && (
          <div className="field">
            <label>Recommended models</label>
            <div className="model-list">
              {recommended.map((m) => {
                const have = installedNames.some((n) => n === m.name || n === m.name + ":latest");
                const busy = pulling && pulling.name === m.name;
                return (
                  <div className="model-row" key={m.name}>
                    <div className="mr-text">
                      <span className="mr-name">{m.name} <span style={{ color: "var(--faint)" }}>· {m.size}</span></span>
                      <span className="mr-note">{m.note}</span>
                      {busy && (
                        <div style={{ display: "flex", flexDirection: "column", gap: 5, marginTop: 4 }}>
                          <ProgressBar value={pulling.total ? pulling.completed / pulling.total : 0.02} />
                          <span className="status-line">{pulling.status}{pulling.total ? ` · ${Math.round(pulling.completed / pulling.total * 100)}%` : ""}</span>
                        </div>
                      )}
                    </div>
                    {have ? <span className="badge acc"><Icon.Check s={11} /> INSTALLED</span> : (
                      <button className="btn btn-ghost btn-sm" disabled={!!pulling} onClick={() => pull(m.name)} type="button"><Icon.Download /> {busy ? "Downloading…" : "Download"}</button>
                    )}
                  </div>
                );
              })}
            </div>
            <span className="help">Downloads are several gigabytes and only happen once. A GPU with 10 GB or more makes conversion fast; without one it still works, just slower.</span>
          </div>
        )}
      </div>
    </div>
  );
}

function CloudCard({ provider, settings, update, active, keyUrl }) {
  const toast = useToast();
  const name = provider === "gemini" ? "Google Gemini" : "Groq";
  const key = settings.keys[provider] || "";
  const [show, setShow] = useState(false);
  const [models, setModels] = useState(null);
  const [loading, setLoading] = useState(false);
  const [test, setTest] = useState(null);
  const loadModels = async () => {
    setLoading(true);
    try {
      const res = await api.post("/api/engines/models", { provider, api_key: key });
      setModels(res.models);
      if (!res.models.length) toast("No usable models were found for this key", { kind: "error" });
    } catch (e) { toast(e.message, { kind: "error" }); setModels(null); }
    finally { setLoading(false); }
  };
  const runTest = async () => {
    setTest({ busy: true });
    try {
      const engine = enginePayload(settings);
      const res = await api.post("/api/engines/test", { engine: { ...engine, provider } });
      setTest({ ok: true, text: `${res.engine.model} replied in ${res.seconds}s: “${res.reply}”` });
    } catch (e) { setTest({ ok: false, text: e.message + (e.hint ? " " + e.hint : "") }); }
  };
  return (
    <div className="engine-card" data-active={active}>
      <div className="engine-card-head">
        <div className="engine-logo cloud"><Icon.Cloud /></div>
        <div className="ec-title">
          <b>{name} · free API key</b>
          <span>Works on any computer with internet. Free tiers have daily limits.</span>
        </div>
      </div>
      <div className="engine-card-body">
        <div className="field">
          <label>API key</label>
          <div className="input-row">
            <input className="input mono" type={show ? "text" : "password"} value={key} placeholder={`Paste your ${name} key`}
                   autoComplete="off" spellCheck={false}
                   onChange={(e) => { const v = e.target.value; setModels(null); setTest(null); update((s) => ({ ...s, keys: { ...s.keys, [provider]: v } })); }} />
            <button className="btn btn-ghost btn-sm" type="button" onClick={() => setShow((v) => !v)}><Icon.Eye /></button>
          </div>
          <span className="help">
            <a className="link-btn" href={keyUrl} target="_blank" rel="noreferrer">Get a free key <Icon.External /></a>
            {" "}· Stored only in this browser and sent only to {name}.
          </span>
        </div>
        {key.trim() && (
          <div className="field">
            <label>Model</label>
            <div className="input-row">
              <select className="input mono" value={settings.engine.models[provider] || ""}
                      onChange={(e) => update((s) => ({ ...s, engine: { ...s.engine, models: { ...s.engine.models, [provider]: e.target.value } } }))}>
                <option value="">Automatic (best free model)</option>
                {(models || []).map((m) => <option key={m.name} value={m.name}>{m.name}</option>)}
                {settings.engine.models[provider] && !(models || []).some((m) => m.name === settings.engine.models[provider]) &&
                  <option value={settings.engine.models[provider]}>{settings.engine.models[provider]}</option>}
              </select>
              <button className="btn btn-ghost btn-sm" type="button" onClick={loadModels} disabled={loading}>{loading ? "Loading…" : "Load models"}</button>
              <button className="btn btn-ghost btn-sm" type="button" onClick={runTest} disabled={test && test.busy}>Test</button>
            </div>
            {test && !test.busy && <span className={cx("test-result", !test.ok && "bad")}>{test.text}</span>}
            {test && test.busy && <span className="test-result">Asking {name}…</span>}
          </div>
        )}
        <div className="note"><Icon.Info /><span>When {name} is used, the story or scene you send is processed by {name}. Free tiers may use data to improve their products; use Ollama for unpublished work you want to keep private.</span></div>
      </div>
    </div>
  );
}

function BackupField({ onRestored }) {
  const toast = useToast();
  const fileRef = useRef(null);
  const download = () => {
    const backup = makeBackup();
    const day = new Date().toISOString().slice(0, 10);
    downloadFile(new Blob([JSON.stringify(backup, null, 1)], { type: "application/json" }), `bhai-backup-${day}.json`);
    toast(`Backup saved · ${backup.scripts.length} script${backup.scripts.length === 1 ? "" : "s"}, ${backup.history.length} conversion${backup.history.length === 1 ? "" : "s"}`);
  };
  const restore = async (file) => {
    if (!file) return;
    try {
      let data;
      try { data = JSON.parse(await file.text()); } catch (e) { throw new Error("That file isn't a B.H.A.I backup."); }
      const r = restoreBackup(data);
      const parts = [`${r.scripts} script${r.scripts === 1 ? "" : "s"}`, `${r.history} conversion${r.history === 1 ? "" : "s"}`];
      const extra = r.skipped ? ` · ${r.skipped} already up to date` : "";
      toast(`Restored ${parts.join(" and ")}${extra}` + (r.failed ? ` · ${r.failed} couldn't be restored (browser storage full?)` : ""),
            r.failed ? { kind: "error" } : {});
      onRestored(r);
    } catch (e) {
      toast(e.message || "Couldn't read that backup", { kind: "error" });
    }
  };
  return (
    <div className="field">
      <label>Backup</label>
      <span className="help">Everything here lives in this browser at this address. Download a backup to keep your scripts safe, or to move them to another browser or computer. API keys are never included.</span>
      <div className="input-row" style={{ marginTop: 8 }}>
        <button type="button" className="btn btn-ghost btn-sm" onClick={download}><Icon.Download /> Download backup</button>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => fileRef.current && fileRef.current.click()}><Icon.Upload /> Restore from backup</button>
        <input ref={fileRef} type="file" accept=".json,application/json" hidden
               onChange={(e) => { restore(e.target.files[0]); e.target.value = ""; }} />
      </div>
    </div>
  );
}

function SettingsModal({ open, tab, setTab, onClose, settings, update, engineStatus, refreshEngines, counts, onClearHistory, onClearScripts, onRestored }) {
  const cfg = APP_CONFIG || {};
  const mode = settings.engine.mode;
  const selected = engineStatus && engineStatus.selected;
  const err = engineStatus && engineStatus.error;
  const lang = langInfo(settings.language);
  const words = headingWords(lang, settings.headingStyle);
  const sections = [
    { id: "engine", label: "AI engine", icon: <Icon.Cpu s={16} /> },
    { id: "writing", label: "Writing", icon: <Icon.Pen s={16} /> },
    { id: "export", label: "Export", icon: <Icon.Download s={16} /> },
    { id: "data", label: "Data & privacy", icon: <Icon.Lock s={16} /> },
  ];
  const setExport = (k, v) => update((s) => ({ ...s, export: { ...s.export, [k]: v } }));
  return (
    <Modal open={open} onClose={onClose} title="Settings" sub="B.H.A.I" size="wide">
      <div className="settings">
        <nav className="settings-nav">
          {sections.map((s) => (
            <button key={s.id} aria-selected={tab === s.id} onClick={() => setTab(s.id)} type="button">{s.icon}{s.label}</button>
          ))}
          <div style={{ flex: 1 }}></div>
          <span className="paper-meta" style={{ textAlign: "left", padding: "0 12px" }}>v{cfg.version || "1.0.0"}</span>
        </nav>
        <div className="settings-pane">
          {tab === "engine" && (
            <>
              <div className="field">
                <label>Which engine converts and assists</label>
                <Segmented value={mode} onChange={(v) => update((s) => ({ ...s, engine: { ...s.engine, mode: v } }))}
                           options={[{ value: "auto", label: "Automatic" }, { value: "ollama", label: "Ollama" },
                                     { value: "gemini", label: "Gemini" }, { value: "groq", label: "Groq" }]} />
                <span className="help">
                  {mode === "auto" ? "Uses Ollama when it's running with a model, otherwise your Gemini or Groq key." :
                   mode === "ollama" ? "Always uses the local model. Nothing leaves this computer." :
                   `Always uses ${mode === "gemini" ? "Google Gemini" : "Groq"} with your key.`}
                </span>
              </div>
              <div className="status-line" style={{ fontSize: 12 }}>
                <span className={cx("dot-s", selected ? "ok" : "warn")}></span>
                {selected ? `Ready: ${selected.label}` : err ? err.message : "Checking…"}
              </div>
              <OllamaCard status={engineStatus} settings={settings} update={update} refresh={refreshEngines}
                          active={selected && selected.provider === "ollama"} />
              <CloudCard provider="gemini" settings={settings} update={update} keyUrl={(cfg.key_urls || {}).gemini || "https://aistudio.google.com/apikey"}
                         active={selected && selected.provider === "gemini"} />
              <CloudCard provider="groq" settings={settings} update={update} keyUrl={(cfg.key_urls || {}).groq || "https://console.groq.com/keys"}
                         active={selected && selected.provider === "groq"} />
            </>
          )}
          {tab === "writing" && (
            <>
              <div className="field">
                <label>Default screenplay language</label>
                <div style={{ maxWidth: 320 }}><LanguageDropdown value={settings.language} placement="down" onChange={(v) => update((s) => ({ ...s, language: v }))} /></div>
              </div>
              <div className="field">
                <label>Scene headings</label>
                <Segmented value={settings.headingStyle} onChange={(v) => update((s) => ({ ...s, headingStyle: v }))}
                           options={[{ value: "auto", label: "Language default" }, { value: "native", label: "Fully in the language" },
                                     { value: "english", label: "English INT./EXT." }]} />
                <span className="help">
                  For {lang.code}, headings will look like <span className="code">{words.ext} {lang.code === "English" ? "RAILWAY PLATFORM" : "…"} - {words.times[1]}</span>.
                  Many Indian-language scripts keep INT./EXT. and DAY/NIGHT in English; Final Draft and Scrite recognise those everywhere.
                </span>
              </div>
              <div className="field">
                <label>Adaptation style</label>
                <input className="range" type="range" min="0" max="1" step="0.05" value={settings.creativity}
                       onChange={(e) => update((s) => ({ ...s, creativity: parseFloat(e.target.value) }))} />
                <div className="range-labels"><span>FAITHFUL TO THE PROSE</span><span>FREER, MORE INVENTIVE</span></div>
              </div>
            </>
          )}
          {tab === "export" && (
            <>
              <Switch checked={settings.export.title_page} onChange={(v) => setExport("title_page", v)}
                      title="Title page" sub="Add a title page (title, author, contact, draft date) to PDF, Word and Final Draft files." />
              <Switch checked={settings.export.scene_numbers} onChange={(v) => setExport("scene_numbers", v)}
                      title="Scene numbers" sub="Number scenes in both margins, as in a shooting script." />
              <Switch checked={settings.export.bold_headings} onChange={(v) => setExport("bold_headings", v)}
                      title="Bold scene headings" sub="Common in modern spec scripts. Turn off for the classic look." />
              <div className="field">
                <label>Paper size</label>
                <Segmented value={settings.export.paper} onChange={(v) => setExport("paper", v)}
                           options={[{ value: "letter", label: "US Letter" }, { value: "a4", label: "A4" }]} />
                <span className="help">US Letter is the industry standard; A4 suits printing in India and Europe.</span>
              </div>
              <div className="note"><Icon.Info /><span>PDFs use Courier Prime with bundled Tamil, Devanagari, Japanese, Korean and Chinese fonts, so they look the same on every computer. Word files use Courier New, which every computer has.</span></div>
            </>
          )}
          {tab === "data" && (
            <>
              <div className="note"><Icon.Lock /><span>Your stories, scripts, history and keys are stored only in this browser on this computer. B.H.A.I has no accounts and no cloud. With Ollama, nothing leaves your machine at all.</span></div>
              <BackupField onRestored={onRestored} />
              <div className="field">
                <label>Conversion history</label>
                <div className="input-row">
                  <span className="help" style={{ flex: 1 }}>{counts.history} saved conversion{counts.history === 1 ? "" : "s"}</span>
                  <ConfirmButton onConfirm={onClearHistory}><Icon.Trash /> Clear history</ConfirmButton>
                </div>
              </div>
              <div className="field">
                <label>Scripts in the Writer</label>
                <div className="input-row">
                  <span className="help" style={{ flex: 1 }}>{counts.scripts} script{counts.scripts === 1 ? "" : "s"}. Export anything you want to keep before deleting.</span>
                  <ConfirmButton onConfirm={onClearScripts}><Icon.Trash /> Delete all scripts</ConfirmButton>
                </div>
              </div>
              <div className="field">
                <label>API keys</label>
                <div className="input-row">
                  <span className="help" style={{ flex: 1 }}>{((n) => n === 0 ? "No keys saved" : n === 1 ? "1 key saved in this browser" : `${n} keys saved in this browser`)(["gemini", "groq"].filter((k) => settings.keys[k]).length)}</span>
                  <ConfirmButton onConfirm={() => update((s) => ({ ...s, keys: { gemini: "", groq: "" } }))}><Icon.Key /> Forget keys</ConfirmButton>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </Modal>
  );
}
