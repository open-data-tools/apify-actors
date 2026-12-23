[![Run on Apify](https://img.shields.io/badge/Run%20on-Apify-246DFF?style=for-the-badge)](https://apify.com/stesha/seo-audit-ai-search-readiness-checker)

> Ready to run in the cloud: open **[SEO Audit & AI Search Readiness Checker on Apify](https://apify.com/stesha/seo-audit-ai-search-readiness-checker)**, no setup or servers needed. This repository holds the full source code (Apache-2.0).

# SEO Audit & AI Search Readiness Checker

Audit any page, or a whole small site, for the on-page SEO problems that cost rankings, plus a check of how ready the site is for AI search (ChatGPT, Perplexity, Claude, Google AI Overviews).

Every page gets a **0-100 SEO score**, a **0-100 AI readiness score** and a plain-English list of issues sorted by severity. No API keys, no browser, fast and cheap.

## What it checks

**Page level:** HTTP status and redirect chain, response time, HTTPS, `<title>` length, meta description length, H1 count, canonical tag, meta robots and `X-Robots-Tag` noindex, `lang`, mobile viewport, Open Graph and Twitter card, hreflang, JSON-LD structured data types (and broken JSON-LD), visible word count, images without alt text, internal and external link counts, mixed content.

**Site level (once per website):** robots.txt present, robots.txt blocking Google, XML sitemap found, `/llms.txt` present, and which AI crawlers robots.txt blocks (GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, Claude-SearchBot, PerplexityBot, Google-Extended, Applebot-Extended, CCBot, Bytespider, meta-externalagent).

## Input

| Field | What it does |
|---|---|
| Pages or websites to audit | One address per line. `example.com` audits its home page. |
| Pages per website | 1 = only the given page. Higher = also follow internal links and audit up to N pages of the site. |
| Parallel requests | Pages loaded at once (default 5). |
| Timeout per page | Seconds to wait for one page (default 30). |

## Output

One row per page. Example (shortened):

```json
{
  "url": "https://example.com/",
  "statusCode": 200,
  "score": 77,
  "aiReadinessScore": 70,
  "title": "Example shop",
  "metaDescriptionLength": 0,
  "h1Count": 1,
  "structuredDataTypes": ["Organization"],
  "issuesCount": {"critical": 0, "warning": 1, "notice": 4},
  "issues": [
    {"code": "description-missing", "severity": "warning", "message": "No meta description."},
    {"code": "llms-txt-missing", "severity": "notice", "message": "No /llms.txt for AI assistants."}
  ],
  "site": {"robotsTxt": true, "sitemapFound": true, "llmsTxt": false, "aiBotsBlocked": ["GPTBot"]}
}
```

Export as JSON, CSV or Excel, or connect to Google Sheets, Make, Zapier or n8n.

## Use cases

- **Agencies and freelancers:** audit a prospect's site in a minute and send the issue list as a quick win.
- **Site owners:** find missing titles, descriptions, H1s and broken structured data before they cost rankings.
- **AI search (GEO/AEO):** see if ChatGPT, Claude, Perplexity and Google AI crawlers are blocked in robots.txt and whether the site has an `/llms.txt`.
- **Monitoring:** schedule a weekly run and compare scores over time.

## Pricing

You pay only for the pages audited, and Apify platform usage is included in the price:

| What you get | Price per page (free plan) |
|---|---|
| One audited page with SEO score, AI readiness score and issues | **$0.008** |

That is $8 per 1,000 pages; paid Apify plans get an extra discount of up to 30%. Pages that cannot be loaded at all (DNS error, timeout) are free.

## Good to know

- Pages are read as HTML without running JavaScript, the way most crawlers first see them. Sites that build everything in the browser will show little text, which is itself a useful finding.
- Only public websites are audited. Private network addresses are refused.
- Scores are a guide for fixing the biggest problems first, not a promise of rankings.


## Run it locally

```bash
pip install -r requirements.txt
apify run   # needs the Apify CLI: https://docs.apify.com/cli
```

Or skip the setup and [run it on Apify](https://apify.com/stesha/seo-audit-ai-search-readiness-checker) with a free account.

## License

Apache-2.0. Made by Open Data Tools.
