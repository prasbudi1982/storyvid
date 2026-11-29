import React from "react";
import { fieldLabel } from "../../styles/theme";

/**
 * Wrapper label + isi form + hint. Menggantikan pola berulang:
 *   <label style={fieldLabel}>...</label>
 *   {children}
 *   <div style={{fontSize:11,...}}>{hint}</div>
 */
export default function Field({ label, hint, htmlFor, children, style }) {
  return (
    <div style={{ marginBottom: 12, ...style }}>
      {label && (
        <label htmlFor={htmlFor} style={fieldLabel}>
          {label}
        </label>
      )}
      {children}
      {hint && (
        <div style={{ fontSize: 11, color: "#6B7280", marginTop: 4 }}>{hint}</div>
      )}
    </div>
  );
}
