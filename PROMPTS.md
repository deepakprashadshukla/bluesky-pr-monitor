# Bring your own prompts

Use with a compatible AI that can query Bluesky, or give the AI the JSON output of the monitor. Replace the example topics with your own. If the AI cannot access the network or tool, use the public search links and paste relevant results.

## 1. Journalist requests

> Find public Bluesky posts from the past 48 hours where journalists are actively requesting expert commentary or case studies about [my topics]. Use the monitor, inspect source links and separate direct requests from reposted alerts. Only mark a request qualified after checking the actual deadline and source eligibility. Return the five strongest opportunities, original URLs and preferred response route. Do not send anything.

## 2. Podcast guest opportunities

> Find hosts who are inviting guests relevant to [my expertise or story]. Exclude existing episode announcements and paid sponsorships. Prioritise genuinely open requests and explain what needs verification. Suggest a tailored pitch angle, not a generic sales message.

## 3. Find problems people actually have

> Discover recent public conversations from people struggling with [problem or product category]. Search for phrases such as "struggling with", "looking for an alternative", "any recommendations" and "how do I". Summarise recurring pain points, exact source links, context, and uncertainties. Do not treat complaints as purchase commitments or collect contact lists.

## 4. Editorial response preparation

> For this verified request [post URL], identify whether [my expertise/evidence] qualifies. Draft a short, specific answer based only on evidence I provide, disclose material affiliation, and follow the requested response channel. Do not invent quotes, results or credentials. Do not submit until I approve.

## 5. Daily digest

> Compare today's search report with previous results. Deduplicate by original request and publisher, identify newly qualified opportunities and expiring deadlines, and report only meaningful changes. Keep failed or inaccessible searches separate from zero-result searches.

## Example search links

- [Journalist requests](https://bsky.app/search?q=%23journorequest)
- [Seeking podcast guests](https://bsky.app/search?q=%22seeking%20podcast%20guests%22)
- [Looking for an alternative](https://bsky.app/search?q=%22looking%20for%20an%20alternative%22)
- [Looking for expert comment](https://bsky.app/search?q=%22looking%20for%20expert%20comment%22)

Copy any link and change its query to your own terms. Search syntax and result completeness vary by provider.

## Choosing a working source

Public feed mode needs no account but is limited to selected source accounts. Jetstream provides a bounded live sample for arbitrary topics; it does not search the previous 48 hours. Use authenticated indexed search for historical network-wide queries. Always report the actual source and coverage.

## Email-ready editorial requests

> Search public Bluesky journalist and podcast invitations about [my expertise] using email_only=true. Return only requests which explicitly invite a reply to the email address printed in the post. Check the original request, current deadline, outlet and fit before drafting a response. Do not guess email addresses or send anything.
