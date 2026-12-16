# MCP Servers

The MCP servers defined in [`../mcp.json`](../mcp.json). They are optional: no Daily-Dev skill requires them. `daily-dev install` and `daily-dev update` install them for both editions, but only the servers that a settings layer enables; Step 10 of the [Claude](../SETUP.md#step-10-mcp-servers) and [Codex](../../codex/SETUP.md#step-10-mcp-servers) setup is the manual path.

## Enabling a Server

Each server has a setting `mcpServers.<name>.enabled`, `false` by default. Set it with `/dd-config` (Claude Code) or `$dd-config` (Codex) inside the repository, or for a user install with `~/.daily-dev/bin/dd-config set mcpServers.<name>.enabled true --layer user` run from your home folder, then run the update (`daily-dev update`), which installs newly enabled servers and removes the ones Daily-Dev installed that are no longer enabled. `daily-dev install` also asks which servers to enable and writes the answer to that layer. The layer that decides:

- **Repository install:** the team layer, `.daily-dev.json` at the repository root, decides. Claude Code gets the servers in the tracked `.mcp.json`, Codex as `[mcp_servers]` tables in the tracked `.codex/config.toml`, so every teammate shares the same list.
- **User install:** the user layer, the `settings` object of `~/.daily-dev/config.json`, decides. Claude Code gets them at user scope (`claude mcp add-json -s user`), Codex in `~/.codex/config.toml`.

In a repository install, the team's settings decide every server they mention: `true` writes it with Daily-Dev's definition and `false` removes it, whoever added it, while a server they do not mention stays as it is. A value from your user settings never reaches the shared file. In a user install, Daily-Dev records the servers it added and only ever changes those, so a server of the same name that you added yourself stays as it is.

Claude Code asks each user to approve the servers in a project's `.mcp.json` before it starts them, and Codex starts a project's servers only once the project is trusted. Run `/mcp` in Claude Code, or `codex mcp list`, to check which servers are configured.

To try the servers for one Claude Code session without installing them, run `claude --mcp-config ~/.daily-dev/repo/claude/mcp.json`.

## Servers

| Server | Purpose | Runs via | Needs |
|---|---|---|---|
| `context7` | Current library and framework documentation | Hosted, `https://mcp.context7.com/mcp` | Nothing. A key only raises the rate limit. |
| `gitnexus` | Code-intelligence graph of the repository (symbols, dependencies, impact) | `npx gitnexus@latest mcp` | Node.js. Index the repository once with `npx gitnexus@latest analyze`. |
| `serena` | Symbol-level code navigation and editing through language servers | `uvx` from the Serena Git repository, with the project found from the working directory (`claude-code` context for Claude Code, `codex` for Codex) | `uv`. The first start clones and builds Serena, so it can be slow; raise `MCP_TIMEOUT` (e.g. `60000`) in Claude Code or `startup_timeout_sec` in Codex if the connection times out. |
| `linear` | Linear issues, projects, and comments | Hosted, `https://mcp.linear.app/mcp` | An OAuth sign-in on first use. |
| `notion` | Notion pages and databases | Hosted, `https://mcp.notion.com/mcp` | An OAuth sign-in on first use. The pages you can reach are the ones your Notion account can. |
| `chrome-devtools` | Drive and inspect a Chrome browser (DOM, console, network, performance) | `npx chrome-devtools-mcp@latest` | Node.js and a local Chrome installation. |

## Secrets

No file Daily-Dev writes holds a secret, which is why the server list is safe to commit:

- **OAuth instead of tokens.** `linear` and `notion` sign in with OAuth. Sign in with `claude mcp login <name>` or `/mcp` in Claude Code, and with `codex mcp login <name>` in Codex. Each harness keeps the tokens in its own credential store, per user, so every teammate signs in for themselves.
- **Variable names instead of values.** A server that needs a key names an environment variable rather than holding its value: `${VAR}` in `env`, `args`, or `headers` for Claude Code, which expands it when it starts the server, and `env_vars`, `bearer_token_env_var`, or `env_http_headers` for Codex. Export the value in your shell profile; Codex also reads `~/.codex/.env`.
- **Never a literal.** Do not write a key into `mcp.json`, `.mcp.json`, `config.toml`, or a setting, and do not use `codex mcp add --env KEY=VALUE`, which stores the value in the file.

Checked 2026-12-15 against Claude Code 2.1.325 (`claude mcp --help`, its docs on `.mcp.json` variable expansion and project-server approval), codex-cli 0.173.0 (`codex mcp --help`, its config schema and source at `rust-v0.173.0`), and Serena's client docs (`--project-from-cwd`, the `codex` context).
