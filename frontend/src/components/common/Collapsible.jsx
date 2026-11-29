import React, { useState } from "react";

/**
 * Section yang bisa dilipat. Menggantikan pola AssetSection di App.jsx lama
 * (header dengan ikon + judul + jumlah + tombol aksi, isi muncul saat open).
 * Untuk komponen yang lebih khusus (AssetSection), tetap ada di step berikutnya.
 */
export default function Collapsible({
  icon, title, count, action, defaultOpen = false, children,
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div
      style={{
        background: "#FFFFFF",
        border: "1px solid #E5E7EB",
        borderRadius: 14,
        marginBottom: 12,
        overflow: "hidden",
        boxShadow: "0 1px 3px rgba(0,0,0,0.05)",
      }}
    >
      <div
        style={{
          display: "flex", alignItems: "center", gap: 8,
          padding: "10px 12px", background: "#F9FAFB",
          borderBottom: open ? "1px solid #E5E7EB" : "none",
        }}
      >
        <div
          onClick={() => setOpen((v) => !v)}
          style={{
            display: "flex", alignItems: "center", gap: 8,
            flex: 1, minWidth: 0, cursor: "pointer",
          }}
        >
          {icon && <span style={{ fontSize: 18 }}>{icon}</span>}
          <span
            style={{
              fontSize: 14, fontWeight: 700, color: "#1F2937",
              overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
            }}
          >
            {title}
          </span>
          {count !== undefined && (
            <span
              style={{
                fontSize: 11, fontWeight: 700, color: "#4F46E5",
                background: "#EEF2FF", borderRadius: 999, padding: "2px 8px",
              }}
            >
              {count}
            </span>
          )}
          <span style={{ marginLeft: "auto", fontSize: 11, color: "#9CA3AF" }}>
            {open ? "▲" : "▼"}
          </span>
        </div>
        {action}
      </div>
      {open && <div style={{ padding: 12 }}>{children}</div>}
    </div>
  );
}
