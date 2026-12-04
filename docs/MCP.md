# Connect a local MCP client

Install the package in its own virtual environment from GitHub, then use the executable's absolute path in your MCP client's local stdio server configuration.

```bash
python -m pip install "git+https://github.com/deepakprashadshukla/bluesky-pr-monitor.git@v0.1.1"
bluesky-pr-monitor --demo
```

A common local MCP configuration shape (replace the path):

```json
{
  "mcpServers": {
    "bluesky-pr-monitor": {
      "command": "/absolute/path/to/.venv/bin/bluesky-pr-monitor-mcp",
      "args": []
    }
  }
}
```

For clients that can launch `uvx`:

```json
{
  "mcpServers": {
    "bluesky-pr-monitor": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/deepakprashadshukla/bluesky-pr-monitor.git@v0.1.1", "bluesky-pr-monitor", "--mcp"]
    }
  }
}
```

Configuration support varies by client and operating system. Local stdio tools are not automatically installed in ChatGPT by a link. The `search_opportunities` tool accepts topics, exact queries, source, lookback, page limits and `email_only`. It returns unverified leads and explicit transport errors.

Example: `{"queries":["#journorequest"],"source":"feeds","hours":48,"email_only":true,"limit":30,"pages":1}`.

Public source feeds need no account. For indexed search configure your own credentials securely in the client's local environment if required. Do not paste them into prompts or committed config files. For Jetstream support install the `stream` extra from the source distribution. See the [README](../README.md) for limitations.
