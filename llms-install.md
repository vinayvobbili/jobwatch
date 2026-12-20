# Installing the jobwatch MCP server (for AI agents such as Cline)

jobwatch is a local MCP server over stdio. It watches the job boards of companies you name, ranks new roles and tracks
applications. It needs no API key and no account, and the person reviews and submits every application.

1. Check that [uv](https://docs.astral.sh/uv/) is installed: `uv --version`. If it isn't, install it as its
   documentation says.
2. Add this server to the MCP settings file, keeping the servers already there. Edit the file once, in place; don't
   write a new settings file in the current folder. Where it is:
   - Cline CLI: `~/.cline/data/settings/cline_mcp_settings.json` (create it if it doesn't exist).
   - Cline in VS Code: the MCP Servers button, then "Configure MCP Servers", which opens the file.

```json
{
  "mcpServers": {
    "jobwatch": {
      "command": "uvx",
      "args": ["--from", "jobwatch", "jobwatch-mcp"]
    }
  }
}
```

3. The watchlist is optional to start. By default it is `./jobwatch.yaml` or `~/.config/jobwatch/config.yaml`; if the
   person keeps it elsewhere, ask where and add `"env": {"JOBWATCH_CONFIG": "/full/path/to/jobwatch.yaml"}` to the
   server.
4. Check it: call the `read_profile` tool of the `jobwatch` server. If the tool isn't listed yet, say so and ask the
   person to restart Cline; don't write the settings again.

Don't create, open or move anything in the person's job-search folders while installing.
