# Release and registry checklist

The GitHub repository is the canonical source. The [example registry manifest](registry/server.example.json) is preparation, **not an active registry listing**.

1. Run `python -m unittest discover -v`, `python -m build` and `python -m twine check dist/*` in a clean environment. Test the installed CLI and MCP stdio connection. Verify real public transport.
2. Confirm package name ownership on PyPI. Use [PyPI pending Trusted Publishing](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) and an approved GitHub Actions release environment; never store a long-lived token. No PyPI publication is configured yet.
3. Tag exact tested source and publish GitHub release notes.
4. After the package is published and independently installable on PyPI, test the default package command with `--mcp`. Validate registry schema and ownership marker. Copy the example manifest to `server.json` only when the package and version actually exist.
5. Authenticate to the [official MCP Registry](https://registry.modelcontextprotocol.io/) as repository owner and use its official publisher. Read back the live entry.
6. Submit the real working install route to relevant directories; do not claim approval before it exists.

See [official requirements](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/server-json/official-registry-requirements.md).

## Directory indexing

The root `glama.json` identifies the public repository maintainer; the Dockerfile provides a non-root stdio installation. Submit through Glama's documented Add MCP Server flow and verify the actual listing before adding a directory badge or submitting to lists that require it. The manifest is not a listing receipt.
