"""Read-only Bluesky opportunity discovery. No third-party dependencies."""
import argparse
import datetime as dt
import json
import hashlib
import math
import tempfile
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

def search_scan(topics=(), queries=(), mode="pr", hours=48, limit=20, pages=1, client=None, now=None):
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


DEFAULT_ACTORS = ("thesourceradar.bsky.social", "mediamatchmaker.bsky.social", "pitchandshoutpr.bsky.social")
JETSTREAM = "wss://jetstream2.us-east.bsky.network/subscribe"

def matches_query(text, query):
    """Simple local AND matching of quoted phrases and words; not AppView syntax."""
    terms = [a or b for a,b in re.findall(r'"([^"]+)"|(\S+)', query.casefold())]
    return bool(terms) and all(t in text.casefold() for t in terms)

def public_report(now, mode, source, requested, found, stats, errors, **extra):
    rows = sorted(found.values(), key=lambda p:p["created_at"], reverse=True)
    return {"scanned_at":now.isoformat(), "mode":mode, "source":source,
            "status":"partial" if errors and any(not s.get("error") for s in stats) else "failed" if errors else "ok",
            "queries":requested, "executed":stats, "errors":errors, "count":len(rows), "posts":rows, **extra}

def public_feeds(topics=(), queries=(), mode="pr", hours=48, limit=20, pages=1,
                 actors=(), now=None):
    """Read recent posts from verified public source accounts; no login."""
    now = now or iso_now()
    cutoff = now - dt.timedelta(hours=min(168,max(1,int(hours))))
    limit, pages = min(50,max(1,int(limit))), min(2,max(1,int(pages)))
    requested = build_queries(topics,queries,mode)
    sources = list(dict.fromkeys(str(a).strip() for a in (actors or DEFAULT_ACTORS) if str(a).strip()))[:5]
    found,stats,errors = {},[],[]
    for actor in sources:
        count, own, cursor = 0,0,None
        try:
            profile = request(PUBLIC,"/xrpc/app.bsky.actor.getProfile",{"actor":actor})
            did = profile.get("did")
            if not isinstance(did,str) or not did.startswith("did:") or (actor.startswith("did:") and did!=actor) or (not actor.startswith("did:") and str(profile.get("handle","")).casefold()!=actor.casefold()):
                raise SearchError("source_identity_mismatch")
            for _ in range(pages):
                params = {"actor":did,"limit":limit,"filter":"posts_no_replies"}
                if cursor: params["cursor"]=cursor
                response = request(PUBLIC,"/xrpc/app.bsky.feed.getAuthorFeed",params)
                for item in response.get("feed",[])[:limit]:
                    post = item.get("post") or {}
                    count += 1
                    if (post.get("author") or {}).get("did") != did: continue
                    own += 1
                    text = str((post.get("record") or {}).get("text") or "")
                    hit = next((q for q in requested if matches_query(text,q)),None)
                    if hit:
                        row=normalize(post,hit,cutoff,now,mode)
                        if row: found.setdefault(row["uri"],row)
                cursor=response.get("cursor")
                if not cursor: break
            stats.append({"actor":actor,"returned":count,"source_posts":own,"more":bool(cursor)})
        except SearchError as e:
            errors.append({"actor":actor,"error":str(e)})
            stats.append({"actor":actor,"returned":count,"source_posts":own,"error":str(e)})
            if e.status in (401,403,429): break
    return public_report(now,mode,"public_feeds",requested,found,stats,errors,
                         coverage="recent posts from selected source accounts only; not network-wide search")

