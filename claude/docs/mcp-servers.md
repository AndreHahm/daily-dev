# MCP Servers

The MCP servers configured in [`../mcp.json`](../mcp.json). They are optional: no Daily-Dev skill requires them, and setup does not install them.

## Using the Config

Load it for one session:

```bash
claude --mcp-config claude/mcp.json
```

Or copy it to a project root as `.mcp.json` to make the servers available to everyone working in that project. Claude Code asks for approval before it starts project-scoped servers.

Run `/mcp` in Claude Code to check which servers are connected.

## Servers

| Server | Purpose | Runs via | Needs |
|---|---|---|---|
| `context7` | Current library and framework documentation | `npx @upstash/context7-mcp` | Node.js. No API key; a key only raises the rate limit. |
| `gitnexus` | Code-intelligence graph of the repository (symbols, dependencies, impact) | `npx gitnexus@latest mcp` | Node.js. Index the repository once with `npx gitnexus@latest analyze`. |
| `serena` | Symbol-level code navigation and editing through language servers | `uvx` from the Serena Git repository, `claude-code` context, current directory as project | `uv`. The first start clones and builds Serena, so it can be slow; raise `MCP_TIMEOUT` (e.g. `60000`) if the connection times out. |
| `linear` | Linear issues, projects, and comments | `npx mcp-remote https://mcp.linear.app/mcp` | Node.js. Opens a browser for Linear sign-in (OAuth) on first use. |
| `notion` | Notion pages and databases | `npx @notionhq/notion-mcp-server` | Node.js and a Notion integration secret in `NOTION_TOKEN` (`ntn_…`). Share the pages the integration should see with it in Notion. |
| `chrome-devtools` | Drive and inspect a Chrome browser (DOM, console, network, performance) | `npx chrome-devtools-mcp@latest` | Node.js and a local Chrome installation. |

## Secrets

Only `notion` needs a secret. The config reads it from the environment (`${NOTION_TOKEN}`), so export it in your shell profile instead of writing the value into the file:

```bash
export NOTION_TOKEN="ntn_..."
```
