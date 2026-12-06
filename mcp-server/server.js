import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import fs from "node:fs/promises";
import path from "node:path";
import { execFile, exec } from "node:child_process";
import { promisify } from "node:util";

const execFileP = promisify(execFile);
const execP = promisify(exec);

// Root workspace: tool dikunci ke folder ini
const ROOT = path.resolve(process.env.WORKSPACE_ROOT || process.cwd());
const READ_ONLY = process.env.READ_ONLY === "1";
const MAX_OUT = 20000;
const IGNORE = new Set(["node_modules", ".git", "dist", "build", ".next"]);

function safe(p = ".") {
  const full = path.resolve(ROOT, p);
  if (full !== ROOT && !full.startsWith(ROOT + path.sep)) {
    throw new Error("Path di luar workspace: " + p);
  }
  return full;
}

const clip = (s) =>
  s.length > MAX_OUT
    ? s.slice(0, MAX_OUT) + `\n...[dipotong, ${s.length - MAX_OUT} karakter lagi]`
    : s;

const ok = (t) => ({ content: [{ type: "text", text: clip(String(t)) }] });
const fail = (e) => ({
  isError: true,
  content: [{ type: "text", text: "Error: " + (e.message || e) }],
});
const wrap = (fn) => async (args) => {
  try {
    return ok(await fn(args));
  } catch (e) {
    return fail(e);
  }
};
const needWrite = () => {
  if (READ_ONLY) throw new Error("Server dalam mode READ_ONLY");
};

