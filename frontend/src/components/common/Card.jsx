import React from "react";
import { cardStyle, sectionTitle as sectionTitleStyle } from "../../styles/theme";

/**
 * Kartu putih dengan judul opsional. Menggantikan pola:
 *   <div style={cardStyle}>
 *     <div style={sectionTitle}>...</div>
 *     {children}
 *   </div>
 */
export default function Card({ title, children, style, titleStyle }) {
  return (
    <div style={{ ...cardStyle, ...style }}>
      {title && <div style={{ ...sectionTitleStyle, ...titleStyle }}>{title}</div>}
      {children}
    </div>
  );
}
