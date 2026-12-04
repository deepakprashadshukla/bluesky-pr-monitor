import datetime as dt
import unittest
from unittest.mock import patch
from bluesky_pr_monitor.core import Client, SearchError, build_queries, scan, demo, UTC, matches_query, public_feeds, invited_email

NOW = dt.datetime(2026, 12, 4, 7, 0, tzinfo=UTC)

def post(rkey, hours_ago):
    return {"uri": f"at://did:plc:example/app.bsky.feed.post/{rkey}",
            "author": {"did": "did:plc:example", "handle": "example.invalid"},
            "record": {"createdAt": (NOW - dt.timedelta(hours=hours_ago)).isoformat(),
                       "text": "#journorequest looking for business experts"}}

class Fake:
    def search(self, params):
        return {"posts": [post("fresh", 2), post("stale", 72), post("future", -10)]}

class MonitorTests(unittest.TestCase):
    def test_query_cap(self):
        self.assertEqual(len(build_queries(["topic"+str(i) for i in range(50)])), 12)
    def test_dedup_and_age(self):
        r = scan(queries=["one", "two"], client=Fake(), now=NOW)
        self.assertEqual(r["count"], 1)
        self.assertEqual(r["posts"][0]["review_status"], "unverified")
        self.assertEqual(r["status"], "ok")
    def test_rate_limit(self):
        class Limited:
            def search(self, params):
                raise SearchError(429)
        r = scan(queries=["one", "two"], client=Limited(), now=NOW)
        self.assertEqual(r["status"], "failed")
        self.assertEqual(len(r["executed"]), 1)
        self.assertEqual(r["count"], 0)
    def test_auth_fallback(self):
        c = Client()
        c.identifier, c.password = "test.invalid", "synthetic-test-only"
        with patch("bluesky_pr_monitor.core.request", side_effect=[SearchError(403), {"accessJwt":"test-token"}, {"posts":[]}]) as req:
            self.assertEqual(c.search({"q":"test"}), {"posts":[]})
            self.assertEqual(req.call_count, 3)
            self.assertTrue(req.call_args.kwargs["proxy"])
    def test_literal_query_match(self):
        self.assertTrue(matches_query("#JournoRequest about small business", '#journorequest "small business"'))
        self.assertFalse(matches_query("Small business article", '#journorequest "small business"'))
    def test_public_feed_filters_author_and_age(self):
        unrelated = post("unrelated", 1)
        unrelated["author"]["did"] = "did:plc:other"
        responses = [{"did":"did:plc:example","handle":"example.invalid"},
                     {"feed":[{"post":post("fresh",2)},{"post":post("stale",72)},{"post":unrelated}]}]
        with patch("bluesky_pr_monitor.core.request",side_effect=responses):
            r=public_feeds(queries=["#journorequest"],actors=["example.invalid"],now=NOW)
        self.assertEqual(r["source"],"public_feeds")
        self.assertEqual(r["count"],1)
        self.assertEqual(r["executed"][0]["source_posts"],2)

    def test_explicit_email_invites(self):
        for text in [
            "#journorequest looking for business experts. Email editor@example.invalid",
            "Looking to speak to founders for an article. My email is writer@example.invalid",
            "#journorequest looking for interviewees. Send pitches to press@example.invalid",
            "#journorequest looking for an accountant. DM or email at desk@example.invalid",
        ]:
            with self.subTest(text=text):
                self.assertIsNotNone(invited_email(text))
    def test_email_excludes_noninvites(self):
        for text in [
            "#journorequest looking for business experts. My website is example.invalid",
            "#journorequest looking for business experts. Random reference: other@example.invalid",
            "#journorequest looking for experts. Do not email editor@example.invalid",
            "Newsletter: subscribe by email editor@example.invalid",
            "#journorequest paid placement. Email sales@example.invalid",
            "#journorequest looking for experts. Email a@example.invalid or email b@example.invalid",
            "I am a journalist. Email editor@example.invalid", 
            "#journorequest looking for business experts. Email bad..address@example.invalid",
        ]:
            with self.subTest(text=text):
                self.assertIsNone(invited_email(text))
    def test_email_only_filters_results(self):
        class EmailFake:
            def search(self, params):
                yes, no = post("yes", 1), post("no", 1)
                yes["record"]["text"] += ". Email editor@example.invalid"
                return {"posts":[yes,no]}
        r=scan(queries=["#journorequest"],client=EmailFake(),now=NOW,email_only=True)
        self.assertEqual(r["count"],1)
        self.assertEqual(r["before_email_filter"],2)
        self.assertEqual(r["posts"][0]["reply_email"],"editor@example.invalid")
        self.assertEqual(r["posts"][0]["contact_status"],"public_invitation_unverified")
    def test_email_only_preserves_transport_failure(self):
        class Limited:
            def search(self, params): raise SearchError(429)
        r=scan(queries=["email"],client=Limited(),now=NOW,email_only=True)
        self.assertEqual(r["status"],"failed")
        self.assertEqual(r["count"],0)
    def test_email_only_not_for_problem_mode(self):
        with self.assertRaises(ValueError):
            scan(mode="problem",email_only=True)
    def test_state_detects_edits_and_migrates(self):
        import json
        import tempfile
        from pathlib import Path
        from bluesky_pr_monitor.core import apply_state
        row = {"uri":"at://did:plc:test/app.bsky.feed.post/one",
               "text":"First synthetic wording","created_at":"2026-12-03T08:00:00Z"}
        def report(text):
            return {"posts":[{**row,"text":text}],"count":1}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"state.json"
            a=report(row["text"])
            apply_state(a,p,now=1000000)
            self.assertEqual(a["count"],1)
            b=report(row["text"])
            apply_state(b,p,now=1000100)
            self.assertEqual(b["count"],0)
            c=report("Edited synthetic wording")
            apply_state(c,p,now=1000200)
            self.assertEqual(c["edited_posts"],1)
            self.assertTrue(c["posts"][0]["changed_since_last_scan"])
            self.assertNotIn("Edited synthetic wording",p.read_text())
            p.write_text(json.dumps({row["uri"]:1000200}))
            legacy=report(row["text"])
            apply_state(legacy,p,now=1000300)
            self.assertEqual(legacy["count"],0)
            self.assertIsNotNone(json.loads(p.read_text())[row["uri"]]["fingerprint"])
    def test_invalid_state_does_not_reset(self):
        import tempfile
        from pathlib import Path
        from bluesky_pr_monitor.core import apply_state
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.json"
            p.write_text('{"bad": "invalid"}')
            with self.assertRaises(ValueError):
                apply_state({"posts":[],"count":0},p,now=1000000)
            self.assertEqual(p.read_text(),'{"bad": "invalid"}')
    def test_markdown_preserves_status_and_escapes_posts(self):
        from bluesky_pr_monitor.core import format_markdown
        r={"status":"partial","source":"public_feeds","count":1,"errors":[{"error":"HTTP 403"}],
           "posts":[{"author":"example.invalid","url":"https://bsky.app/profile/example.invalid/post/abc",
                     "created_at":"2026-12-03T08:00:00Z","text":"<script> [test] **text**"}]}
        result=format_markdown(r)
        self.assertIn("Status: partial",result)
        self.assertIn("HTTP 403",result)
        self.assertIn("[Original post](https://bsky.app/profile/example.invalid/post/abc)",result)
        self.assertIn("&lt;script&gt;",result)
        self.assertNotIn("<script>",result)
    def test_demo_is_synthetic(self):
        r = demo()
        self.assertTrue(r["demo"])
        self.assertIsNone(r["posts"][0]["url"])
        self.assertEqual(r["posts"][0]["review_status"], "synthetic_example")

if __name__ == "__main__":
    unittest.main()
