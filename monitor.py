"""Read-only Bluesky opportunity discovery. No third-party dependencies."""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PUBLIC = "https://public.api.bsky.app"
SEARCH = "/xrpc/app.bsky.feed.searchPosts"
UTC = dt.timezone.utc
MAX_QUERIES = 12
PR_TERMS = ("#journorequest", '"seeking sources"', '"looking for podcast guests"')
PROBLEM_TERMS = ('"struggling with"', '"looking for an alternative"', '"any recommendations"')
INTENT = re.compile(r"#(?:journo|media|pr)request|seeking (?:sources|experts|guests)|looking (?:for|to speak to|to interview)|call for pitches|expert comment|guest contributions", re.I)
NOISE = re.compile(r"job vacancy|we.re hiring|paid placement|buy backlinks|sponsored post|link insertion service", re.I)
AGGREGATOR = re.compile(r"source.?radar|media.?matchmaker|pitch.?and.?shout|dotstar|journo.?pig", re.I)

class SearchError(Exception):
    def __init__(self, status):
        self.status = status
        super().__init__("HTTP " + str(status))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def request(base, path, params=None, body=None, token=None, proxy=False):
    """Never send authentication to a redirected endpoint."""
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ValueError("PDS must be an HTTPS origin with no credentials or path")
    url = base.rstrip("/") + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"Accept": "application/json", "User-Agent": "bluesky-pr-monitor/0.1"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if proxy:
        headers["atproto-proxy"] = "did:web:api.bsky.app#bsky_appview"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=15) as res:
            return json.loads(res.read(4_000_000))
    except urllib.error.HTTPError as e:
        raise SearchError(e.code) from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise SearchError("network_or_response_error") from None

class Client:
    def __init__(self):
        self.pds = os.getenv("BSKY_PDS", "https://bsky.social")
        self.identifier = os.getenv("BSKY_IDENTIFIER")
        self.password = os.getenv("BSKY_APP_PASSWORD")
        self.token = None
        self.token_time = 0
        self.auth_required = False

    def login(self):
        if not self.identifier or not self.password:
            raise SearchError("401/403: configure your own BSKY_IDENTIFIER and BSKY_APP_PASSWORD")
        if not self.token or time.monotonic() - self.token_time > 600:
            session = request(self.pds, "/xrpc/com.atproto.server.createSession", body={
                "identifier": self.identifier, "password": self.password
            })
            self.token = session.get("accessJwt")
            if not self.token:
                raise SearchError("authentication_failed")
            self.token_time = time.monotonic()
        return self.token

    def search(self, params):
        if not self.auth_required:
            try:
                return request(PUBLIC, SEARCH, params)
            except SearchError as e:
                if e.status not in (401, 403):
                    raise
                self.auth_required = True
        try:
            return request(self.pds, SEARCH, params, token=self.login(), proxy=True)
        except SearchError as e:
            if e.status != 401 or not self.token:
                raise
            self.token = None
            return request(self.pds, SEARCH, params, token=self.login(), proxy=True)

def iso_now():
    return dt.datetime.now(UTC)

def parse_date(value):
    try:
        stamp = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return stamp.astimezone(UTC) if stamp.tzinfo else None
    except (ValueError, TypeError):
        return None

def build_queries(topics=(), queries=(), mode="pr"):
    if mode not in ("pr", "problem", "all"):
        raise ValueError("mode must be pr, problem or all")
    topics = [str(t).strip()[:100] for t in topics if str(t).strip()]
    explicit = [str(q).strip()[:180] for q in queries if str(q).strip()]
    bases = PR_TERMS if mode == "pr" else PROBLEM_TERMS if mode == "problem" else PR_TERMS + PROBLEM_TERMS
    generated = []
    for topic in topics:
        for base in bases:
            generated.append(f'{base} "{topic.replace(chr(34), "")}"')
    if not topics and not explicit:
        generated = list(bases)
    return list(dict.fromkeys(explicit + generated))[:MAX_QUERIES]

def normalize(post, query, cutoff, now, mode):
    record = post.get("record") or {}
    author = post.get("author") or {}
    text = str(record.get("text") or "").strip()
    uri = str(post.get("uri") or "")
    match = re.fullmatch(r"at://(did:[A-Za-z0-9._:%-]+)/app\.bsky\.feed\.post/([A-Za-z0-9._~:-]+)", uri)
    created = parse_date(record.get("createdAt"))
    if not match or not text or not created or created < cutoff or created > now + dt.timedelta(minutes=5):
        return None
    if author.get("did") != match.group(1):
        return None
    kind = "possible_request" if INTENT.search(text) and not NOISE.search(text) else "other_match"
    if mode == "problem":
        kind = "possible_problem"
    handle = str(author.get("handle") or "")
    route = "check original request for reply route and eligibility"
    if AGGREGATOR.search(handle):
        route = "aggregator: verify original brief and free submission route"
    elif re.search(r"\bDM\b|direct message", text, re.I):
        route = "possible DM request; verify original wording"
    elif re.search(r"\bemail\b", text, re.I):
        route = "possible email request; verify original wording"
    if NOISE.search(text):
        kind = "other_match"
    return {"uri": uri, "url": "https://bsky.app/profile/" + match.group(1) + "/post/" + match.group(2),
            "author": handle, "created_at": created.isoformat(), "query": query, "text": text,
            "kind": kind, "route_hint": route, "review_status": "unverified"}

