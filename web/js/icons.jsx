/* B.H.A.I — icon set (simple line glyphs). The first group is from the original design. */

function svgProps(p, size, sw) {
  return {
    width: p.s || size, height: p.s || size, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", strokeWidth: sw, strokeLinecap: "round", strokeLinejoin: "round",
    "aria-hidden": "true", focusable: "false",
  };
}

const Icon = {
  Hex: (p) => (
    <svg width={p.s || 38} height={p.s || 38} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 2.5 20.5 7v10L12 21.5 3.5 17V7L12 2.5Z" />
      <path d="M12 7.5 16 10v4l-4 2.5L8 14v-4l4-2.5Z" fill="currentColor" stroke="none" opacity="0.9" />
    </svg>
  ),
  Book: (p) => (
    <svg {...svgProps(p, 16, 1.7)}>
      <path d="M4 5.5C4 4.7 4.7 4 5.5 4H11v15.5H5.5C4.7 19.5 4 18.8 4 18V5.5Z" />
      <path d="M20 5.5C20 4.7 19.3 4 18.5 4H13v15.5h5.5c.8 0 1.5-.7 1.5-1.5V5.5Z" />
    </svg>
  ),
  Film: (p) => (
    <svg {...svgProps(p, 16, 1.7)}>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M3 9h18M3 15h18M8 4v16M16 4v16" strokeWidth="1.4" />
    </svg>
  ),
  Convert: (p) => (
    <svg {...svgProps(p, 17, 2)}>
      <path d="M5 12h12" />
      <path d="m13 6 6 6-6 6" />
      <path d="M4 5v3M4 16v3" opacity="0.55" />
    </svg>
  ),
  Clear: (p) => (
    <svg {...svgProps(p, 16, 1.9)}>
      <path d="M3 5.5h18" />
      <path d="M8 5.5V4a1.5 1.5 0 0 1 1.5-1.5h5A1.5 1.5 0 0 1 16 4v1.5" />
      <path d="M5.5 5.5 6.5 20a1.5 1.5 0 0 0 1.5 1.4h8a1.5 1.5 0 0 0 1.5-1.4l1-14.5" />
      <path d="M10 10v6M14 10v6" opacity="0.6" />
    </svg>
  ),
  Copy: (p) => (
    <svg {...svgProps(p, 15, 1.8)}>
      <rect x="8" y="8" width="12" height="12" rx="2" />
      <path d="M16 8V5a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" />
    </svg>
  ),
  Download: (p) => (
    <svg {...svgProps(p, 15, 1.8)}>
      <path d="M12 3v11" />
      <path d="m7.5 10 4.5 4.5 4.5-4.5" />
      <path d="M5 19.5h14" />
    </svg>
  ),
  Chev: (p) => (<svg {...svgProps(p, 15, 2)}><path d="m6 9 6 6 6-6" /></svg>),
  Check: (p) => (<svg {...svgProps(p, 14, 2.4)}><path d="m4 12.5 5 5L20 6.5" /></svg>),
  Alert: (p) => (
    <svg {...svgProps(p, 20, 1.9)}>
      <path d="M12 3 2.5 20h19L12 3Z" />
      <path d="M12 9.5v5M12 17.4v.1" />
    </svg>
  ),
  Pages: (p) => (
    <svg width={p.s || 64} height={p.s || 64} viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
      <rect x="16" y="10" width="32" height="44" rx="3" />
      <path d="M24 22h16M24 30h16M24 38h10" strokeWidth="2" strokeLinecap="round" opacity="0.7" />
      <path d="M10 16v40a3 3 0 0 0 3 3h30" opacity="0.4" />
    </svg>
  ),

  /* ── Added for the studio ── */
  Pen: (p) => (<svg {...svgProps(p, 16, 1.8)}><path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4Z" /><path d="m13.5 6.5 4 4" /></svg>),
  Gear: (p) => (
    <svg {...svgProps(p, 17, 1.7)}>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-1.8-.3 1.6 1.6 0 0 0-1 1.5V21a2 2 0 0 1-4 0v-.1a1.6 1.6 0 0 0-1-1.5 1.6 1.6 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H3a2 2 0 0 1 0-4h.1a1.6 1.6 0 0 0 1.5-1 1.6 1.6 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 1.8.3H9a1.6 1.6 0 0 0 1-1.5V3a2 2 0 0 1 4 0v.1a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8V9a1.6 1.6 0 0 0 1.5 1H21a2 2 0 0 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1Z" />
    </svg>
  ),
  History: (p) => (<svg {...svgProps(p, 17, 1.8)}><path d="M3.5 12a8.5 8.5 0 1 0 2.5-6" /><path d="M3 4v4h4" /><path d="M12 7.5V12l3 2" /></svg>),
  Stop: (p) => (<svg {...svgProps(p, 15, 2)}><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" stroke="none" /></svg>),
  Globe: (p) => (<svg {...svgProps(p, 15, 1.7)}><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c2.5 2.6 3.7 5.6 3.7 9s-1.2 6.4-3.7 9c-2.5-2.6-3.7-5.6-3.7-9S9.5 5.6 12 3Z" /></svg>),
  Sparkle: (p) => (<svg {...svgProps(p, 16, 1.7)}><path d="M12 3.5 13.8 9 19.5 11 13.8 13 12 18.5 10.2 13 4.5 11 10.2 9 12 3.5Z" /><path d="M19 3v3M17.5 4.5h3" opacity="0.7" /></svg>),
  Undo: (p) => (<svg {...svgProps(p, 15, 1.9)}><path d="M9 14 4 9l5-5" /><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11" /></svg>),
  Redo: (p) => (<svg {...svgProps(p, 15, 1.9)}><path d="m15 14 5-5-5-5" /><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13" /></svg>),
  Plus: (p) => (<svg {...svgProps(p, 15, 2)}><path d="M12 5v14M5 12h14" /></svg>),
  Minus: (p) => (<svg {...svgProps(p, 15, 2)}><path d="M5 12h14" /></svg>),
  Trash: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="M4 7h16M9 7V4.5h6V7M6.5 7l1 13h9l1-13" /></svg>),
  Upload: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="M12 15V4" /><path d="m7.5 8.5 4.5-4.5 4.5 4.5" /><path d="M5 19.5h14" /></svg>),
  Eye: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" /><circle cx="12" cy="12" r="2.8" /></svg>),
  X: (p) => (<svg {...svgProps(p, 16, 2)}><path d="M6 6l12 12M18 6 6 18" /></svg>),
  ChevRight: (p) => (<svg {...svgProps(p, 14, 2)}><path d="m9 6 6 6-6 6" /></svg>),
  Scene: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="M12 21s-6.5-5.6-6.5-11A6.5 6.5 0 0 1 18.5 10c0 5.4-6.5 11-6.5 11Z" /><circle cx="12" cy="10" r="2.3" /></svg>),
  Action: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="M4 6h16M4 10.5h16M4 15h11M4 19.5h7" /></svg>),
  Character: (p) => (<svg {...svgProps(p, 15, 1.8)}><circle cx="12" cy="8" r="3.6" /><path d="M5 20c.8-3.7 3.5-5.6 7-5.6s6.2 1.9 7 5.6" /></svg>),
  Dialogue: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="M4 5.5h11a1.5 1.5 0 0 1 1.5 1.5v6a1.5 1.5 0 0 1-1.5 1.5H9l-3.5 3v-3H4A1.5 1.5 0 0 1 2.5 13V7A1.5 1.5 0 0 1 4 5.5Z" /><path d="M19.5 9H20a1.5 1.5 0 0 1 1.5 1.5v6A1.5 1.5 0 0 1 20 18h-1v2.5L16 18h-4" opacity="0.65" /></svg>),
  Paren: (p) => (<svg {...svgProps(p, 15, 1.9)}><path d="M8.5 4C6.3 6.3 5.2 9 5.2 12s1.1 5.7 3.3 8M15.5 4c2.2 2.3 3.3 5 3.3 8s-1.1 5.7-3.3 8" /></svg>),
  Transition: (p) => (<svg {...svgProps(p, 15, 1.9)}><path d="M3.5 12h11" /><path d="m10.5 7.5 4.5 4.5-4.5 4.5" /><path d="M19.5 5v14" /></svg>),
  Shot: (p) => (<svg {...svgProps(p, 15, 1.8)}><rect x="3" y="7" width="12.5" height="10" rx="2" /><path d="m15.5 11 5-3v8l-5-3" /></svg>),
  Cpu: (p) => (<svg {...svgProps(p, 17, 1.7)}><rect x="6" y="6" width="12" height="12" rx="2" /><rect x="9.5" y="9.5" width="5" height="5" rx="1" /><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3" /></svg>),
  Cloud: (p) => (<svg {...svgProps(p, 17, 1.7)}><path d="M7 18.5h10a4 4 0 0 0 .6-8 5.5 5.5 0 0 0-10.7 1A3.5 3.5 0 0 0 7 18.5Z" /></svg>),
  Key: (p) => (<svg {...svgProps(p, 15, 1.8)}><circle cx="8" cy="14.5" r="3.5" /><path d="m10.5 12 8-8M16 6.5l2.5 2.5M14 8.5l2 2" /></svg>),
  Refresh: (p) => (<svg {...svgProps(p, 15, 1.9)}><path d="M20 11a8 8 0 0 0-14.5-4.5L4 8" /><path d="M4 4v4h4" /><path d="M4 13a8 8 0 0 0 14.5 4.5L20 16" /><path d="M20 20v-4h-4" /></svg>),
  Bulb: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="M9 17.5h6M10 21h4" /><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.1 1 1.9v1.7h5v-1.7c0-.8.4-1.4 1-1.9A6 6 0 0 0 12 3Z" /></svg>),
  Wand: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="m4 20 11-11M13.5 6.5l4 4" /><path d="M18 2.5v3M16.5 4h3M20.5 8v2M19.5 9h2" opacity="0.7" /></svg>),
  Expand: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" /></svg>),
  File: (p) => (<svg {...svgProps(p, 15, 1.8)}><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z" /><path d="M14 3v5h5" /></svg>),
  Info: (p) => (<svg {...svgProps(p, 15, 1.8)}><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8v.1" /></svg>),
  External: (p) => (<svg {...svgProps(p, 13, 1.9)}><path d="M14 4h6v6M20 4l-9 9" /><path d="M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10" /></svg>),
  Keyboard: (p) => (<svg {...svgProps(p, 16, 1.7)}><rect x="2.5" y="6" width="19" height="12" rx="2" /><path d="M6 10h.01M9.5 10h.01M13 10h.01M16.5 10h.01M7.5 14h9" /></svg>),
  Sidebar: (p) => (<svg {...svgProps(p, 16, 1.7)}><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16" /></svg>),
  Lock: (p) => (<svg {...svgProps(p, 14, 1.8)}><rect x="5" y="11" width="14" height="9.5" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></svg>),
  Menu: (p) => (<svg {...svgProps(p, 16, 1.9)}><path d="M5 7h14M5 12h14M5 17h14" /></svg>),
  Dots: (p) => (<svg {...svgProps(p, 16, 2.4)}><path d="M6 12h.01M12 12h.01M18 12h.01" /></svg>),
};
