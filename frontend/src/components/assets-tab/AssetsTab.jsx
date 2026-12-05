import React from "react";
import useAssets from "../../hooks/useAssets";
import useBgm from "../../hooks/useBgm";
import useSfx from "../../hooks/useSfx";
import AssetSection from "../assets/AssetSection";
import AssetSubhead from "../assets/AssetSubhead";
import AssetGrid from "../assets/AssetGrid";
import UploadBtn from "../assets/UploadBtn";
import { askName } from "../common/NamePrompt";
import PreviewModal from "../modals/PreviewModal";
import AudioPreviewBtn from "../common/AudioPreviewBtn";
import EntityGallery from "./EntityGallery";

export default function AssetsTab({ entitiesApi }) {
  const assetsApi = useAssets();
  const bgm = useBgm();
  const sfx = useSfx();
  const [open, setOpen] = React.useState({ ent: true, bg: true, ref: false, title: false, bgm: false, sfx: false });
  const [preview, setPreview] = React.useState({ open: false, kind: "", name: "", isVideo: false });
  const toggle = (k) => setOpen((p) => ({ ...p, [k]: !p[k] }));

  const promptName = (label) => (def, file) => askName("Nama file", def, {
    title: `Upload ${label}`, fileName: file?.name, noSpace: true, hint: "Tanpa spasi", okLabel: "Upload",
  });

  return (
    <>
      {entitiesApi && <EntityGallery entitiesApi={entitiesApi} open={open.ent} onToggleOpen={() => toggle("ent")} />}

      <AssetSection
        icon="🖼️" title="Background" count={assetsApi.assets.backgrounds.length}
        open={open.bg} onToggleOpen={() => toggle("bg")}
        action={
          <div style={{ display: "flex", gap: 6 }}>
            <UploadBtn label="+ Gambar" accept="image/*" onChange={(e) => assetsApi.uploadFiles(e.target.files, "bg", promptName("background")).then((errs) => { if (errs.length) alert(errs.join("\n")); e.target.value = ""; })} />
            <UploadBtn label="+ Animasi" accept="image/*" onChange={async (e) => { const files = Array.from(e.target.files || []); if (!files.length) return; const nm = await askName("Nama animasi", "anim", { title: "Upload Animasi", fileName: `${files.length} gambar`, noSpace: true, hint: "Nama folder animasi", okLabel: "Upload" }); if (nm) { const r = await assetsApi.uploadBgAnim(files, nm); if (!r.ok) alert(r.errors.join("\n")); } e.target.value = ""; }} />
            <UploadBtn label="+ Video" accept="video/*" onChange={async (e) => { const files = Array.from(e.target.files || []); if (!files.length) return; const nm = await askName("Nama video", "video", { title: "Upload Video", fileName: `${files.length} file`, noSpace: true, hint: "Tanpa spasi", okLabel: "Upload" }); if (nm) { const errs = await assetsApi.uploadBgVideo(files, nm); if (errs.length) alert(errs.join("\n")); } e.target.value = ""; }} />
          </div>
        }
      >
        <AssetSubhead text="Gambar" />
        <AssetGrid kind="bg" items={assetsApi.assets.backgrounds.filter((n) => !assetsApi.assets.bgVideos.includes(n))} animNames={assetsApi.assets.bgAnim} isOn={() => true} onDelete={(n) => { if (window.confirm(`Hapus ${n}?`)) assetsApi.deleteAsset("bg", n); }} rev={assetsApi.rev} onPreview={(kind, n, isVideo) => setPreview({ open: true, kind, name: n, isVideo })} />
        <AssetSubhead text="Video" />
        <AssetGrid kind="bg" items={assetsApi.assets.bgVideos} isOn={() => true} isVideo onDelete={(n) => { if (window.confirm(`Hapus video ${n}?`)) assetsApi.deleteAsset("bg_video", n); }} rev={assetsApi.rev} onPreview={(kind, n, isVideo) => setPreview({ open: true, kind, name: n, isVideo })} />
      </AssetSection>

      <AssetSection
        icon="📌" title="Referensi Video" count={(assetsApi.assets.refs || []).length}
        open={open.ref} onToggleOpen={() => toggle("ref")}
      >
        <div style={{ fontSize: 11, color: "#94a3b8" }}>Gambar awal image-to-video dan frame referensi klip. Terpisah dari Background, jadi tidak bentrok dengan video bernama sama.</div>
        <AssetGrid kind="ref" items={assetsApi.assets.refs || []} isOn={() => true} onDelete={(n) => { if (window.confirm(`Hapus ${n}?`)) assetsApi.deleteAsset("ref", n); }} rev={assetsApi.rev} onPreview={(kind, n, isVideo) => setPreview({ open: true, kind, name: n, isVideo })} />
      </AssetSection>

      <AssetSection
        icon="🎞️" title="Gambar Judul" count={assetsApi.assets.titles.length}
        open={open.title} onToggleOpen={() => toggle("title")}
        action={<div style={{ display: "flex", gap: 6 }}><UploadBtn label="+ Judul" accept="image/*" onChange={(e) => assetsApi.uploadFiles(e.target.files, "title", promptName("gambar judul")).then((errs) => { if (errs.length) alert(errs.join("\n")); e.target.value = ""; })} /></div>}
      >
        <AssetGrid kind="title" items={assetsApi.assets.titles} isOn={() => true} onDelete={(n) => { if (window.confirm(`Hapus ${n}?`)) assetsApi.deleteAsset("title", n); }} rev={assetsApi.rev} onPreview={(kind, n, isVideo) => setPreview({ open: true, kind, name: n, isVideo })} />
      </AssetSection>

      <AssetSection
        icon="🎵" title="BGM (global)" count={bgm.list.length}
        open={open.bgm} onToggleOpen={() => toggle("bgm")}
        action={<UploadBtn label="+ BGM" accept="audio/*" onChange={(e) => bgm.uploadFiles(e.target.files, promptName("BGM")).then((errs) => { if (errs.length) alert(errs.join("\n")); e.target.value = ""; })} />}
      >
        {bgm.list.length === 0 ? (
          <div style={{ fontSize: 12, color: "#94a3b8" }}>Belum ada.</div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {bgm.list.map((n) => (
              <div key={n} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 13, borderBottom: "1px solid #F3F4F6", padding: "4px 0" }}>
                <span>{n}</span>
                <span style={{ display: "flex", gap: 6 }}>
                  <AudioPreviewBtn src={`/api/bgm/${encodeURIComponent(n)}`} />
                  <button type="button" onClick={() => { if (window.confirm(`Hapus ${n}? (global, hilang dari semua projek)`)) bgm.remove(n); }} style={{ padding: "4px 8px", background: "#ef4444", color: "#fff", border: "none", borderRadius: 6, fontSize: 11, cursor: "pointer" }}>Hapus</button>
                </span>
              </div>
            ))}
          </div>
        )}
      </AssetSection>

      <AssetSection
        icon="🔔" title="Efek Suara (global)" count={sfx.list.length}
        open={open.sfx} onToggleOpen={() => toggle("sfx")}
        action={<UploadBtn label="+ Efek" accept="audio/*" onChange={(e) => sfx.uploadFiles(e.target.files, promptName("efek suara")).then((errs) => { if (errs.length) alert(errs.join("\n")); e.target.value = ""; })} />}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {sfx.list.length === 0 && (
            <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>Belum ada efek suara.</div>
          )}
          {sfx.list.map((n) => (
            <div key={n} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 13, borderBottom: "1px solid #F3F4F6", padding: "4px 0" }}>
              <span>{n}</span>
              <span style={{ display: "flex", gap: 6 }}>
                <AudioPreviewBtn src={`/api/sfx/${encodeURIComponent(n)}`} />
                <button type="button" onClick={() => { if (window.confirm(`Hapus ${n}?`)) sfx.remove(n); }} style={{ padding: "4px 8px", background: "#ef4444", color: "#fff", border: "none", borderRadius: 6, fontSize: 11, cursor: "pointer" }}>Hapus</button>
              </span>
            </div>
          ))}
        </div>
      </AssetSection>
<PreviewModal open={preview.open} kind={preview.kind} name={preview.name} isVideo={preview.isVideo} onClose={() => setPreview({ ...preview, open: false })} />
    </>
  );
}
