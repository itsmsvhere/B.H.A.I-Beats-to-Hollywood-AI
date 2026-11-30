/* B.H.A.I — shared UI components. */

const ToastContext = React.createContext(() => {});
function useToast() { return React.useContext(ToastContext); }

function useOutsideClose(ref, open, onClose) {
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) onClose(); };
    const esc = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open, onClose, ref]);
}

/* Language picker (the original design's dropdown, generalised). */
function LanguageDropdown({ value, onChange, disabled, placement = "up" }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const list = languages();
  const cur = langInfo(value);
  const close = useCallback(() => setOpen(false), []);
  useOutsideClose(ref, open, close);
  return (
    <div className="dd" data-open={open} ref={ref}>
      <button className="dd-trigger" onClick={() => !disabled && setOpen((o) => !o)} disabled={disabled} type="button"
              aria-haspopup="listbox" aria-expanded={open}>
        <span className="lang-label">
          <span>{cur.code}</span>
          <span className="lang-native">{cur.native}</span>
        </span>
        <span className="chev"><Icon.Chev s={15} /></span>
      </button>
      {open && (
        <div className="dd-menu" role="listbox" style={placement === "down" ? { top: "calc(100% + 8px)", bottom: "auto" } : undefined}>
          {list.map((l) => (
            <div key={l.code} className="dd-opt" data-sel={l.code === cur.code} role="option" aria-selected={l.code === cur.code}
                 onClick={() => { onChange(l.code); setOpen(false); }}>
              <span className="o-label">{l.code}</span>
              <span className="o-native">{l.native}</span>
              {l.code === cur.code && <span style={{ color: "var(--acc)", display: "flex" }}><Icon.Check s={14} /></span>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/* Popover menu attached to a trigger. */
function Menu({ trigger, children, placement = "up", align = "left", disabled }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const close = useCallback(() => setOpen(false), []);
  useOutsideClose(ref, open, close);
  return (
    <div className="menu-wrap" ref={ref}>
      {trigger({ open, toggle: () => !disabled && setOpen((o) => !o), disabled })}
      {open && (
        <div className={cx("menu", placement, align)} role="menu" onClick={(e) => { if (e.target.closest(".menu-item")) setOpen(false); }}>
          {typeof children === "function" ? children(close) : children}
        </div>
      )}
    </div>
  );
}
function MenuItem({ icon, children, sub, onClick, danger, disabled }) {
  return (
    <button className={cx("menu-item", danger && "danger")} role="menuitem" onClick={onClick} disabled={disabled} type="button">
      {icon}{children}{sub && <span className="mi-sub">{sub}</span>}
    </button>
  );
}

function Modal({ open, title, sub, onClose, children, footer, size }) {
  useEffect(() => {
    if (!open) return undefined;
    const esc = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className={cx("modal", size)} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <div style={{ display: "flex", flexDirection: "column", gap: 4, flex: 1 }}>
            {sub && <span className="sub">{sub}</span>}
            <h2>{title}</h2>
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close" type="button"><Icon.X /></button>
        </div>
        {children}
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

function Drawer({ open, title, sub, onClose, children, actions }) {
  useEffect(() => {
    if (!open) return undefined;
    const esc = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <>
      <div className="drawer-overlay" onClick={onClose}></div>
      <aside className="drawer" role="dialog" aria-label={title}>
        <div className="modal-head">
          <div style={{ display: "flex", flexDirection: "column", gap: 4, flex: 1 }}>
            {sub && <span className="sub">{sub}</span>}
            <h2>{title}</h2>
          </div>
          {actions}
          <button className="icon-btn" onClick={onClose} aria-label="Close" type="button"><Icon.X /></button>
        </div>
        {children}
      </aside>
    </>
  );
}

function Switch({ checked, onChange, title, sub }) {
  return (
    <label className="switch">
      <input type="checkbox" checked={!!checked} onChange={(e) => onChange(e.target.checked)} />
      <span className="track"></span>
      <span className="s-text"><span className="s-title">{title}</span>{sub && <span className="s-sub">{sub}</span>}</span>
    </label>
  );
}

function Segmented({ value, options, onChange }) {
  return (
    <div className="seg" role="group">
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={value === o.value} onClick={() => onChange(o.value)} title={o.title}>
          {o.icon}{o.label}
        </button>
      ))}
    </div>
  );
}

function ProgressBar({ value }) {
  return <div className="progress"><span style={{ width: `${clamp(value * 100, 0, 100)}%` }}></span></div>;
}

/* An error with a plain-language hint and optional actions. */
function ErrorCard({ error, actions }) {
  return (
    <div className="errbar" role="alert">
      <div className="eb-top">
        <Icon.Alert s={22} />
        <div>
          <div className="eb-msg">{error.message}</div>
          {error.hint && <div className="eb-hint">{error.hint}</div>}
        </div>
      </div>
      {actions && <div className="eb-actions">{actions}</div>}
    </div>
  );
}

/* ── Screenplay pages (read-only, paginated like the PDF) ─────────── */
function groupRows(rows, joiner) {
  const groups = [];
  rows.forEach((r, k) => {
    if (r === null) { groups.push({ blank: true, key: "b" + k }); return; }
    const last = groups[groups.length - 1];
    if (last && !last.blank && last.index === r.index && last.kind === r.kind && r.kind !== "more" && r.kind !== "contd") {
      last.text += joiner + r.text;
    } else {
      groups.push({ key: `${r.index}-${r.kind}-${k}`, index: r.index, kind: r.kind, text: r.text, bold: r.bold, scene: r.scene });
    }
  });
  return groups;
}

function TitlePageSheet({ titlePage, tall, fontSize, paper }) {
  const tp = titlePage || {};
  return (
    <div className={cx("pg", "pg-title-page", tall && "tall", paper === "a4" && "a4")} style={{ "--paper-font": fontSize + "px" }}>
      <div className="tp-title">{upperIfCased(tp.title || "Untitled Screenplay")}</div>
      {(tp.author || "").trim() && (
        <>
          <div className="pg-blank"></div><div className="pg-blank"></div>
          <div className="tp-line">{tp.credit || "Written by"}</div>
          <div className="pg-blank"></div>
          <div className="tp-line">{tp.author}</div>
        </>
      )}
      {(tp.source || "").trim() && (<><div className="pg-blank"></div><div className="tp-line" style={{ whiteSpace: "pre-line" }}>{tp.source}</div></>)}
      <div className="tp-bottom">
        <div className="tp-contact">{tp.contact || ""}</div>
        <div>{tp.draft_date || ""}</div>
      </div>
    </div>
  );
}

function ScreenplayPages({ elements, lang, titlePage, showTitle, partial, opts, fontSize, freshFrom = Infinity, onPages }) {
  const sceneNumbers = !!(opts && opts.scene_numbers);
  const boldHeadings = !(opts && opts.bold_headings === false);
  const paper = (opts && opts.paper) || "letter";
  const layout = useMemo(() => layoutScreenplay(elements, lang, { sceneNumbers, boldHeadings, paper }),
                         [elements, lang, sceneNumbers, boldHeadings, paper]);
  useEffect(() => { if (onPages) onPages(layout.pageCount); }, [layout.pageCount, onPages]);
  const joiner = lang.wrap === "char" ? "" : " ";
  const pages = layout.pages.length ? layout.pages : [{ number: 1, rows: [] }];
  const style = { "--paper-font": fontSize + "px" };
  return (
    <div className="paper-stack">
      {showTitle && titlePage && (titlePage.title || "").trim() && <TitlePageSheet titlePage={titlePage} lang={lang} tall={layout.tall} fontSize={fontSize} paper={paper} />}
      {pages.map((p, pi) => (
        <div key={p.number} className={cx("pg", layout.tall && "tall", paper === "a4" && "a4")} style={style}>
          {p.number > 1 && <div className="pg-num">{p.number}.</div>}
          {groupRows(p.rows, joiner).map((g) => g.blank ? <div key={g.key} className="pg-blank"></div> : (
            <div key={g.key} className={cx("pg-el", "k-" + g.kind, g.bold && "bold", g.index >= freshFrom && "pg-fresh")}>
              {g.scene && <span className="pg-scene l">{g.scene}</span>}
              {g.text}
              {g.scene && <span className="pg-scene r">{g.scene}</span>}
            </div>
          ))}
          {pi === pages.length - 1 && partial && partial.text && (
            <>
              {(GEOMETRY[partial.type] || GEOMETRY.action).before > 0 && p.rows.length > 0 && <div className="pg-blank"></div>}
              <div className={cx("pg-el", "k-" + partial.type, "pg-partial", partial.type === "heading" && boldHeadings && "bold")}>
                {GEOMETRY[partial.type] && GEOMETRY[partial.type].upper ? upperIfCased(partial.text) : partial.text}
              </div>
            </>
          )}
        </div>
      ))}
    </div>
  );
}

/* Compact preview for AI suggestions. */
function MiniPaper({ elements, partial }) {
  const ref = useRef(null);
  useEffect(() => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight; }, [elements.length, partial && partial.text]);
  return (
    <div className="mini-paper" ref={ref}>
      {elements.map((e, i) => <div key={i} className={cx("mp-el", "mp-" + e.type)}>{e.text}</div>)}
      {partial && partial.text && <div className={cx("mp-el", "mp-" + partial.type, "pg-partial")}>{partial.text}</div>}
      {!elements.length && !(partial && partial.text) && <div className="mp-el" style={{ color: "oklch(0.6 0.01 60)" }}>Writing…</div>}
    </div>
  );
}

/* Shown when no AI engine is connected yet. */
function EngineOnboarding({ status, onOpenSettings, onPullDone }) {
  const toast = useToast();
  const [pull, setPull] = useState(null);
  const ollama = status && status.ollama;
  const recommended = (ollama && ollama.recommended && ollama.recommended[0]) || { name: "gemma4:12b", size: "7.6 GB" };
  const running = ollama && ollama.available;
  const doPull = async () => {
    setPull({ status: "starting", completed: 0, total: 0 });
    try {
      await api.stream("/api/ollama/pull", { model: recommended.name }, (ev) => {
        if (ev.type === "progress") setPull({ status: ev.status, completed: ev.completed || 0, total: ev.total || 0 });
      });
      setPull(null);
      toast(`${recommended.name} is ready`);
      onPullDone && onPullDone();
    } catch (e) {
      setPull(null);
      toast(e.message, { kind: "error" });
    }
  };
  return (
    <div className="onboard">
      <div style={{ display: "grid", placeItems: "center", color: "var(--ghost)" }}><Icon.Pages s={58} /></div>
      <h3>Connect a free AI engine to start converting</h3>
      <p>The Writer, preview and exports already work. Converting a story needs a model: run one on this computer, or use a free cloud key.</p>
      <div className="onboard-opt">
        <div className="engine-logo"><Icon.Cpu /></div>
        <div className="oo-body">
          <b>Ollama · free, private, offline</b>
          {running ? (
            <span>Ollama is running. Download the recommended model ({recommended.name}, {recommended.size}) once and you're set.</span>
          ) : (
            <span>Install Ollama from <b>ollama.com</b> and open it. Your stories never leave this computer.</span>
          )}
          {pull && (
            <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 4 }}>
              <ProgressBar value={pull.total ? pull.completed / pull.total : 0.02} />
              <span className="status-line">{pull.status}{pull.total ? ` · ${Math.round((pull.completed / pull.total) * 100)}%` : ""}</span>
            </div>
          )}
          <div className="oo-actions">
            {running && !pull && <button className="btn btn-primary btn-sm" onClick={doPull} type="button"><Icon.Download /> Download {recommended.name}</button>}
            <button className="btn btn-ghost btn-sm" onClick={() => onOpenSettings("engine")} type="button">Ollama settings</button>
          </div>
        </div>
      </div>
      <div className="onboard-opt">
        <div className="engine-logo cloud"><Icon.Cloud /></div>
        <div className="oo-body">
          <b>Gemini or Groq · free key, any computer</b>
          <span>Paste a free API key from Google AI Studio or Groq. Your story is sent to that service to be converted.</span>
          <div className="oo-actions">
            <button className="btn btn-ghost btn-sm" onClick={() => onOpenSettings("engine")} type="button"><Icon.Key /> Add a free key</button>
          </div>
        </div>
      </div>
    </div>
  );
}
