import React from "react";

/**
 * Pengganti window.prompt (dialog bawaan browser membeku / keyboard hang di HP setelah mengetik).
 * askName(label, defaultValue, opts) -> Promise<string | null>  (null = dibatalkan).
 * opts (opsional): { title, hint, fileName, okLabel, placeholder, noSpace, pattern, patternMsg }
 *   noSpace: spasi otomatis jadi "_"; pattern: RegExp yang harus cocok (tombol OK nonaktif bila tidak).
 * <NamePromptHost /> harus dipasang sekali di App.
 */
let _open = null;

export function askName(label, def = "", opts = {}) {
  if (!_open) return Promise.resolve(window.prompt(label, def));   // cadangan bila host belum terpasang
  return new Promise((resolve) => _open({ label, def: String(def ?? ""), opts: opts || {}, resolve }));
}

const INDIGO = "#6366F1";

export default function NamePromptHost() {
  const [req, setReq] = React.useState(null);
  const [val, setVal] = React.useState("");
  const [focus, setFocus] = React.useState(false);
  const inputRef = React.useRef(null);
  const queue = React.useRef([]);

  const fix = (r, v) => (r?.opts?.noSpace ? String(v).replace(/\s+/g, "_") : String(v));
  const show = React.useCallback((r) => { setVal(fix(r, r.def)); setReq(r); }, []);
  React.useEffect(() => {
    _open = (r) => { if (req) queue.current.push(r); else show(r); };
    return () => { _open = null; };
  }, [req, show]);

  React.useEffect(() => {
    if (req) { const t = setTimeout(() => { inputRef.current?.focus(); inputRef.current?.select(); }, 50); return () => clearTimeout(t); }
  }, [req]);

  const finish = (result) => {
    const r = req;
    setReq(null);
    r.resolve(result);
    const next = queue.current.shift();
    if (next) setTimeout(() => show(next), 0);
  };

  if (!req) return null;
  const o = req.opts || {};
  const trimmed = val.trim();
  const bad = o.pattern && trimmed && !o.pattern.test(trimmed);
  const canOk = !o.pattern || (!!trimmed && !bad);
  const submit = () => { if (canOk) finish(val); };
  const pending = queue.current.length;

  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(17,24,39,0.5)", zIndex: 10000, display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}
      onClick={() => finish(null)}>
      <div role="dialog" aria-modal="true"
        style={{ background: "#fff", borderRadius: 16, padding: 18, width: "100%", maxWidth: 380, boxSizing: "border-box", boxShadow: "0 12px 32px rgba(0,0,0,0.25)" }}
        onClick={(e) => e.stopPropagation()}>
        {o.title && (
          <div style={{ fontSize: 16, fontWeight: 700, color: "#111827", marginBottom: 4 }}>{o.title}</div>
        )}
        {o.fileName && (
          <div style={{ fontSize: 12, color: "#4338CA", background: "#EEF2FF", borderRadius: 8, padding: "6px 10px", margin: "6px 0 10px", wordBreak: "break-all" }}>
            📎 {o.fileName}{pending > 0 ? ` · ${pending} file lagi` : ""}
          </div>
        )}
        <label htmlFor="name-prompt-input"
          style={{ display: "block", fontSize: 13, fontWeight: 600, color: "#374151", whiteSpace: "pre-line", margin: o.fileName ? "0 0 6px" : "8px 0 6px" }}>
          {req.label}
        </label>
        <input
          id="name-prompt-input" ref={inputRef} type="text" value={val} placeholder={o.placeholder || ""}
          autoComplete="off" autoCapitalize="off" autoCorrect="off" spellCheck={false}
          onChange={(e) => setVal(fix(req, e.target.value))}
          onFocus={() => setFocus(true)} onBlur={() => setFocus(false)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } else if (e.key === "Escape") finish(null); }}
          style={{
            width: "100%", boxSizing: "border-box", padding: "10px 12px", fontSize: 16, fontFamily: "inherit", outline: "none",
            border: `1.5px solid ${bad ? "#EF4444" : focus ? INDIGO : "#D1D5DB"}`, borderRadius: 10,
            boxShadow: focus ? `0 0 0 3px ${bad ? "rgba(239,68,68,0.15)" : "rgba(99,102,241,0.18)"}` : "none",
          }}
        />
        {(bad || o.hint) && (
          <div style={{ fontSize: 11, marginTop: 6, color: bad ? "#B91C1C" : "#6B7280" }}>
            {bad ? (o.patternMsg || "Format nama tidak valid") : o.hint}
          </div>
        )}
        <div style={{ display: "flex", gap: 8, marginTop: 16 }}>
          <button type="button" onClick={() => finish(null)}
            style={{ flex: 1, padding: "10px 14px", background: "#F3F4F6", color: "#374151", border: "none", borderRadius: 10, fontSize: 14, fontWeight: 600, cursor: "pointer" }}>Batal</button>
          <button type="button" onClick={submit} disabled={!canOk}
            style={{ flex: 1, padding: "10px 14px", background: canOk ? INDIGO : "#C7D2FE", color: "#fff", border: "none", borderRadius: 10, fontSize: 14, fontWeight: 700, cursor: canOk ? "pointer" : "not-allowed" }}>
            {o.okLabel || "OK"}
          </button>
        </div>
      </div>
    </div>
  );
}
