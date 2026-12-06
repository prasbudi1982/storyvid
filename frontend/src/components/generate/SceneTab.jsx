import React, { useState } from "react";
import SceneForm from "./SceneForm";
import SceneList from "./SceneList";
import CollageObjects from "./CollageObjects";
import ScenePreviewModal from "../modals/ScenePreviewModal";
import Card from "../common/Card";
import { primaryBtn, secondaryBtn } from "../../styles/theme";

export default function SceneTab({ assetsApi, fonts, bgm, sfx, tts, scenesApi, bgSource, bgMix = "off", buildPayload }) {
  const [previewIdx, setPreviewIdx] = useState(null);
  const { sceneForm, setSceneForm, editingSceneIdx, addOrUpdate, reset } = scenesApi;
  const applyAll = (keys, label) => {
    const n = scenesApi.scenes.length;
    if (!n) { alert("Belum ada scene."); return; }
    if (window.confirm(`Terapkan ${label} ke ${n} scene?`)) scenesApi.applyToAll(keys);
  };
  const collageOn = bgSource === "file" && bgMix === "collage" && sceneForm.narration !== "off";
  const sceneNo = editingSceneIdx !== null ? editingSceneIdx + 1 : scenesApi.scenes.length + 1;
  return (
    <Card title="Scene">
      <SceneForm
        assetsApi={assetsApi}
        fonts={fonts}
        sceneForm={sceneForm}
        setSceneForm={setSceneForm}
        bgm={bgm}
        sfx={sfx}
        ttsPresets={tts?.presets || []}
        onApplyAll={applyAll}
        bgSource={bgSource}
      />
      {collageOn && (
        <CollageObjects assetsApi={assetsApi} sceneForm={sceneForm} setSceneForm={setSceneForm} sceneNo={sceneNo} />
      )}
      <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button type="button" onClick={addOrUpdate} style={{ ...primaryBtn, flex: 1 }}>
          {editingSceneIdx !== null ? "Simpan" : "Tambah Scene"}
        </button>
        {editingSceneIdx !== null && (
          <button type="button" onClick={reset} style={secondaryBtn}>
            Batal
          </button>
        )}
      </div>
      <SceneList scenesApi={scenesApi} onPreview={setPreviewIdx} />
      <ScenePreviewModal
        open={previewIdx !== null}
        onClose={() => setPreviewIdx(null)}
        buildPayload={buildPayload}
        scenes={scenesApi.scenes}
        sceneIdx={previewIdx}
      />
    </Card>
  );
}
