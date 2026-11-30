/* B.H.A.I — app shell: top bar, tabs, engine status, settings, history. */

const ACTIVITY_LABELS = {
  convert: { ready: "Ready", working: "Converting…", done: "Done", error: "Error" },
  write: { ready: "Ready", working: "AI writing…", done: "Done", error: "Error" },
};

function EnginePill({ status, onClick }) {
  let state = "off", label = "Checking engine…";
  if (status && status.selected) {
    state = status.selected.local ? "ok" : "cloud";
    const provider = { ollama: "Ollama", gemini: "Gemini", groq: "Groq" }[status.selected.provider] || status.selected.provider;
    label = `${provider} · ${status.selected.model}`;
  } else if (status && status.error) {
    label = status.error.code === "offline" ? "Server offline" : "No AI engine · set up";
  }
  return (
    <button className="engine-pill" data-s={state} onClick={onClick} title={status && status.error ? status.error.message : "AI engine settings"} type="button">
      <span className="dot"></span><span className="lbl">{label}</span>
    </button>
  );
}

function App() {
  const [ready, setReady] = useState(false);
  const [settings, setSettingsState] = useState(loadSettings);
  const settingsRef = useLatest(settings);
  const [tab, setTabState] = useState(() => (location.hash === "#write" ? "write" : "convert"));
  const [engineStatus, setEngineStatus] = useState(null);
  const [activity, setActivityMap] = useState({ convert: "ready", write: "ready" });
  const [toast, setToast] = useState(null);
  const toastTimer = useRef(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState("engine");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [history, setHistory] = useState(() => historyStore.list());
  const [writerRequest, setWriterRequest] = useState(null);
  const [converterLoad, setConverterLoad] = useState(null);
  const [scriptCount, setScriptCount] = useState(() => scriptsStore.list().length);

  useEffect(() => {
    api.get("/api/config").then((c) => { APP_CONFIG = c; }).catch(() => {}).finally(() => setReady(true));
  }, []);

  const showToast = useCallback((msg, opts = {}) => {
    setToast({ msg, kind: opts.kind || "ok" });
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), opts.kind === "error" ? 5200 : 2600);
  }, []);

  const update = useCallback((fn) => {
    setSettingsState((s) => {
      const next = typeof fn === "function" ? fn(s) : fn;
      store.set("settings", next);
      return next;
    });
  }, []);

  const refreshEngines = useCallback(async () => {
    try {
      setEngineStatus(await api.post("/api/engines/status", { engine: enginePayload(settingsRef.current) }));
    } catch (e) {
      setEngineStatus({ error: { code: e.code, message: e.message, hint: e.hint } });
    }
  }, []);
  useEffect(() => {
    const t = setTimeout(refreshEngines, 300);
    return () => clearTimeout(t);
  }, [settings.engine, settings.keys, refreshEngines]);
  useEffect(() => {
    if (engineStatus && engineStatus.selected) return undefined;
    const id = setInterval(refreshEngines, 12000); // notice when Ollama starts
    return () => clearInterval(id);
  }, [engineStatus, refreshEngines]);

  const setTab = (t) => { setTabState(t); window.history.replaceState(null, "", t === "write" ? "#write" : "#convert"); };
  const setActivityFor = useCallback((view) => (a) => setActivityMap((m) => ({ ...m, [view]: a })), []);
  const setConvertActivity = useMemo(() => setActivityFor("convert"), [setActivityFor]);
  const setWriteActivity = useMemo(() => setActivityFor("write"), [setActivityFor]);

  const openSettings = useCallback((which) => { setSettingsTab(typeof which === "string" ? which : "engine"); setSettingsOpen(true); }, []);
  const openInWriter = useCallback((payload) => { setWriterRequest({ ...payload, nonce: uid() }); setTab("write"); setScriptCount(scriptsStore.list().length + 1); }, []);
  const addHistory = useCallback((entry) => setHistory(historyStore.add(entry)), []);

  // Global shortcuts: Alt+1 / Alt+2 switch tabs.
  useEffect(() => {
    const onKey = (e) => {
      if (e.altKey && !e.ctrlKey && !e.metaKey && (e.key === "1" || e.key === "2")) { e.preventDefault(); setTab(e.key === "1" ? "convert" : "write"); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  if (!ready) return <div className="boot">B.<b>H</b>.A.I · LOADING</div>;

  const act = activity[tab];
  return (
    <ToastContext.Provider value={showToast}>
      <div className="app">
        <header className="topbar">
          <div className="brand">
            <div className="logo"><Icon.Hex s={38} /></div>
            <div className="brand-text">
              <div className="brand-name">B.<b>H</b>.A.I</div>
              <div className="brand-sub">STORY → SCREENPLAY IN SECONDS</div>
            </div>
          </div>
          <nav className="tabs" role="tablist" aria-label="Mode">
            <button className="tab" role="tab" aria-selected={tab === "convert"} onClick={() => setTab("convert")} title="Alt+1" type="button"><Icon.Convert s={15} /> Converter</button>
            <button className="tab" role="tab" aria-selected={tab === "write"} onClick={() => setTab("write")} title="Alt+2" type="button"><Icon.Pen s={15} /> Writer</button>
          </nav>
          <div className="topbar-spacer"></div>
          <EnginePill status={engineStatus} onClick={() => openSettings("engine")} />
          <div className="status" data-s={act}>
            <span className="dot"></span>
            {ACTIVITY_LABELS[tab][act]}
          </div>
          <button className="icon-btn" onClick={() => setHistoryOpen(true)} title="Conversion history" aria-label="Conversion history" type="button">
            <Icon.History />{history.length > 0 && <span className="count">{history.length}</span>}
          </button>
          <button className="icon-btn" onClick={() => openSettings("engine")} title="Settings" aria-label="Settings" type="button"><Icon.Gear /></button>
        </header>

        <div className="view" hidden={tab !== "convert"}>
          <ConverterView active={tab === "convert"} settings={settings} engineStatus={engineStatus} onOpenSettings={openSettings}
                         onEnginesChanged={refreshEngines} onOpenInWriter={openInWriter} onHistory={addHistory}
                         setActivity={setConvertActivity} loadRequest={converterLoad} />
        </div>
        <div className="view" hidden={tab !== "write"}>
          <WriterView active={tab === "write"} settings={settings} engineStatus={engineStatus} onOpenSettings={openSettings}
                      setActivity={setWriteActivity} openRequest={writerRequest} />
        </div>

        <div className={"toast" + (toast ? " show" : "")} role="status" aria-live="polite"
             style={toast && toast.kind === "error" ? { borderColor: "oklch(0.68 0.18 22 / 0.5)" } : undefined}>
          {toast && toast.kind === "error" ? <span style={{ color: "var(--red)", display: "flex" }}><Icon.Alert s={15} /></span> : <Icon.Check s={15} />}
          {toast ? toast.msg : ""}
        </div>

        <SettingsModal open={settingsOpen} tab={settingsTab} setTab={setSettingsTab} onClose={() => setSettingsOpen(false)}
                       settings={settings} update={update} engineStatus={engineStatus} refreshEngines={refreshEngines}
                       counts={{ history: history.length, scripts: settingsOpen ? scriptsStore.list().length : scriptCount }}
                       onClearHistory={() => { setHistory(historyStore.clear()); showToast("History cleared"); }}
                       onClearScripts={() => { scriptsStore.clear(); setScriptCount(0); showToast("All scripts deleted. Reload to start fresh."); }}
                       onRestored={() => { setHistory(historyStore.list()); setScriptCount(scriptsStore.list().length); }} />
        <HistoryDrawer open={historyOpen} onClose={() => setHistoryOpen(false)} items={history}
                       onOpen={(h) => { setConverterLoad({ item: h, nonce: uid() }); setTab("convert"); setHistoryOpen(false); }}
                       onEdit={(h) => { openInWriter({ title: h.title || "Untitled Screenplay", elements: h.elements, language: h.language }); setHistoryOpen(false); }}
                       onDelete={(id) => setHistory(historyStore.remove(id))}
                       onClear={() => setHistory(historyStore.clear())} />
      </div>
    </ToastContext.Provider>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
