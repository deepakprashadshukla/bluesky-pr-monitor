# Live verification — 4 December 2026

Code revision tested: [6ba99dc](https://github.com/deepakprashadshukla/bluesky-pr-monitor/commit/6ba99dc23998e9940af311b5b594bbfde924c1c2). Git blob SHA of the actual downloaded `monitor.py`: `2a9c6dbc54e5e182b4976503d0efcd4254746454`.

The tests were executed in a separate Python environment using the files downloaded directly from the public GitHub commit. Bluesky credential variables were unset during all public tests.

| Test | Result |
| --- | --- |
| Offline unit tests | 7 passed |
| Default public feed mode, 48-hour #journorequest query | 9 matches; 3 public accounts; no API errors |
| Jetstream, 10-second live transport smoke test using a common word | 497 post events received; 100 matching records (output cap); no API errors |
| Jetstream, 10-second custom accounting-software problem query | 373 post events received; 0 matches; no API errors |
| Live MCP stdio initialization, tool listing and actual public-feed tool invocation | 5 matches; no API errors |
| Persistent state deduplication, two live scans of the same source | First scan 5 matches; second scan 0 new, 5 previously seen |
| Explicit anonymous indexed search | Restricted, HTTP 401/403; error reported and exit code 1 |

GitHub CI: [offline workflow passed](https://github.com/deepakprashadshukla/bluesky-pr-monitor/actions/runs/47293767606).

## Reproduce

From the repository directory, with no Bluesky credentials configured:

```bash
python -m unittest discover -v
python monitor.py --query '#journorequest' --hours 48 --limit 20
python monitor.py --source feeds --query '#journorequest' --actor thesourceradar.bsky.social --state state.json
python monitor.py --source feeds --query '#journorequest' --actor thesourceradar.bsky.social --state state.json
pip install -r requirements-stream.txt
python monitor.py --source stream --query 'the' --seconds 10
python monitor.py --source stream --mode problem --topic "accounting software" --seconds 10
```

Actual counts will vary. A zero-match live sample is not a failure if events were received and no relevant posts matched. The default feed mode reads only configured source accounts; Jetstream samples live events, not historical keyword search.

The public Python client's authenticated indexed-search branch has mocked authentication-fallback coverage but has not been tested end-to-end using a real user's credentials in this public release. The restricted anonymous search endpoint is **not** presented as working. Users who require indexed historical search must use their own authorized Bluesky account and validate its connection.

No public test posted, replied, messaged, or used a paid search API. No raw search results or private credentials are published here.

## Email-only mode — 4 December 2026

The revised CLI at `1083feb1003bcf042eb1a30bb60e987939450d3b` was tested without credentials: 12 offline tests passed. Standard feeds returned 17 matches before filtering and zero explicit email invitations. A bounded source test returned two qualifying syntactic matches and no errors. An initial MCP test with its default page depth returned zero matches; the MCP adapter was updated in `b37182d676a80719fc4b6dbddeae27809d4bca7b` to expose bounded pagination. A real stdio tool call with 50 results and two pages then returned both invitations with zero errors. No addresses are published here. These tests establish transport and filtering behaviour, not deliverability or eligibility.