export function createServer() {
  const server = new McpServer({ name: "aicode-tools", version: "1.0.0" });

  // 1. list_dir
  server.tool(
    "list_dir",
    "Daftar isi folder (rekursif sampai depth tertentu, node_modules/.git diabaikan)",
    { path: z.string().default("."), depth: z.number().int().min(1).max(6).default(2) },
    wrap(async ({ path: p, depth }) => {
      const out = [];
      async function walk(dir, level) {
        const items = await fs.readdir(dir, { withFileTypes: true });
        items.sort((a, b) => a.name.localeCompare(b.name));
        for (const it of items) {
          if (IGNORE.has(it.name)) continue;
          const rel = path.relative(ROOT, path.join(dir, it.name));
          out.push(it.isDirectory() ? rel + "/" : rel);
          if (it.isDirectory() && level < depth) await walk(path.join(dir, it.name), level + 1);
        }
      }
      await walk(safe(p), 1);
      return out.join("\n") || "(kosong)";
    })
  );

  // 2. read_file
  server.tool(
    "read_file",
    "Baca file dengan nomor baris. Pakai start_line/end_line untuk file besar",
    {
      path: z.string(),
      start_line: z.number().int().min(1).optional(),
      end_line: z.number().int().min(1).optional(),
    },
    wrap(async ({ path: p, start_line, end_line }) => {
      const text = await fs.readFile(safe(p), "utf8");
      const lines = text.split("\n");
      const s = (start_line || 1) - 1;
      const e = end_line || lines.length;
      return lines
        .slice(s, e)
        .map((l, i) => `${s + i + 1}\t${l}`)
        .join("\n");
    })
  );

  // 3. grep
  server.tool(
    "grep",
    "Cari teks/regex di seluruh proyek (pakai ripgrep, fallback ke grep)",
    {
      pattern: z.string(),
      path: z.string().default("."),
      glob: z.string().optional().describe("Contoh: *.js"),
      ignore_case: z.boolean().default(false),
    },
    wrap(async ({ pattern, path: p, glob, ignore_case }) => {
      const target = safe(p);
      const runIt = async (cmd, args) => {
        try {
          const { stdout } = await execFileP(cmd, args, {
            cwd: ROOT,
            maxBuffer: 5 * 1024 * 1024,
          });
          return stdout;
        } catch (e) {
          if (e.code === 1) return ""; // tidak ada hasil
          throw e;
        }
      };
      let out;
      try {
        const args = ["-n", "--no-heading", "-m", "200"];
        if (ignore_case) args.push("-i");
        if (glob) args.push("-g", glob);
        args.push("-e", pattern, target);
        out = await runIt("rg", args);
      } catch (e) {
        if (e.code !== "ENOENT") throw e;
        const args = ["-rnE", "--exclude-dir=node_modules", "--exclude-dir=.git"];
        if (ignore_case) args.push("-i");
        if (glob) args.push("--include=" + glob);
        args.push("-e", pattern, target);
        out = await runIt("grep", args);
      }
      return out.replaceAll(ROOT + path.sep, "") || "(tidak ada hasil)";
    })
  );

  // 4. find_files
  server.tool(
    "find_files",
    "Cari file berdasarkan nama (pola, contoh: *.cjs)",
    { name: z.string(), path: z.string().default(".") },
    wrap(async ({ name, path: p }) => {
      const { stdout } = await execFileP(
        "find",
        [safe(p), "-name", name, "-not", "-path", "*/node_modules/*", "-not", "-path", "*/.git/*"],
        { cwd: ROOT, maxBuffer: 5 * 1024 * 1024 }
      );
      return stdout.replaceAll(ROOT + path.sep, "").trim() || "(tidak ada hasil)";
    })
  );

  // 5. edit_file (patch minimalis, hemat token)
  server.tool(
    "edit_file",
    "Ganti teks di file. old_str harus cocok persis dan unik (kecuali replace_all)",
    {
      path: z.string(),
      old_str: z.string().min(1),
      new_str: z.string(),
      replace_all: z.boolean().default(false),
    },
    wrap(async ({ path: p, old_str, new_str, replace_all }) => {
      needWrite();
      const full = safe(p);
      const text = await fs.readFile(full, "utf8");
      const count = text.split(old_str).length - 1;
      if (count === 0) throw new Error("old_str tidak ditemukan");
      if (count > 1 && !replace_all) {
        throw new Error(`old_str muncul ${count}x, perluas konteks atau pakai replace_all`);
      }
      const next = replace_all
        ? text.split(old_str).join(new_str)
        : text.replace(old_str, () => new_str);
      await fs.writeFile(full, next);
      return `OK: ${replace_all ? count : 1} penggantian di ${p}`;
    })
  );

  // 6. write_file
  server.tool(
    "write_file",
    "Buat file baru atau timpa seluruh isi file (folder dibuat otomatis)",
    { path: z.string(), content: z.string() },
    wrap(async ({ path: p, content }) => {
      needWrite();
      const full = safe(p);
      await fs.mkdir(path.dirname(full), { recursive: true });
      await fs.writeFile(full, content);
      return `OK: ${content.length} karakter ditulis ke ${p}`;
    })
  );

  // 7. delete_path
  server.tool(
    "delete_path",
    "Hapus file atau folder",
    { path: z.string() },
    wrap(async ({ path: p }) => {
      needWrite();
      const full = safe(p);
      if (full === ROOT) throw new Error("Tidak boleh menghapus root workspace");
      await fs.rm(full, { recursive: true, force: true });
      return "OK: dihapus " + p;
    })
  );

  // 8. run_command
  server.tool(
    "run_command",
    "Jalankan perintah shell di root proyek (npm, git, node, test, dll)",
    { command: z.string(), timeout_sec: z.number().int().min(1).max(300).default(60) },
    wrap(async ({ command, timeout_sec }) => {
      needWrite();
      try {
        const { stdout, stderr } = await execP(command, {
          cwd: ROOT,
          timeout: timeout_sec * 1000,
          maxBuffer: 5 * 1024 * 1024,
        });
        return `exit 0\n${stdout}${stderr ? "\n[stderr]\n" + stderr : ""}`;
      } catch (e) {
        return `exit ${e.code ?? "?"}${e.killed ? " (timeout)" : ""}\n${e.stdout || ""}\n[stderr]\n${e.stderr || e.message}`;
      }
    })
  );

  return server;
}

export const info = { ROOT, READ_ONLY };

