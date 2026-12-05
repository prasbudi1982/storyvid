import React from "react";
import { cardStyle, sectionTitle as sectionTitleStyle } from "../../styles/theme";

export default function Card({ title, children, style, titleStyle }) {
  return (
    <div style={{ ...cardStyle, ...style }}>
      {title && <div style={{ ...sectionTitleStyle, ...titleStyle }}>{title}</div>}
      {children}
    </div>
  );
}
