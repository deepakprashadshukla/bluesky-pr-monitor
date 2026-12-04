# Contributing

Thank you for helping improve this tool. Start with a focused [issue](https://github.com/deepakprashadshukla/bluesky-pr-monitor/issues) describing the problem, source coverage, expected behaviour and a reproducible example. Do not paste credentials, private customer data or raw contact lists.

Python 3.10+. Clone the repository, create an isolated virtual environment, then run:

```bash
python -m pip install -e .
python -m unittest discover -v
python monitor.py --demo
```

Use synthetic fixtures for regression tests. For API work, report the tested endpoint or authorised route, date and bounded parameters. Distinguish zero matches from failures and transport success from qualification.

Keep pull requests small, reviewable and read-only. Respect source terms, rate limits and data minimisation. Never automate outreach or add bulk contact harvesting. Original code contributions are MIT-licensed.
