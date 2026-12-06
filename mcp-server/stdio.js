import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { createServer, info } from "./server.js";

await createServer().connect(new StdioServerTransport());
console.error(`aicode-tools (stdio) siap. ROOT=${info.ROOT} READ_ONLY=${info.READ_ONLY}`);

