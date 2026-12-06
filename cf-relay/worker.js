// Relay Cloudflare Worker -> aistudio.id
// Dipakai saat IP server (mis. GitHub Codespaces / Azure) diblokir oleh aistudio.id.
// Semua request diteruskan apa adanya (path, method, header Authorization, body),
// dan URL "https://aistudio.id" di respons JSON/teks ditulis ulang ke alamat Worker ini,
// supaya link unduh video/gambar/suara hasil generate juga lewat relay.
//
// Format ES module biasa (tanpa framework). Opsional: set variabel TARGET di Worker
// (default https://aistudio.id) dan RELAY_TOKEN bila ingin relay hanya untuk Anda.

const DEFAULT_TARGET = "https://aistudio.id";

export default {
  async fetch(request, env) {
    const target = (env.TARGET || DEFAULT_TARGET).replace(/\/+$/, "");
    const self = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders() });
    }

    // Pengaman opsional: kirim header "X-Relay-Token" yang sama dengan variabel RELAY_TOKEN.
    if (env.RELAY_TOKEN && request.headers.get("X-Relay-Token") !== env.RELAY_TOKEN) {
      return json({ error: "relay: token salah" }, 401);
    }

    if (self.pathname === "/__ping") {
      return json({ ok: true, target });
    }

    const upstreamUrl = target + self.pathname + self.search;
    const headers = new Headers(request.headers);
    headers.delete("host");
    headers.delete("x-relay-token");
    headers.delete("cf-connecting-ip");
    headers.delete("x-forwarded-for");
    headers.delete("x-forwarded-proto");
    headers.set("Accept-Encoding", "identity"); // supaya isi respons bisa dibaca/ditulis ulang

    const hasBody = !["GET", "HEAD"].includes(request.method);
    let upstream;
    try {
      upstream = await fetch(upstreamUrl, {
        method: request.method,
        headers,
        body: hasBody ? request.body : undefined,
        redirect: "manual",
      });
    } catch (e) {
      return json({ error: "relay: gagal menghubungi " + target + " - " + String(e && e.message || e) }, 502);
    }

    const out = new Headers(upstream.headers);
    for (const [k, v] of Object.entries(corsHeaders())) out.set(k, v);
    out.delete("content-encoding");
    out.delete("content-length");

    const loc = out.get("location");
    if (loc) out.set("location", rewrite(loc, target, self.origin));

    const ct = (upstream.headers.get("content-type") || "").toLowerCase();
    const isText = ct.includes("json") || ct.startsWith("text/") || ct.includes("xml");
    if (isText) {
      const body = rewrite(await upstream.text(), target, self.origin);
      return new Response(body, { status: upstream.status, headers: out });
    }
    // Biner (video, gambar, audio): alirkan langsung tanpa dibuffer.
    return new Response(upstream.body, { status: upstream.status, headers: out });
  },
};

function rewrite(text, target, origin) {
  return text.split(target).join(origin);
}

function corsHeaders() {
  return {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "*",
    "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
  };
}

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json", ...corsHeaders() },
  });
}
