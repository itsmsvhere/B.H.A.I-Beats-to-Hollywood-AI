/* B.H.A.I — conversion history, kept in this browser. */

function HistoryDrawer({ open, onClose, items, onOpen, onEdit, onDelete, onClear }) {
  return (
    <Drawer open={open} onClose={onClose} title="Conversion history" sub={`${items.length} SAVED IN THIS BROWSER`}
            actions={items.length ? <ConfirmButton onConfirm={onClear}><Icon.Trash /> Clear</ConfirmButton> : null}>
      <div className="history-list">
        {!items.length && (
          <div className="empty-small">
            <Icon.History s={30} /><br /><br />
            Every screenplay you convert is saved here automatically, so you can reopen, edit or export it later.
          </div>
        )}
        {items.map((h) => (
          <div className="history-item" key={h.id}>
            <div className="hi-top">
              <div className="hi-title">{h.title || (h.elements[0] && h.elements[0].text) || "Untitled Screenplay"}</div>
              <span className="badge">{(h.language || "English").toUpperCase()}</span>
            </div>
            <div className="hi-meta">
              <span>{timeAgo(h.createdAt)}</span>
              {h.stats && h.stats.pages ? <span>{h.stats.pages.toFixed(1)} pages</span> : null}
              <span>{h.elements.length} blocks</span>
              {h.engine && <span>{h.engine.model}</span>}
            </div>
            {h.story && <div className="hi-snippet">{h.story.slice(0, 220)}</div>}
            <div className="hi-actions">
              <button className="btn btn-ghost btn-sm" onClick={() => onOpen(h)} type="button"><Icon.Film s={14} /> Open</button>
              <button className="btn btn-ghost btn-sm" onClick={() => onEdit(h)} type="button"><Icon.Pen s={14} /> Edit in Writer</button>
              <span style={{ flex: 1 }}></span>
              <button className="icon-btn" onClick={() => onDelete(h.id)} title="Delete" aria-label="Delete" type="button"><Icon.Trash /></button>
            </div>
          </div>
        ))}
      </div>
    </Drawer>
  );
}
