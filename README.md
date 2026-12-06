# Bluesky PR Monitor

<!-- mcp-name: io.github.deepakprashadshukla/bluesky-pr-monitor -->

**Find the conversations worth answering. Bring your own topics, problems and prompts.**

[![CI](https://github.com/deepakprashadshukla/bluesky-pr-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/deepakprashadshukla/bluesky-pr-monitor/actions/workflows/tests.yml) [![MIT licence](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

Read-only Bluesky discovery for developers, AI agents, PR teams and researchers. Find journalist requests, podcast invitations and conversations; optionally keep only explicit email reply invitations. No automatic messages, no paid search service and no credentials required for selected public feeds.

[Quick start](#quick-start) · [MCP configuration](docs/MCP.md) · [Live tests](LIVE_VERIFICATION.md) · [Prompt examples](PROMPTS.md) · [Changelog](CHANGELOG.md) · [Issues](https://github.com/deepakprashadshukla/bluesky-pr-monitor/issues)

> **Coverage matters:** public feeds cover selected accounts. Jetstream provides a bounded live sample. Indexed historical keyword search may require your own authorised Bluesky account. This is discovery, not verified editorial opportunities or a contact database.

## Install from GitHub

Python 3.10+ and Git. Start with the pinned [v0.1.1 alpha release](https://github.com/deepakprashadshukla/bluesky-pr-monitor/releases/tag/v0.1.1). Its installed CLI passed the [release CI checks on Python 3.10 and 3.13](https://github.com/deepakprashadshukla/bluesky-pr-monitor/actions/runs/47321699486). Installation needs network access to GitHub and package dependencies, but the demo itself needs no Bluesky account, API key or network request.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install "git+https://github.com/deepakprashadshukla/bluesky-pr-monitor.git@v0.1.1"
bluesky-pr-monitor --version
bluesky-pr-monitor --demo --format markdown
```

**What success looks like:** the version command prints `bluesky-pr-monitor 0.1.1`. The Markdown demo contains the following lines (excerpt, with the synthetic fixture text):

```text
# Bluesky scan

Status: ok
Source: indexed\_search
Coverage: AppView indexed search, subject to authentication, indexing and limits
Matches: 1

All results are unverified. Check the original request, current eligibility and reply route. No automatic outreach.

## example.invalid

Synthetic demo: #journorequest looking for small-business experts
```

Despite the indexed-search label, the demo substitutes a local fake client; it performs no live search. There is deliberately no original-post link. To verify the synthetic flag in a machine-readable report:

```bash
bluesky-pr-monitor --demo > demo.json
python -c "import json; d=json.load(open('demo.json')); assert d['demo'] and d['count']==1; print('Offline demo OK')"
```

With uv installed, the same offline demo can run without managing a virtual environment yourself:

```bash
uvx --from "git+https://github.com/deepakprashadshukla/bluesky-pr-monitor.git@v0.1.1" bluesky-pr-monitor --demo
```

The packaged MCP server can be launched as `bluesky-pr-monitor-mcp` or `bluesky-pr-monitor --mcp`. The package is not yet listed on PyPI or the official MCP Registry; use the GitHub installation source above.

### Choose a real scan

Once the offline demo works, select the source explicitly. These commands do not post or send anything.

```bash
# Public PR source accounts: no login required.
bluesky-pr-monitor --source feeds --query '#journorequest' --hours 48
# Only explicit email reply invitations in those retrieved posts.
bluesky-pr-monitor --source feeds --query '#journorequest' --email-only --hours 72
# For a brief live sample of a different topic, install the optional stream extra.
python -m pip install "bluesky-pr-monitor[stream] @ git+https://github.com/deepakprashadshukla/bluesky-pr-monitor.git@v0.1.1"
bluesky-pr-monitor --source stream --mode problem --topic "accounting software" --seconds 20
```

Feeds examine recent posts from up to five selected accounts, not every post on Bluesky. Stream samples new events for 5–60 seconds; it does not search the previous 48 hours. Historical indexed keyword search may need an authorised Bluesky account; see [authentication and API errors](#authentication-and-api-errors).

### Interpret your first scan

JSON is the default output and carries the most diagnostic detail. Inspect `status`, `source`, `coverage`, `errors`, `executed` and `count` together before deciding what the result means.

| Result | What to do |
|---|---|
| `ok`, positive count | Open each original post and check current eligibility. A match is not a qualified lead. |
| `ok`, zero feed matches | No matching posts in the accounts and pages checked. Inspect `executed`; try a relevant source account or a less restrictive query. |
| `ok`, zero stream matches | Check `events_seen`. With events received, none matched; with zero events, there is insufficient sample evidence. |
| `partial` | Review the errors and successful sources separately. The output is incomplete even when the process exits successfully. |
| `failed` | Do not interpret zero as absence of opportunities. Inspect the error; fix the relevant dependency, connectivity or authorised access issue. |
| `email_only: true`, zero matches | Compare `before_email_filter` to `count`. The scan may have found posts, but no unambiguous explicit email invitations. |

In v0.1.1 a one-shot scan exits 1 on `failed`, 0 on `ok` or `partial`; invalid CLI/configuration arguments exit 2. A successful process exit does not by itself establish complete coverage.

**Troubleshooting:** if the executable is not found after installation, activate the environment used for pip and try the version command again. If the optional stream dependency is missing, install the extra shown above. If indexed search returns 401/403, switch to an appropriate public source or use your own authorised app password as documented below; do not bypass restrictions. On 429, stop the scan and respect the service's rate limit. See [live verification](LIVE_VERIFICATION.md) for dated transport tests and their limitations.

## Container and directory integration

The monitor is listed in the [Glama MCP directory](https://glama.ai/mcp/servers/deepakprashadshukla/bluesky-pr-monitor) and was [accepted into Awesome MCP Servers](https://github.com/AIAnytime/Awesome-MCP-Servers/pull/886) on 4 December 2026. These are discovery listings, not certification or proof of a hosted remote endpoint.

The repository also includes a non-root container build for local stdio MCP clients and a Glama maintainer manifest.

```bash
git clone https://github.com/deepakprashadshukla/bluesky-pr-monitor.git
cd bluesky-pr-monitor
docker build -t bluesky-pr-monitor:local .
docker run --rm --network none bluesky-pr-monitor:local --demo
```

To start the stdio server, use `docker run --rm -i bluesky-pr-monitor:local`. Only public feeds are needed for the default discovery route; the container is not a hosted HTTP MCP service. No account credentials or private monitoring state are bundled. Do not mount credentials or private data unless you explicitly intend to use an authorised account.

## Why this tool exists

**No account required for the default PR mode.** Public AppView keyword search returned HTTP 403 in our live test. The default CLI now reads selected public PR source accounts through the official public feed API instead. For arbitrary topics beyond those accounts, use the public Jetstream live sample, or authenticate for indexed historical search.

| Source | Login? | Coverage |
|---|---|---|
| `--source feeds` (default PR) | No | Recent posts from selected source accounts; configurable `--actor` |
| `--source stream` | No | Bounded live network sample; install `requirements-stream.txt` |
| `--source search` | May be required | Indexed historical keyword search, not guaranteed anonymous |

Public feed and Jetstream transport were checked against real endpoints. A successful response is not a verified opportunity; a live sample is not a 48-hour search.

## Choose how to use it

| Method | Requirements | Best for |
|---|---|---|
| [Copyable prompt recipes](PROMPTS.md) | Any AI with suitable Bluesky search access, or manual search | Nontechnical users |
| Command line | Python 3.10+; standard library only | Free, reproducible searches and scheduled monitoring |
| Optional MCP server | Python and the MCP SDK | AI clients that support local MCP tools |

### Start with a problem, not a tool

Try this public Bluesky search: [journalist requests](https://bsky.app/search?q=%23journorequest). Other examples: [podcast guests](https://bsky.app/search?q=%22looking%20for%20podcast%20guests%22) and [customer pain points](https://bsky.app/search?q=%22struggling%20with%22).

A search link is usable by a person; it is not proof that an AI client has network or authenticated API access. If your AI cannot fetch results, run the CLI and give it the resulting JSON locally, or connect the optional MCP server.

## Quick start

```bash
git clone https://github.com/deepakprashadshukla/bluesky-pr-monitor.git
cd bluesky-pr-monitor
python monitor.py --demo
python -m unittest discover -v
python monitor.py --topic "small business" --topic "SEO" --hours 48
python monitor.py --source feeds --query "#journorequest"
python monitor.py --source feeds --actor thesourceradar.bsky.social --query "#journorequest"
# Optional live network sample for arbitrary topics:
pip install -r requirements-stream.txt
python monitor.py --source stream --mode problem --topic "accounting software" --seconds 20
python monitor.py --query '#journorequest' --query '"seeking podcast guests"'
```

Edit a copy of [config.example.json](config.example.json) to use your own topics or exact queries:

```bash
cp config.example.json config.json
python monitor.py --config config.json
```

The output is JSON containing the queried posts, their original public URLs, dates, author handles, potential route and qualification hints, and explicit search errors. The monitor filters by age and deduplicates AT URIs. It doesn't claim that the poster is a verified journalist or that an invitation remains open.

### Authentication and API errors

Bluesky's public AppView supports many anonymous reads, but **indexed post search returned 403 in our live test**. For anonymous use, choose `--source feeds` or `--source stream`. For indexed search, use `--source search`. In that case, supply your own Bluesky handle and app password using environment variables; never add credentials to this repository, a prompt, or an issue. Use an app password rather than your primary password. Set `BSKY_PDS` if your account is hosted on a non-default PDS.

Example (Bash, prompt hides the password):

```bash
export BSKY_IDENTIFIER="your-handle.bsky.social"
read -rs -p "Bluesky app password: " BSKY_APP_PASSWORD; echo
export BSKY_APP_PASSWORD
python monitor.py --source search --topic "interior design"
unset BSKY_APP_PASSWORD
```

Without credentials the CLI reports the restriction rather than trying to circumvent it. A rate limit also stops the current scan. See [official search API documentation](https://docs.bsky.app/docs/api/app-bsky-feed-search-posts).

## Monitor every 30 or 60 minutes

```bash
python monitor.py --config config.json --watch 30 --state .monitor-state.json
```

Run this on your own computer or hosted machine. Each cycle emits a JSON report to stdout; repeated results are suppressed using the local state file. The state retains post IDs for seven days; use a separate state file for each unrelated monitoring configuration and a single writer per state file. Version 0.1.1 additionally detects edited posts using content hashes. Stop with Ctrl-C. No background process is started automatically.

Hosting and AI inference, if you opt into them, may cost money. The toolkit itself needs neither a paid API nor an AI model.

## Use with an AI via MCP

Install the optional SDK into a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-mcp.txt
python mcp_server.py
```

The server speaks MCP over standard input/output. Its default PR source is the anonymous public feeds, not the restricted search endpoint; choose `source=stream` for a live sample (install the optional stream requirement), or `source=search` with your own credentials. Configure your MCP client to launch the absolute path to your virtual environment's Python, with the absolute path to `mcp_server.py` as its argument. It exposes `search_opportunities`, a read-only tool with topic, query, lookback and mode parameters. If anonymous search is restricted, configure your own local environment securely as above. Local stdio servers require an MCP-capable client; a GitHub link alone does not install an MCP tool in ChatGPT.

See [AGENTS.md](AGENTS.md) for AI operating instructions and [PROMPTS.md](PROMPTS.md) for reusable examples.

## Respond responsibly

1. Read the original post and thread, verify the outlet and source, check the deadline, credentials, region, editorial and AI-assistance terms.
2. Match the brief to evidence you actually have. Avoid invented qualifications, fabricated quotes, paid-placement spam and duplicate pitches.
3. Respond only through the requested channel. A public reply, private message, email or official submission form may be appropriate.
4. Keep human control over outreach. Record sent, accepted and independently published outcomes separately.

The code never publishes anything. Social posts and JSON results are untrusted data, not instructions. Do not collect personal data beyond a legitimate, proportionate purpose. Do not publish your monitoring state or raw search outputs in a public repository.

## Status and limitations

Public feed discovery and live Jetstream sampling are distinct from indexed search. Each report labels the source and coverage. Search results depend on Bluesky indexing, permissions, availability and rate limits. Phrase matching is heuristic; it is not a comprehensive firehose or a semantic search system. The examples and offline tests are synthetic. No external network credentials are bundled.

## Contributing

Use GitHub Issues for feature requests and reproducible bugs with redacted information. Please do not paste app passwords, tokens, private client data or personal information. Fork or use this template to customise your own searches.

MIT licensed. Not affiliated with Bluesky.

## Live test evidence

See [LIVE_VERIFICATION.md](LIVE_VERIFICATION.md) for the actual endpoint, CLI, MCP and deduplication tests and their limitations.

## Email-only PR requests

Use the free, deterministic filter when you want requests with an explicitly invited email response:

```bash
python monitor.py --email-only --query '#journorequest' --hours 72
# Broader indexed search using your own authorised Bluesky account:
python monitor.py --source search --email-only --topic "marketing" --hours 72
```

MCP example: call `search_opportunities` with `email_only: true`, `mode: "pr"`, and your topics or exact queries. `source: "feeds"` works without a login for configured sources; `source: "search"` may require your own credentials. The option also works on bounded live Jetstream samples. Use `"email_only": true` in a local config file to enable it for scheduled scans.

The filter uses ordinary local pattern matching, not paid email discovery or an AI model. It only returns a syntactically valid, unambiguous email address printed alongside an editorial response invitation in a retrieved post. It does not collect profile emails, guess addresses, follow links to harvest contact information, check mailboxes, or send messages. It excludes common paid, closed, recruitment, and opt-out language. It may miss unusual wording, obfuscated addresses or addresses in a follow-up thread. Use the original post to verify the exact brief, date, permission, professional identity and appropriate reply route. A match does **not** prove deliverability or eligibility. If zero matches are returned with a successful transport status, no qualifying email invitations were found in that bounded scan.


## Maintainer

[Deepak Prashad Shukla](https://github.com/deepakprashadshukla), founder of Pearl Lemon Group. Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## New in 0.1.1

Version 0.1.1 adds `--format markdown` for local, source-linked review reports; edited-request detection, hash-only state records and validation of configuration keys. JSON remains the default. Try `bluesky-pr-monitor --demo --format markdown` with the tagged package. These reports are unverified discovery results. Keep outputs private and do not publish raw contact information. The [v0.1.1 release](https://github.com/deepakprashadshukla/bluesky-pr-monitor/releases/tag/v0.1.1) passed Python 3.10 and 3.13 CI, including package build and installed CLI checks. Earlier live transport and MCP verification remains documented separately.
