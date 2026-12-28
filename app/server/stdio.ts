/** Bridges MCP over stdio to the running server, for clients that only start local commands (Claude Desktop chat). */
import {StreamableHTTPClientTransport} from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import {StdioServerTransport} from '@modelcontextprotocol/sdk/server/stdio.js';

const http = new StreamableHTTPClientTransport(new URL(`http://127.0.0.1:${process.env.A2UI_PORT ?? 8780}/mcp`));
const stdio = new StdioServerTransport();

stdio.onmessage = message => {
  http.send(message).catch((error: Error) => {
    console.error(error.message);
    if ('id' in message && 'method' in message) {
      void stdio.send({jsonrpc: '2.0', id: message.id, error: {code: -32000, message: `a2ui server: ${error.message}`}});
    }
  });
};
http.onmessage = message => void stdio.send(message);
http.onerror = error => console.error(error.message);
process.stdin.on('end', () => process.exit(0));

await http.start();
await stdio.start();
