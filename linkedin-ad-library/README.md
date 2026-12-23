[![Run on Apify](https://img.shields.io/badge/Run%20on-Apify-246DFF?style=for-the-badge)](https://apify.com/stesha/linkedin-ad-library-scraper)

> Ready to run in the cloud: open **[LinkedIn Ad Library Scraper on Apify](https://apify.com/stesha/linkedin-ad-library-scraper)**, no setup or servers needed. This repository holds the full source code (Apache-2.0).

## What does LinkedIn Ad Library Scraper do?

**LinkedIn Ad Library Scraper** extracts ads from the public [LinkedIn Ad Library](https://www.linkedin.com/ad-library/home) and turns them into clean, structured data. Search by **company, keyword or the entity that paid for the ads**, filter by **country and date**, and get every ad with its copy, creatives, destination URL, payer, run dates, **impressions by country** and **targeting**.

No LinkedIn account, cookies or login needed. Fast HTTP scraping, typically **50 ads with full details in about 20 seconds**.

### Why this LinkedIn ads scraper?

- **All ad formats**: single image, video, carousel, document, thought leader (employee or founder) ads, text, message, conversation, spotlight, follower, job and event ads.
- **Full details in one run**: payer ("Paid for by"), run dates, days running, active status, total impressions as text **and as numbers** (`impressionsMin`, `impressionsMax`), impressions by country with **estimated impressions per country**, language and location targeting, and which targeting parameters (audience, company, job, interests) were used or excluded.
- **Creatives you can use**: image URLs, the best-quality **MP4 video file** plus every rendition, video poster, carousel cards with their own titles and links, document title, page count and cover pages.
- **Simple input**: type company names or IDs and keywords, or paste any Ad Library URL. You do not have to build URLs yourself.
- **Monitor mode**: schedule the Actor daily and get **only new ads** your competitors launched since the last run.
- **Filters**: by format, minimum impressions, only running ads, only thought leader ads.
- **Clean URLs**: LinkedIn's own tracking parameters are removed, the advertiser's UTM tags are kept, so you see their campaign naming.

### What can you use it for?

- **Competitor research**: see every ad a competitor runs, which offers and hooks they test and how long each ad stays live (long-running ads are usually the winners).
- **Market and creative research**: collect hundreds of ads in your industry by keyword and study formats, headlines and CTAs.
- **Agency prospecting**: find companies that advertise on LinkedIn and which agency pays for their ads.
- **Monitoring**: get a daily feed of new competitor ads in Google Sheets, Slack or email through Apify integrations.
- **AI workflows**: feed structured ad data into ChatGPT, Claude or your own agents.

## How to scrape the LinkedIn Ad Library

1. Click **Try for free**.
2. Enter one or more **Companies** (for example `HubSpot` or the company ID `68529`), **Keywords**, or paste **Ad Library URLs**.
3. Optionally set **Countries**, **Date range** and filters.
4. Click **Start** and download your data as JSON, CSV, Excel or HTML, or use the API.

### Input examples

All ads of one company in Germany and France in the last 30 days:

```json
{
  "companies": ["HubSpot"],
  "countries": ["DE", "FR"],
  "dateRange": "last-30-days",
  "maxAds": 200
}
```

Exact company by ID, only video ads with at least 100,000 impressions:

```json
{
  "companies": ["68529"],
  "formats": ["VIDEO"],
  "minImpressions": 100000
}
```

Keyword research across an industry, cheap list without details:

```json
{
  "keywords": ["CRM", "sales software"],
  "countries": ["US"],
  "includeDetails": false,
  "maxAds": 1000
}
```

Daily monitor of new competitor ads (schedule this run):

```json
{
  "companies": ["Salesforce", "Pipedrive", "Zoho"],
  "onlyNewAds": true,
  "monitorName": "crm-competitors"
}
```

Paste any LinkedIn Ad Library URL with your filters, or single ad URLs:

```json
{
  "startUrls": [
    { "url": "https://www.linkedin.com/ad-library/search?accountOwner=nvidia&countries=US&dateOption=last-30-days" },
    { "url": "https://www.linkedin.com/ad-library/detail/1667461494" }
  ]
}
```

### Input options

| Field | What it does |
| --- | --- |
| `companies` | Company names, numeric IDs or company page URLs. A numeric ID gives exact results; a name matches every advertiser with that name. |
| `keywords` | Words to find in ads. Combined with companies, each company is searched for each keyword. |
| `payers` | Search by "Paid for by", for example an agency. |
| `startUrls` | Ad Library search URLs, single ad URLs or company page URLs. |
| `countries` | Two-letter country codes, for example `US`, `GB`, `DE`. |
| `dateRange` | `any`, `last-30-days`, `current-month`, `current-year`, `last-year` or `custom-date-range` with `startDate` and `endDate`. |
| `formats` | Keep only selected formats. |
| `activeOnly` | Keep only ads that are running now. |
| `minImpressions` | Keep ads whose impression range reaches this number. |
| `thoughtLeaderOnly` | Keep only ads posted from a person's profile. |
| `includeDetails` | Open every ad for payer, dates, impressions, targeting and media (default on). |
| `maxAds`, `maxAdsPerSearch` | Limits. `0` means no limit. |
| `onlyNewAds`, `monitorName` | Monitor mode: return only ads not seen in earlier runs. |
| `proxyConfiguration` | Apify Proxy is on by default. |

## Output

You get one item per ad. Here is a real thought leader ad from the library (text shortened, the person's details left out here):

```json
{
  "adId": "1744269966",
  "adUrl": "https://www.linkedin.com/ad-library/detail/1744269966",
  "format": "SINGLE_IMAGE",
  "formatLabel": "Single Image Ad",
  "advertiserName": "Outreach",
  "advertiserId": "3559595",
  "advertiserUrl": "https://www.linkedin.com/company/3559595",
  "advertiserType": "company",
  "paidBy": "Outreach Corporation",
  "isThoughtLeaderAd": true,
  "member": {
    "name": "…",
    "headline": "Chief Executive Officer at Outreach",
    "profileUrl": "https://www.linkedin.com/in/…",
    "imageUrl": "https://media.licdn.com/dms/image/v2/…"
  },
  "headline": null,
  "body": "I'll admit a bias here. I think Outreach customers are smarter.\nServiceNow is seeing a 30%+ conversion rate.\nRead the fu...",
  "clickUrl": "https://lnkd.in/edqPHYhS",
  "clickDomain": "lnkd.in",
  "imageUrls": [
    "https://media.licdn.com/dms/image/v2/D4E22AQEh3mu9geegcQ/feedshare-shrink_1280/0/1796763101573?e=1"
  ],
  "startDate": "2026-12-20",
  "endDate": "2026-12-22",
  "daysRunning": 3,
  "isActive": true,
  "impressions": "< 1k",
  "impressionsMin": 0,
  "impressionsMax": 1000,
  "impressionsByCountry": [
    {
      "country": "United Kingdom",
      "share": "100%",
      "sharePercent": 100.0,
      "estimatedImpressionsMin": 0,
      "estimatedImpressionsMax": 1000
    }
  ],
  "targeting": {
    "language": [
      "English"
    ],
    "location": [
      "Italy",
      "Sweden",
      "Luxembourg",
      "Ireland",
      "Belgium",
      "Norway",
      "Portugal",
      "Finland",
      "Germany",
      "Switzerland",
      "Netherlands",
      "Denmark",
      "Austria",
      "United Kingdom"
    ],
    "locationExcluded": [],
    "parametersUsed": {
      "audience": {
        "label": "Audience",
        "targeted": true,
        "excluded": true
      },
      "company": {
        "label": "Company",
        "targeted": false,
        "excluded": true
      },
      "job": {
        "label": "Job",
        "targeted": true,
        "excluded": true
      }
    }
  },
  "hashtags": [
    "Sales"
  ],
  "mentions": [
    {
      "name": "Outreach",
      "url": "https://www.linkedin.com/company/outreach-saas"
    }
  ],
  "source": "Outreach",
  "scrapedAt": "2026-12-22T08:01:12+00:00"
}
```

Other fields you may see: `video` (best MP4 file, poster and every rendition), `headline`, `description`, `ctas`, `imageUrls`, `carouselCards` (title, image and link of each card), `document` (title, page count, cover images), `mentions`, `bodyLinks`, `runDatesRaw` and `detailsError` if one ad page could not be opened.

The dataset has three ready views: **Overview**, **Creatives** and **Reach & targeting**.

## How much does it cost?

You pay only for the ads you get, and Apify platform usage is included in the price:

| What you get | Price per 1,000 ads (free plan) |
|---|---|
| Ad with details (payer, run dates, impressions by country, targeting, media) | **$2.00** |
| Ad without details (`includeDetails: false`) | **$1.00** |

Paid Apify plans get an extra discount of up to 30%. For example, 1,000 ads of one company with full details cost $2. Set **Maximum cost per run** in the run options to cap your spend; the Actor stops cleanly when it is reached. See the **Pricing** tab for the current price.

## Good to know

- LinkedIn shows **impressions and targeting mainly for ads shown in the EU** (Digital Services Act). For other ads the library shows the creative, advertiser and payer only, and so does this Actor.
- Impressions are ranges given by LinkedIn (for example `5k-10k`). `estimatedImpressionsMin/Max` per country are our estimates from the range and the country share.
- A company **name** search returns every advertiser whose name matches. Use the numeric company ID (from the advertiser URL in the output) for exact results.
- Video and image URLs are signed by LinkedIn and expire after some time, so download files you want to keep.

## FAQ

**Do I need a LinkedIn account or cookies?** No. The Ad Library is public.

**Is it legal to scrape the LinkedIn Ad Library?** The Ad Library is a public transparency tool. This Actor collects ad information that LinkedIn publishes. Thought leader ads include the public name and headline of the person who posted them; do not use personal data for purposes it was not published for, and check the rules that apply to you. If unsure, ask a lawyer.

**How many ads can I get?** As many as the Ad Library shows for your search. The Actor follows the library's pagination to the end.

**Can I schedule it?** Yes. Create a schedule in Apify and turn on **Only new ads** to receive just the fresh ones, then connect Google Sheets, Slack, Make, Zapier or a webhook.

**Something does not work?** Open an issue on the **Issues** tab with your input and I will fix it quickly.


## Run it locally

```bash
pip install -r requirements.txt
apify run   # needs the Apify CLI: https://docs.apify.com/cli
```

Or skip the setup and [run it on Apify](https://apify.com/stesha/linkedin-ad-library-scraper) with a free account.

## License

Apache-2.0. Made by Open Data Tools.
