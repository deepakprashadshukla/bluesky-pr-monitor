# Changelog

## 0.1.1 — GitHub alpha release

- Local Markdown review reports alongside default JSON.
- Detect edited requests using hashed post content; migrate old state files without retaining post bodies.
- Validate state/configuration and reject unknown keys instead of silently ignoring them.
- Build, metadata check and installed CLI tests on Python 3.10 and 3.13.

## 0.1.0 — initial public release

- Public feed discovery, configurable accounts and topics, explicit authenticated indexed search, and bounded Jetstream sampling.
- Read-only local MCP server with bounded page limits and optional email-only filtering for explicitly invited editorial responses.
- Local monitoring at 30- or 60-minute intervals with state-file deduplication.
- Explicit source coverage, error reporting, age filtering and original post URLs.
- Installable Python package with CLI and MCP commands; original source entry points remain available.
- MIT licence, contributor guide, security policy and reproducible test documentation.

Indexed search may require authentication; public feed and streaming coverage are intentionally bounded. No automatic outreach, paid search provider or contact enrichment.