def scan(topics=(), queries=(), mode="pr", hours=48, limit=20, pages=1, client=None, now=None):
    now = now or iso_now()
    hours = min(168, max(1, int(hours)))
    limit = min(50, max(1, int(limit)))
    pages = min(2, max(1, int(pages)))
    cutoff = now - dt.timedelta(hours=hours)
    client = client or Client()
    requested = build_queries(topics, queries, mode)
    found, errors, stats = {}, [], []
    stopped = False
    for q in requested:
        cursor = None
        count = 0
        for _ in range(pages):
            params = {"q": q, "sort": "latest", "limit": limit, "since": cutoff.isoformat().replace("+00:00", "Z")}
            if cursor:
                params["cursor"] = cursor
            try:
                response = client.search(params)
            except SearchError as e:
                errors.append({"query": q, "error": str(e)})
                if e.status in (401, 403, 429) or "401/403" in str(e.status):
                    stopped = True
                break
            for post in response.get("posts", [])[:limit]:
                count += 1
                row = normalize(post, q, cutoff, now, mode)
                if row:
                    found.setdefault(row["uri"], row)
            cursor = response.get("cursor")
            if not cursor:
                break
        stats.append({"query": q, "returned": count, "more": bool(cursor)})
        if stopped:
            break
    rows = sorted(found.values(), key=lambda r: r["created_at"], reverse=True)
    return {"scanned_at": now.isoformat(), "mode": mode, "status": "partial" if errors and rows else "failed" if errors else "ok",
            "queries": requested, "executed": stats, "errors": errors, "count": len(rows), "posts": rows}

def apply_state(report, path):
    """Suppress repeats for one local monitoring configuration; atomic file update."""
    path = Path(path)
    now = iso_now().timestamp()
    previous = json.loads(path.read_text()) if path.exists() else {}
    kept = {k: v for k, v in previous.items() if isinstance(v, (int, float)) and v > now - 7 * 86400}
    fresh = [p for p in report["posts"] if p["uri"] not in kept]
    for p in report["posts"]:
        kept[p["uri"]] = now
    report["previously_seen"] = len(report["posts"]) - len(fresh)
    report["posts"], report["count"] = fresh, len(fresh)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(kept), encoding="utf-8")
    os.replace(tmp, path)

def demo():
    now = iso_now()
    fake = {"uri": "at://did:plc:example/app.bsky.feed.post/example", "author": {"did": "did:plc:example", "handle": "example.invalid"},
            "record": {"text": "Synthetic demo: #journorequest looking for small-business experts", "createdAt": now.isoformat()}}
    class FakeClient:
        def search(self, params):
            return {"posts": [fake]}
    report = scan(queries=["#journorequest"], client=FakeClient(), now=now)
    report["demo"] = True
    for row in report["posts"]:
        row["url"] = None
        row["review_status"] = "synthetic_example"
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--topic", action="append")
    parser.add_argument("--query", action="append")
    parser.add_argument("--mode", choices=["pr", "problem", "all"])
    parser.add_argument("--hours", type=int)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--pages", type=int)
    parser.add_argument("--watch", type=int, choices=[30, 60])
    parser.add_argument("--state", type=Path)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.demo:
        print(json.dumps(demo(), ensure_ascii=False, indent=2))
        return 0
    config = json.loads(args.config.read_text()) if args.config else {}
    allowed = {"topics", "queries", "mode", "hours", "limit", "pages"}
    config = {k: v for k, v in config.items() if k in allowed}
    for key, value in {"topics": args.topic, "queries": args.query, "mode": args.mode,
                       "hours": args.hours, "limit": args.limit, "pages": args.pages}.items():
        if value is not None:
            config[key] = value
    client = Client()
    state = args.state or (Path(".monitor-state.json") if args.watch else None)
    try:
        while True:
            result = scan(client=client, **config)
            if state and result["posts"]:
                apply_state(result, state)
            print(json.dumps(result, ensure_ascii=False, indent=2 if not args.watch else None), flush=True)
            if not args.watch:
                return 1 if result["status"] == "failed" else 0
            time.sleep(args.watch * 60)
    except KeyboardInterrupt:
        return 0

if __name__ == "__main__":
    raise SystemExit(main())
