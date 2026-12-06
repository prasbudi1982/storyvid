import React from "react";
import PromptPanel from "./PromptPanel";
import Card from "../common/Card";

export default function PromptTab({ assetsApi, scenesApi, bgSource, bgMix, collage, theme, introText, stylePreset, scriptFormat = "", promptResult, setPromptResult, entities = [], entitiesApi }) {
  return (
    <Card title="Prompt">
      <PromptPanel assetsApi={assetsApi} scenesApi={scenesApi} theme={theme} introText={introText} bgSource={bgSource} bgMix={bgMix} collage={collage}
        stylePreset={stylePreset} scriptFormat={scriptFormat} promptResult={promptResult} setPromptResult={setPromptResult} entities={entities} entitiesApi={entitiesApi} />
    </Card>
  );
}