def public_stream(topics=(), queries=(), mode="pr", hours=48, seconds=20, now=None, email_only=False):
    """Bounded public Jetstream live sample, not a historical search."""
    now=now or iso_now()
    requested=build_queries(topics,queries,mode)
    seconds=min(60,max(5,int(seconds)))
    try:
        from websockets.sync.client import connect
    except ImportError:
        return public_report(now,mode,"public_stream",requested,{},[],
          [{"error":"Install optional stream dependency: pip install -r requirements-stream.txt"}],
          coverage="no connection; live sample only")
    found,stats,errors={},[],[]
    events=0
    url=JETSTREAM+"?"+urllib.parse.urlencode({"wantedCollections":"app.bsky.feed.post"})
    end=time.monotonic()+seconds
    cutoff=now-dt.timedelta(minutes=5)
    try:
        with connect(url,open_timeout=10,close_timeout=2,max_size=1000000) as ws:
            while events<3000 and time.monotonic()<end:
                try: raw=ws.recv(timeout=max(0.1,min(3,end-time.monotonic())))
                except TimeoutError: continue
                try: msg=json.loads(raw)
                except (ValueError,TypeError): continue
                commit=msg.get("commit") or {}
                did=msg.get("did")
                rkey=commit.get("rkey")
                if msg.get("kind")!="commit" or commit.get("collection")!="app.bsky.feed.post" or not isinstance(did,str) or not isinstance(rkey,str): continue
                events+=1
                uri="at://"+did+"/app.bsky.feed.post/"+rkey
                if commit.get("operation")=="delete":
                    found.pop(uri,None)
                    continue
                record=commit.get("record") or {}
                text=str(record.get("text") or "")
                hit=next((q for q in requested if matches_query(text,q)),None)
                if not hit or (email_only and not invited_email(text)):
                    found.pop(uri,None)
                    continue
                p={"uri":uri,"author":{"did":did,"handle":did},"record":record}
                row=normalize(p,hit,cutoff,iso_now(),mode)
                if row and len(found)<100: found[uri]=row
        stats.append({"stream":"Jetstream","events":events,"seconds_limit":seconds})
    except Exception as e:
        errors.append({"error":"stream_connection_or_read_failed","type":type(e).__name__})
        stats.append({"stream":"Jetstream","events":events,"error":errors[-1]["error"]})
    return public_report(now,mode,"public_stream",requested,found,stats,errors,
                         coverage="bounded live sample, not historical search; verify original posts and moderation",events_seen=events)


# Conservative, local filter for a reply address explicitly published in a
# current editorial request. This is not a contact-harvesting feature.
EMAIL_ADDRESS = re.compile(r"(?<![\w.@])(?:[A-Z0-9](?:[A-Z0-9._%+-]{0,62}[A-Z0-9])?)@(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,63}\b", re.I)
EMAIL_EDITORIAL = re.compile(r"#(?:journo|journalist|media|pr)request\b|\b(?:journalist|reporter|editor|article|feature|publication|newsroom|interview|podcast|case study hunt|call for pitches|radio show)\b", re.I)
EMAIL_REQUEST = re.compile(r"#(?:journo|journalist|media|pr)request\b|\b(?:seeking|looking for|looking to (?:speak|talk|interview)|wanted|want to (?:speak|hear|interview)|would like to (?:hear|speak|interview)|need (?:a|an|some)|call for pitches|guest submissions|case study hunt)\b", re.I)
EMAIL_EXCLUDE = re.compile(r"\b(?:do not email|don't email|no emails?|no email pitches|not accepting|no longer accepting|deadline passed|request closed|sources found|already filled|paid placements?|sponsored posts?|we.re hiring|job vacancies|sign up|subscribe|unsubscribe|newsletter signup|advertis(?:e|ing) with us|buy backlinks)\b", re.I)
EMAIL_ROUTE_BEFORE = re.compile(r"(?:\b(?:e-?mail|my e-?mail(?: address)?(?: is)?|via e-?mail|by e-?mail|contact|reach (?:me|us)|write to|send (?:your |us |me )?(?:pitches|responses|ideas|quotes|submissions|details|information|questions|story ideas)(?: to)?|pitches (?:to|via)|responses (?:to|via)|submissions (?:to|via))\b)[\s:=<(\-–—]*(?:me|us|at|to|is|via|on|here|directly|please|pls)?[\s:=<(\-–—]*(?:at|to|is)?[\s:=<(\-–—]*$", re.I)

def invited_email(text):
    """Return one unambiguous explicitly invited editorial reply address, or None.

    Only match an address printed in the post alongside an invitation.
    Never infer a mailbox from a name, profile, domain, or other public data.
    An address is not proof of deliverability, identity or permission beyond
    the specific request. No contact collection from unrelated posts.
    """
    text = str(text or "")
    if not EMAIL_EDITORIAL.search(text) or not EMAIL_REQUEST.search(text) or EMAIL_EXCLUDE.search(text) or NOISE.search(text):
        return None
    addresses = []
    for m in EMAIL_ADDRESS.finditer(text):
        address = m.group()
        local = address.split("@", 1)[0]
        if ".." in local:
            continue
        preceding = text[max(0, m.start()-100):m.start()]
        if EMAIL_ROUTE_BEFORE.search(preceding) or re.search(r"\b(?:give me an e-?mail|e-?mail me|send me an e-?mail|drop me an e-?mail)\b[^.!?]{0,85}$", preceding, re.I):
            addresses.append(address)
    unique = {a.casefold(): a for a in addresses}
    # Multiple advertised addresses are ambiguous; inspect manually.
    return next(iter(unique.values())) if len(unique) == 1 else None

