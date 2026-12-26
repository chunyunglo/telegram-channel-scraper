# Telegram Channel Scraper - Public Posts, Views & Links

Telegram Channel Scraper is a Telegram channel scraper and exporter that returns the newest public posts of any Telegram channel with date, text, view count, links, media URLs and channel info (title, bio, subscribers). One call costs US$0.001 per returned post (a 20-post call is about US$0.02). No Telegram login, API key or phone number is needed: it reads the public web preview at `t.me/s/<channel>`.

## What you get (scrape Telegram messages, export channel posts, monitor channels)

- Posts of one or many public channels, newest first
- Post date (UTC ISO 8601), text, post URL, view count
- Links found in the post text and its link preview
- Photo and video URLs, plus `hasPhoto` / `hasVideo` flags
- Channel title, bio and subscriber count on every row
- Filter by `sinceDate` or `lastDays` to track only what a channel posted recently

## Input

```json
{
  "channels": ["telegram", "https://t.me/durov"],
  "maxPostsPerChannel": 20,
  "sinceDate": "2024-01-01",
  "lastDays": 0
}
```

- `channels` (required): 1-20 public channels as `username`, `@username`, `https://t.me/username` or `https://t.me/s/username`. Private channels, groups and invite links are not supported.
- `maxPostsPerChannel`: 1-500, default 20.
- `sinceDate`: optional UTC date `YYYY-MM-DD`.
- `lastDays`: optional, 0-3650 (0 = no limit). If both date filters are set, the more recent cut-off wins.
- `html`: advanced and optional. HTML of a `t.me/s/` page to parse instead of fetching; leave empty normally.

## Output

One row per post. Channels that cannot be read return one row with an explanatory `status`.

```json
{
  "status": "ok",
  "channel": "durov",
  "channelUrl": "https://t.me/durov",
  "channelTitle": "Durov's Channel",
  "channelDescription": "Official channel",
  "channelSubscribers": 11500000,
  "postId": 2,
  "url": "https://t.me/durov/2",
  "date": "2024-05-01T12:00:00+00:00",
  "text": "Hello site\nsecond line",
  "views": 1200,
  "links": ["https://example.com/x"],
  "mediaUrls": [],
  "hasPhoto": false,
  "hasVideo": false,
  "message": null
}
```

`status` values: `ok` (a post), `no_posts` (channel found but nothing matched the filters), `not_found` (no such channel or no public preview), `invalid_input` (unparseable channel entry), `rate_limited` (Telegram answered HTTP 429; the Actor stops and does not retry), `fetch_failed` (network or HTTP error). View counts such as `1.2K` or `3.4M` are converted to integers (rounded as shown by Telegram).

## Pricing

US$0.001 per returned row (post or status row). No start fee beyond Apify platform usage.

## Limits

- Only public channels that have the web preview enabled; some channels disable it.
- Max 20 channels per call, 500 posts per channel. The Actor waits about 1 second between page requests.
- If Telegram rate-limits the request, the Actor stops and reports `rate_limited`; it never works around blocks.
- Reactions, comments and poll results are not included. Post author names are intentionally not collected.
- Posts are public content; you are responsible for using the data lawfully (privacy law, Telegram terms).

## For AI agents (MCP)

This Actor works as an MCP tool through Apify's MCP server. Copy-paste input:

```json
{"channels": ["telegram"], "maxPostsPerChannel": 10, "lastDays": 7}
```

One call does the full job and costs about US$0.001 per returned row (10 posts = about US$0.01). Always check each row's `status`: `ok` means a post, `no_posts` means nothing new in the window, anything else means the channel could not be read and `message` explains why.

## Credits

No upstream project is wrapped. The Actor reads Telegram's public web preview using the Python standard library and the open-source library Beautiful Soup 4 (MIT license). Telegram is a trademark of Telegram FZ-LLC; this Actor is not affiliated with it.


---
**Hosted version:** [Apify Store](https://apify.com/chun_yung_lo/telegram-channel-scraper) · **Docs:** [https://chunyunglo.github.io/afw-tools/telegram-channel-scraper/](https://chunyunglo.github.io/afw-tools/telegram-channel-scraper/)
