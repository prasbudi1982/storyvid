import React from "react";
import PromptPanel from "./PromptPanel";
import Card from "../common/Card";

// Tab Prompt: kartu "Prompt Gambar/Video" (dulu di bawah daftar scene di tab Scene).
// Daftar scene dibaca dari scenesApi yang sama, jadi isi scene diatur di tab Scene.
export default function PromptTab({ assetsApi, scenesApi, bgSource, bgMix, theme, introText, stylePreset, scriptFormat = "", promptResult, setPromptResult }) {
  return (
    <Card title="Prompt">
      <PromptPanel assetsApi={assetsApi} scenesApi={scenesApi} theme={theme} introText={introText} bgSource={bgSource} bgMix={bgMix}
        stylePreset={stylePreset} scriptFormat={scriptFormat} promptResult={promptResult} setPromptResult={setPromptResult} />
    </Card>
  );
}