def email_result(report):
    """Keep only email-invited requests; preserve transport status and coverage."""
    original = report.get("posts", [])
    kept = []
    for row in original:
        email = invited_email(row.get("text"))
        if email:
            kept.append({**row, "reply_email": email,
                         "route_hint": "email explicitly invited in original post; verify current request, recipient and eligibility before replying",
                         "contact_status": "public_invitation_unverified"})
    report["email_only"] = True
    report["before_email_filter"] = len(original)
    report["posts"], report["count"] = kept, len(kept)
    return report

def email_search_queries(topics, source):
    """Use cheap query narrowing before exact post-level filtering."""
    base = ["#journorequest email", '"journalist" "email"', '"send pitches" email', '"podcast guests" email']
    if source != "search":
        base = ["#journorequest", "#journalistrequest", "journalist", "podcast", '"call for pitches"']
    if topics:
        return [f'{q} "{str(t).replace(chr(34), "").strip()[:100]}"'
                for t in topics if str(t).strip() for q in base][:MAX_QUERIES]
    return base

def scan(topics=(),queries=(),mode="pr",hours=48,limit=20,pages=1,client=None,now=None,
         source="auto",actors=(),seconds=20,email_only=False):
    """Choose a working public source or explicit indexed search."""
    if source=="auto":
        source="search" if client is not None or (os.getenv("BSKY_IDENTIFIER") and os.getenv("BSKY_APP_PASSWORD")) else ("stream" if mode=="problem" else "feeds")
    if email_only and mode == "problem":
        raise ValueError("email_only is restricted to public PR/editorial requests")
    if email_only and not queries:
        queries=email_search_queries(topics,source)
        topics=()
    if source=="feeds":
        result=public_feeds(topics,queries,mode,hours,limit,pages,actors,now)
    elif source=="stream":
        result=public_stream(topics,queries,mode,hours,seconds,now,email_only=email_only)
    elif source=="search":
        result=search_scan(topics,queries,mode,hours,limit,pages,client,now)
        result["source"]="indexed_search"
        result["coverage"]="AppView indexed search, subject to authentication, indexing and limits"
    else:
        raise ValueError("source must be auto, search, feeds or stream")
    return email_result(result) if email_only else result

