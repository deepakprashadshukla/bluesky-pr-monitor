"""Compatibility entry point for the original dependency-free CLI."""
from bluesky_pr_monitor.core import *  # noqa: F403
from bluesky_pr_monitor.core import main

if __name__ == "__main__":
    raise SystemExit(main())
