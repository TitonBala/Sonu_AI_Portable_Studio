# MCP servers and skills

## Recommended free MCP servers (chosen for a coding agent)

| Server | Job | Package (pinned) | License | Key needed | Status in this build |
|---|---|---|---|---|---|
| Context7 | Current library docs, version-specific | `@upstash/context7-mcp@4.9.20` | MIT | No (optional free key for higher limits) | **Enabled by default.** Started and returned live React docs IDs. |
| Filesystem | Read/write inside the open project folder | `@modelcontextprotocol/server-filesystem@2026.8.31` | "SEE LICENSE IN LICENSE" (check before redistribution) | No | **Enabled by default.** 14 tools; read outside the folder was refused. |
| Playwright | Browser testing of web pages | `@playwright/mcp@0.0.88` | Apache-2.0 | No | Off by default. Downloads browsers on first use. **Not verified.** |
| GitHub (github/github-mcp-server) | Issues, pull requests, repository content | remote HTTP endpoint | MIT | Yes (a token with the narrowest scope) | **Not runnable yet**: needs HTTP transport and a token. Planned. |

Skipped on purpose: Sequential Thinking (adds cost, the model already reasons), Git and Fetch (the agent's own tools cover them), and Supabase/Exa/Firecrawl (paid or need accounts).

Sources used for the choice: Corsair "Best MCP Servers in 2026", octomind "Best MCP Servers for Coding Agents in 2026", betterclaw "Best MCP Servers for Coding Agents (2026)". Versions and licenses were checked with `npm view`.

## Requirements
- **Node.js LTS on the PC** (npx starts the servers). This is a third-party prerequisite. It is NOT bundled yet. If it is missing, the MCP page shows "Install Node.js LTS".
- Filesystem 2026.8.31 was tested on Node 20. Newer 2.x releases need Node 24+, so the version is pinned.
- Internet is needed the first time npx downloads a package.

## Configuration
`Config/mcp_servers.json` is created on first run from `packaging/mcp_servers.default.json`. Edit it to enable or disable servers.
- Secrets are never written to the file. Use `optional_env` / `required_env` to name variables, and set them in Windows (for example `CONTEXT7_API_KEY`).
- `{workspace}` is replaced with the open project folder.

## Behaviour
- When a project opens, the enabled servers start in the background. The MCP page shows each state: running, failed (with its real error), missing Node, or missing environment variable.
- A server that fails does not stop the others.
- Closing the studio stops all server processes.

## Skills
Skills are markdown files in `app/skills/library/`. Each file has a front-matter header (`name`, `description`, `roles`). The agent roles load the skills that match their role.
Included: `safe-editing`, `debugging`, `testing`, `code-review`, `build-and-packaging`, `web-stack`. They are written for this project and carry no third-party license.

## Current limits (honest)
- The MCP client and the skills are built and tested, but **the AI agent that calls them is not built yet** (it needs a loaded model). The studio can start servers and show their tools.
- Tool results are returned with `isError` set when a tool fails. The agent must check it. A tool error is not an exception.
