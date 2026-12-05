import React from "react";

export default function AssetSection({
  icon, title, count, open, onToggleOpen, children, action,
}) {
  return (
    <div
      style={{
        background: "#FFFFFF", border: "1px solid #E5E7EB", borderRadius: 14,
        marginBottom: 12, overflow: "hidden",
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
          onClick={onToggleOpen}
          style={{
            display: "flex", alignItems: "center", gap: 8,
            flex: 1, minWidth: 0, cursor: "pointer",
          }}
        >
          <span style={{ fontSize: 18 }}>{icon}</span>
          <span
            style={{
              fontSize: 14, fontWeight: 700, color: "#1F2937",
              overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
            }}
          >
            {title}
          </span>
          <span
            style={{
              fontSize: 11, fontWeight: 700, color: "#4F46E5",
              background: "#EEF2FF", borderRadius: 999, padding: "2px 8px",
            }}
          >
            {count}
          </span>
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