def state_fingerprint(post):
    """Distinguish an edited request from a repeated identical post."""
    payload = json.dumps([post.get("text", ""), post.get("reply_email"), post.get("created_at")],
                         ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def apply_state(report, path, now=None):
    """Suppress repeats for a local single-writer configuration; retain edits.

    The state stores only identifiers, timestamps and hashes, not post bodies.
    Existing numeric v1 timestamps are accepted. Invalid state fails closed.
    """
    path = Path(path)
    now = iso_now().timestamp() if now is None else now
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(previous, dict):
        raise ValueError("Monitor state must contain a JSON object")
    kept = {}
    for uri, value in previous.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            value = {"seen_at": value, "fingerprint": None}
        if (not isinstance(uri, str) or not isinstance(value, dict)
                or not isinstance(value.get("seen_at"), (int, float))
                or isinstance(value.get("seen_at"), bool)
                or not math.isfinite(value["seen_at"])
                or (value.get("fingerprint") is not None
                    and not re.fullmatch(r"[a-f0-9]{64}", str(value["fingerprint"])))):
            raise ValueError("Invalid monitor state entry; preserve file and inspect before continuing")
        if value["seen_at"] > now - 7 * 86400:
            kept[uri] = value
    fresh, edited = [], 0
    for post in report["posts"]:
        uri = post["uri"]
        fingerprint = state_fingerprint(post)
        prior = kept.get(uri)
        if prior is None:
            fresh.append(post)
        elif prior.get("fingerprint") not in (None, fingerprint):
            fresh.append({**post, "changed_since_last_scan": True})
            edited += 1
        kept[uri] = {"seen_at": now, "fingerprint": fingerprint}
    report["previously_seen"] = len(report["posts"]) - len(fresh)
    report["edited_posts"] = edited
    report["posts"], report["count"] = fresh, len(fresh)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", delete=False) as tmp:
            temp_name = tmp.name
            json.dump(kept, tmp, ensure_ascii=False)
        os.replace(temp_name, path)
        temp_name = None
    finally:
        if temp_name is not None:
            Path(temp_name).unlink(missing_ok=True)


def format_markdown(report):
    """Local source-linked review report; treat source text as untrusted."""
    def escape(value):
        s = " ".join(str(value).split())
        for a, b in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;")):
            s = s.replace(a, b)
        return re.sub(r"([\\\[\]\x60*_~|])", r"\\\1", s)
    lines = ["# Bluesky scan", "", "Status: " + escape(report["status"]),
             "Source: " + escape(report.get("source", "unknown")),
             "Coverage: " + escape(report.get("coverage", "")),
             "Matches: " + str(report["count"]), "",
             "All results are unverified. Check the original request, current eligibility and reply route. No automatic outreach.", ""]
    for error in report.get("errors", []):
        lines.append("- Search error: " + escape(json.dumps(error, ensure_ascii=False)))
    if report.get("errors"):
        lines.append("")
    for row in report.get("posts", []):
        lines.append("## " + escape(row.get("author") or "Source"))
        if row.get("url"):
            lines.append("[Original post](" + row["url"] + ") — " + escape(row["created_at"]))
        lines.append("")
        lines.append(escape(row.get("text", "")))
        if row.get("changed_since_last_scan"):
            lines.append("Edited since previous scan; recheck eligibility.")
        lines.append("")
    return "\n".join(lines)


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
    parser.add_argument("--version", action="version", version="bluesky-pr-monitor 0.1.1")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--topic", action="append")
    parser.add_argument("--query", action="append")
    parser.add_argument("--mode", choices=["pr", "problem", "all"])
    parser.add_argument("--hours", type=int)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--pages", type=int)
    parser.add_argument("--watch", type=int, choices=[30, 60])
    parser.add_argument("--state", type=Path)
    parser.add_argument("--source", choices=["auto","search","feeds","stream"])
    parser.add_argument("--actor", action="append", help="Public source handle or DID; repeat up to five times")
    parser.add_argument("--seconds", type=int, help="Live stream sample duration, 5–60 seconds")
    parser.add_argument("--email-only", action="store_true", default=None, help="Only editorial requests explicitly inviting a reply to a printed email address")
    parser.add_argument("--format", choices=["json", "markdown"], default="json", help="Render a local review report")
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.demo:
        report = demo()
        print(format_markdown(report) if args.format == "markdown" else json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    try:
        config = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
        allowed = {"topics", "queries", "mode", "hours", "limit", "pages", "source", "actors", "seconds", "email_only"}
        if not isinstance(config, dict):
            raise ValueError("configuration must be a JSON object")
        unknown = set(config) - allowed
        if unknown:
            raise ValueError("unknown configuration keys: " + ", ".join(sorted(unknown)))
        for key in ("topics", "queries", "actors"):
            if key in config and (not isinstance(config[key], list) or not all(isinstance(x, str) for x in config[key])):
                raise ValueError(key + " must be a list of strings")
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    for key, value in {"topics": args.topic, "queries": args.query, "mode": args.mode,
                       "hours": args.hours, "limit": args.limit, "pages": args.pages, "source": args.source, "actors": args.actor, "seconds": args.seconds, "email_only": args.email_only}.items():
        if value is not None:
            config[key] = value
    # Passing a client is reserved for explicit indexed search; auto must choose public routes without credentials.
    client = Client() if config.get("source")=="search" or (config.get("source","auto")=="auto" and os.getenv("BSKY_IDENTIFIER") and os.getenv("BSKY_APP_PASSWORD")) else None
    state = args.state or (Path(".monitor-state.json") if args.watch else None)
    try:
        while True:
            result = scan(client=client, **config)
            if state and result["posts"]:
                apply_state(result, state)
            print(format_markdown(result) if args.format == "markdown"
                  else json.dumps(result, ensure_ascii=False, indent=2 if not args.watch else None), flush=True)
            if not args.watch:
                return 1 if result["status"] == "failed" else 0
            time.sleep(args.watch * 60)
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    raise SystemExit(main())
