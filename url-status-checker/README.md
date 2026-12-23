[![Run on Apify](https://img.shields.io/badge/Run%20on-Apify-246DFF?style=for-the-badge)](https://apify.com/stesha/bulk-url-status-redirect-checker)

> Ready to run in the cloud: open **[Bulk URL Status & Redirect Checker on Apify](https://apify.com/stesha/bulk-url-status-redirect-checker)**, no setup or servers needed. This repository holds the full source code (Apache-2.0).

# Bulk URL Status & Redirect Checker - Find Broken Links

Paste a list of URLs and get, for every one, its **HTTP status code**, the **full redirect chain**, the **final URL**, response time and whether it is **broken**. Thousands of URLs per run, results in one flat table (Excel, CSV, JSON or API).

## What you get for each URL

- `statusCode`: the first response (200, 301, 404, 500...)
- `redirectChain`: every hop with its code (301, 302, 303, 307, 308) and target
- `finalUrl` and `finalStatusCode`: where the URL really ends up
- `isBroken`: true for 4xx/5xx, DNS errors, timeouts, SSL errors, redirect loops and endless chains
- `isRedirectLoop`, `redirectCount`, `responseTimeMs`, `contentType`, `contentLength`, `server`
- `error`: a plain-English reason when something failed

## Use cases

- **SEO audits:** find 404s and long redirect chains that waste crawl budget and link equity.
- **Site migrations:** confirm every old URL 301-redirects to the right new page.
- **Link lists and backlinks:** check that the pages you link to (or that link to you) still work.
- **Affiliate and ad links:** catch dead or hijacked landing pages before you pay for clicks.

## How it works

The Actor sends a light `HEAD` request (no page download) and falls back to `GET` only when a server rejects `HEAD`. Redirects are followed hop by hop so you see each step. Up to 100 URLs are checked in parallel, so 10,000 URLs usually take a few minutes.

For safety it never requests private, internal or localhost addresses, and it does not follow redirects that point to them.

## Input example

```json
{
  "urls": ["https://example.com", "http://example.com/old-page"],
  "followRedirects": true,
  "maxRedirects": 10,
  "useHeadRequests": true,
  "timeoutSecs": 20,
  "maxConcurrency": 20
}
```

## Output example

```json
{
  "url": "http://old-shop.example",
  "statusCode": 301,
  "redirectCount": 3,
  "redirectChain": [
    {"url": "http://old-shop.example", "statusCode": 301, "location": "https://old-shop.example/"},
    {"url": "https://old-shop.example/", "statusCode": 302, "location": "https://old-shop.example/new-page"},
    {"url": "https://old-shop.example/new-page", "statusCode": 308, "location": "https://shop.example/landing"}
  ],
  "finalUrl": "https://shop.example/landing",
  "finalStatusCode": 200,
  "isBroken": false,
  "isRedirectLoop": false,
  "responseTimeMs": 412,
  "contentType": "text/html",
  "error": null
}
```

## Pricing

You pay only for the URLs checked, and Apify platform usage is included in the price:

| What you get | Price per 1,000 URLs (free plan) |
|---|---|
| One checked URL with status, redirect chain and final URL | **$0.60** |

Paid Apify plans get an extra discount of up to 30%. Invalid inputs (not a web address) are saved with an error and are not charged.

## FAQ

**Does it render JavaScript redirects?** No. It checks HTTP redirects (3xx with a Location header), which is what search engines and most audits care about.

**Some site says 403 but works in my browser.** Some sites block automated requests. Try turning off "Try HEAD first" or setting a different User-Agent.


## Run it locally

```bash
pip install -r requirements.txt
apify run   # needs the Apify CLI: https://docs.apify.com/cli
```

Or skip the setup and [run it on Apify](https://apify.com/stesha/bulk-url-status-redirect-checker) with a free account.

## License

Apache-2.0. Made by Open Data Tools.
