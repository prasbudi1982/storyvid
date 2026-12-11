import React, { useEffect, useState } from "react";
import Field from "../common/Field";
import Select from "../common/Select";
import { api, getProject } from "../../api/client";

// Latar Cerita 2D buatan AI: disimpan per projek (latar_ai.json + assets/latar).
export default function LatarAI() {
  const [info, setInfo] = useState({ mode: "off", count: 0 });
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const project = getProject();

  const send = async (json) => {
    setBusy(true);
    setMsg("");
    try {
      const d = await api("/api/latar-ai", json ? { method: "POST", json } : undefined);
      setInfo(d);
      if (json?.redraw) setMsg("Latar lama dihapus. Render ulang untuk menggambar yang baru.");
    } catch (e) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => { send(); }, [project]);

  const options = [["off", "Mati (latar bawaan)"], ["all", "Aktif, semua scene"]];
  if (info.mode === "some") options.push(["some", "Aktif, scene tertentu"]);

  return (
    <>
      <Field label="Latar AI" hint="Latar digambar AI sesuai naskah, disimpan per projek">
        <Select value={info.mode} onChange={(v) => v !== "some" && send({ mode: v })} options={options} />
      </Field>
      {info.mode !== "off" && (
        <button type="button" disabled={busy || !info.count} onClick={() => send({ redraw: true })}>
          Gambar ulang latar ({info.count})
        </button>
      )}
      {msg && <p>{msg}</p>}
    </>
  );
}
