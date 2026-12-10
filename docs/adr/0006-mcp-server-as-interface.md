# The agent is an MCP server; the LLM belongs to the client

Fleet Intelligence exposes its tools as an MCP server instead of shipping its own chat app. The Fleet Manager uses whatever MCP client they already have (Claude Desktop, Claude Code, Cursor), so the project needs no LLM API key to be used, and the same tools work in any client. Tools return structured data for the client to render; the Equivalent Annual Cost curve and other general analyses also come back as pre-rendered charts, so they look the same everywhere.

## Considered Options

- **Streamlit chat app**: easier to show in a GIF, but it means owning the LLM call, the key and the UI.

## Consequences

Evaluation runs in two tiers: deterministic tests of every tool run in CI on every push with no key; LLM evaluations (does the agent pick the right tool and answer correctly) run on demand or nightly using an API key stored as a GitHub Actions secret. For people without an MCP client, the README shows a recorded session, and `make demo` replays a scripted conversation against the real tools in the terminal.
