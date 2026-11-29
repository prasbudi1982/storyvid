import React, { useEffect, useState } from "react";
import Card from "../common/Card";
import Field from "../common/Field";
import Select from "../common/Select";
import { api } from "../../api/client";

/**
 * Pemeran dialog: suara dan intonasi tiap pembicara ([A], [B], [Budi], [Sinta], [Pak Joko], ...).
 * Pembicara dibaca backend dari teks scene (/api/dialog-speakers) supaya aturannya persis sama dengan saat render.
 * Berlaku untuk semua pembicara, termasuk [A] dan [B]. Tanpa pilihan: [A] memakai suara di kartu Pengaturan Suara, [B] pasangan
 * otomatis dari suara itu, nama lain suara otomatis yang berbeda dari pembicara lain; pilihan tersimpan di cerita (tts_cast).
 */
export default function CastCard({ tts, scenes }) {
  const [info, setInfo] = useState({ speakers: [], max: 6 });
  const sceneKey = JSON.stringify((scenes || []).map((s) => s.text || ""));
  const castKey = JSON.stringify(tts.cast || {});

  useEffect(() => {
    let dead = false;
    const timer = setTimeout(() => {
      api("/api/dialog-speakers", {
        method: "POST",
        json: {
          scenes: JSON.parse(sceneKey).map((text) => ({ text })),
          engine: tts.engine, voice: tts.voice, cast: JSON.parse(castKey),
        },
      }).then((d) => { if (!dead) setInfo({ speakers: d.speakers || [], max: d.max || 6 }); })
        .catch(() => { if (!dead) setInfo({ speakers: [], max: 6 }); });
    }, 600);
    return () => { dead = true; clearTimeout(timer); };
  }, [sceneKey, castKey, tts.engine, tts.voice]);

  const setField = (name, field, value) => {
    tts.setCast((prev) => {
      const next = { ...prev };
      const entry = { ...(prev[name] || {}), [field]: value || "" };
      if (!entry.voice && !entry.preset) delete next[name]; else next[name] = entry;
      return next;
    });
  };

  const { speakers, max } = info;
  const voiceOpts = (tts.voices[tts.engine] || []).map((v) => [v.id, v.label]);
  const presetOpts = (tts.presets || []).map((p) => [p.id, p.label]);
  const sameVoice = tts.engine === "gtts" && speakers.length > 2;

  return (
    <Card title="Pemeran Dialog">
      {speakers.length === 0 ? (
        <div style={{ fontSize: 12, color: "#6B7280" }}>
          Belum ada dialog. Awali tiap giliran dengan <b>[A]</b> / <b>[B]</b> atau nama: <b>[Budi] Halo. [Sinta] Hai!</b>
        </div>
      ) : (
        <>
          <div style={{ fontSize: 12, color: "#374151", marginBottom: 6 }}>
            Terdeteksi {speakers.length} pembicara: {speakers.map((s) => s.name).join(", ")}.
          </div>
          {speakers.map((s) => (
            <div key={s.name} style={{ border: "1px solid #E5E7EB", borderRadius: 10, padding: 8, marginTop: 8 }}>
              <div style={{ fontWeight: 600, fontSize: 13 }}>[{s.name}]</div>
              <Field label="Suara">
                <Select
                  value={(tts.cast[s.name] || {}).voice || ""}
                  onChange={(v) => setField(s.name, "voice", v)}
                  placeholder={`(otomatis: ${s.voice})`}
                  options={voiceOpts}
                />
              </Field>
              <Field label="Intonasi">
                <Select
                  value={(tts.cast[s.name] || {}).preset || ""}
                  onChange={(v) => setField(s.name, "preset", v)}
                  placeholder="(ikut scene)"
                  options={presetOpts}
                />
              </Field>
            </div>
          ))}
          {speakers.length > max && (
            <div style={{ fontSize: 12, color: "#B45309", marginTop: 8 }}>
              Disarankan maks. {max} pembicara.
            </div>
          )}
          {sameVoice && (
            <div style={{ fontSize: 12, color: "#B45309", marginTop: 8 }}>
              gTTS hanya punya satu suara. Pakai Edge, eSpeak, atau AI Studio.
            </div>
          )}
          <div style={{ fontSize: 11, color: "#6B7280", marginTop: 8 }}>
            Lipsync hanya untuk karakter A dan B.
          </div>
        </>
      )}
    </Card>
  );
}
