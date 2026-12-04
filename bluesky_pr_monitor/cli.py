"""Installed CLI and MCP launcher."""
import sys
from .core import main as cli_main

def main():
    if sys.argv[1:] == ["--mcp"]:
        from .server import main as mcp_main
        mcp_main()
        return 0
    return cli_main()
