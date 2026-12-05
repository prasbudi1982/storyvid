import React from "react";

export default function AssetSubhead({ text, hint }) {
  return (
    <div style={{ margin: "4px 0 2px" }}>
      <div
        style={{
          fontSize: 12, fontWeight: 700, color: "#374151",
          textTransform: "uppercase", letterSpacing: 0.4,
        }}
      >
        {text}
      </div>
      {hint && <div style={{ fontSize: 11, color: "#6B7280", marginTop: 2 }}>{hint}</div>}
    </div>
  );
}
