# Open Data Tools: Apify Actors (open source)

Source code of the web data tools we publish in [Apify Store](https://apify.com/stesha). Each folder is a complete Apify Actor in Python: input schema, output schema, tests and a Dockerfile.

| Actor | What it does | Run in the cloud |
|---|---|---|
| [LinkedIn Ad Library Scraper](linkedin-ad-library) | Every ad a company runs on LinkedIn: copy, creatives, payer, dates, impressions by country, targeting. No login. | [Open on Apify](https://apify.com/stesha/linkedin-ad-library-scraper) |
| [Google Ads Transparency Scraper](google-ads-transparency) | Search, YouTube and display ads of any advertiser or domain from Google Ads Transparency Center. | [Open on Apify](https://apify.com/stesha/google-ads-transparency-scraper) |
| [SEO Audit & AI Search Readiness](seo-audit) | 0-100 SEO score and AI-search readiness score for pages or small sites, with a fix list. | [Open on Apify](https://apify.com/stesha/seo-audit-ai-search-readiness-checker) |
| [Bulk URL Status & Redirect Checker](url-status-checker) | Status codes, full redirect chains and broken links for thousands of URLs. | [Open on Apify](https://apify.com/stesha/bulk-url-status-redirect-checker) |
| [Prozorro.Sale Auctions Scraper](prozorro-sale-auctions) | Ukrainian state, municipal and bank-asset auctions as clean JSON/CSV, with Telegram alerts. | [Open on Apify](https://apify.com/stesha/prozorro-sale-auctions-scraper-ukraine) |

## Why run them on Apify

Running locally works, but on Apify you get scheduling, proxies, storage, API access, integrations (Make, Zapier, Google Sheets) and pay only per result. The free Apify plan covers small jobs.

## Contributing

Issues and pull requests are welcome. Please include a test (`tests/`) with any change.

## License

[Apache-2.0](LICENSE)
