import express from "express";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { createServer, info } from "./server.js";

const SECRET = process.env.MCP_SECRET;
if (!SECRET) {
  throw new Error("Isi MCP_SECRET dulu (contoh: export MCP_SECRET=$(openssl rand -hex 16))");
}

const PORT = Number(process.env.PORT || 3000);
const BASE = `/${SECRET}`;
const MCP_PATH = `${BASE}/mcp`;

const app = express();

// Log semua request (secret disamarkan jadi ***)
app.use((req, res, next) => {
  const url = req.originalUrl.split(SECRET).join("***");
  const started = Date.now();
  res.on("finish", () => {
    console.error(
      `${new Date().toISOString()} ${req.method} ${url} -> ${res.statusCode} (${Date.now() - started}ms)`
    );
  });
  next();
});

app.use(express.json({ limit: "5mb" }));

// Cek cepat dari browser/curl: GET /<SECRET>/health
app.get(`${BASE}/health`, (req, res) => {
  res.json({ ok: true, root: info.ROOT, readOnly: info.READ_ONLY });
});

// Endpoint MCP (stateless: server baru untuk setiap request)
app.post(MCP_PATH, async (req, res) => {
  try {
    const server = createServer();
    const transport = new StreamableHTTPServerTransport({ sessionIdGenerator: undefined });
    res.on("close", () => {
      transport.close();
      server.close();
    });
    await server.connect(transport);
    await transport.handleRequest(req, res, req.body);
  } catch (e) {
    console.error("MCP error:", e);
    if (!res.headersSent) {
      res.status(500).json({
        jsonrpc: "2.0",
        error: { code: -32603, message: "Internal server error" },
        id: null,
      });
    }
  }
});

// GET/DELETE tidak dipakai pada mode stateless
app.all(MCP_PATH, (req, res) => {
  res.status(405).set("Allow", "POST").json({
    jsonrpc: "2.0",
    error: { code: -32000, message: "Method not allowed" },
    id: null,
  });
});

// Sisanya (mis. /.well-known/oauth-*) -> 404 JSON, tercatat di log
app.use((req, res) => {
  res.status(404).json({ error: "not_found" });
});

app.listen(PORT, () => {
  console.error(`MCP HTTP di port ${PORT} | ROOT=${info.ROOT} READ_ONLY=${info.READ_ONLY}`);
});

