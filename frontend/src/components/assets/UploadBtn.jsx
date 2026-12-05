import React from "react";

export default function UploadBtn({ label, accept, multiple = true, disabled, onChange }) {
  return (
    <label
      style={{
        padding: "6px 12px",
        background: disabled ? "#C7D2FE" : "#6366F1",
        color: "#fff", borderRadius: 8, fontSize: 12, fontWeight: 700,
        cursor: disabled ? "not-allowed" : "pointer", whiteSpace: "nowrap",
      }}
    >
      {label}
      <input
        type="file"
        accept={accept}
        multiple={multiple}
        disabled={disabled}
        onChange={onChange}
        style={{ display: "none" }}
      />
    </label>
  );
}
