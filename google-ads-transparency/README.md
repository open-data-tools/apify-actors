[![Run on Apify](https://img.shields.io/badge/Run%20on-Apify-246DFF?style=for-the-badge)](https://apify.com/stesha/google-ads-transparency-scraper)

> Ready to run in the cloud: open **[Google Ads Transparency Scraper on Apify](https://apify.com/stesha/google-ads-transparency-scraper)**, no setup or servers needed. This repository holds the full source code (Apache-2.0).

## What does Google Ads Transparency Scraper do?

**Google Ads Transparency Scraper** collects ads from the public [Google Ads Transparency Center](https://adstransparency.google.com/) and turns them into clean data. Give it an **advertiser name, advertiser ID or a website domain** and get every Google ad they run on **Search, YouTube, Maps, Play and Shopping**: the ad text, images, YouTube video links, when and where each ad ran, impressions, and audience targeting.

No Google account or login needed. Fast: hundreds of ads per minute.

### Why this Google Ads scraper?

- **The ad text, not just a screenshot**: headline, description, display URL and **sitelinks** of text ads, plus the **YouTube URL and video ID** of video ads.
- **Simple input**: type `HubSpot` or `hubspot.com`. Names are looked up for you, and brands that run several advertiser accounts are covered in one go.
- **Where and when**: first shown, last shown, days shown, running now, and a list of **every country** the ad ran in with its own dates.
- **Reach and targeting** (from Google's EU transparency data): impressions per country and per platform, and whether the advertiser used **demographics, locations, contextual signals or customer lists**, included or excluded.
- **All variants** of each creative and Google's **topic** label ID.
- **Filters**: country, date range, format (text, image, video), platform, minimum days shown, only running ads.
- **Monitor mode**: schedule it daily and get **only new ads** from your competitors.
- **Pay per ad** with a cheaper option when you skip details.

### Use cases

- **Competitor research**: see every ad a competitor runs, their offers, landing pages and how long each ad stays live. Ads that run for months are usually the winners.
- **Ad copy research**: collect headlines and descriptions across a market to write better ads.
- **YouTube creative research**: get the video links of competitors' YouTube ads.
- **Agency prospecting**: find businesses that advertise on Google and where.
- **Brand protection**: watch who advertises on your brand's domain.

## How to use it

1. Click **Try for free**.
2. Add **Advertisers** (names, `AR...` IDs or domains), **Website domains**, or paste Transparency Center URLs.
3. Optionally pick **Countries**, **Date range**, **Format** and **Platform**.
4. Click **Start**. Download the data as JSON, CSV, Excel or HTML, or use the API.

### Input examples

All ads of a brand in the UK and Germany in the last 30 days:

```json
{
  "advertisers": ["HubSpot"],
  "countries": ["GB", "DE"],
  "dateRange": "last-30-days",
  "maxAds": 300
}
```

Only YouTube video ads that ran for at least 60 days:

```json
{
  "domains": ["nike.com"],
  "platform": "YOUTUBE",
  "format": "VIDEO",
  "minDaysShown": 60
}
```

Fast list without details:

```json
{
  "advertisers": ["salesforce.com", "pipedrive.com"],
  "includeDetails": false,
  "includeAdText": false,
  "maxAds": 2000
}
```

Daily monitor of new competitor ads:

```json
{
  "advertisers": ["hubspot.com", "zoho.com"],
  "countries": ["US"],
  "onlyNewAds": true,
  "monitorName": "crm-google-ads"
}
```

Paste any Transparency Center URL (filters in the URL are kept):

```json
{
  "startUrls": [
    { "url": "https://adstransparency.google.com/?region=GB&domain=hubspot.com" },
    { "url": "https://adstransparency.google.com/advertiser/AR10072600183532683265/creative/CR18257458070336569345" }
  ]
}
```

## Output

One item per ad. A real text ad from the Transparency Center:

```json
{
  "creativeId": "CR02267283316816216065",
  "advertiserId": "AR10072600183532683265",
  "advertiserName": "Hubspot, Inc.",
  "domain": "hubspot.com",
  "format": "TEXT",
  "adUrl": "https://adstransparency.google.com/advertiser/AR10072600183532683265/creative/CR02267283316816216065",
  "headline": "AI-Powered Content - HubSpot AI Content Writer",
  "description": "Get a review-ready draft in minutes and reach your buyers sooner with HubSpot.",
  "displayUrl": "www.hubspot.com/",
  "sitelinks": ["HubSpot AEO Tool", "HubSpot AI Blog Writer", "HubSpot Pricing", "HubSpot Content Agent"],
  "firstShown": "2026-11-16T19:58:16+00:00",
  "lastShown": "2026-12-22T07:18:16+00:00",
  "daysShown": 36,
  "isActive": true
}
```

With details, each ad also has:

```json
{
  "regions": [
    {
      "regionCode": "IE", "regionName": "Ireland", "geoId": 2372,
      "firstShown": "2026-04-14", "lastShown": "2026-12-21",
      "impressionsMin": 1000, "impressionsMax": 2000,
      "impressionsByPlatform": [{ "platform": "GOOGLE_SEARCH", "impressionsMin": 1000, "impressionsMax": 2000 }]
    }
  ],
  "impressionsMin": 1000,
  "impressionsMax": 2000,
  "targeting": {
    "demographics": { "included": true, "excluded": false },
    "locations": { "included": true, "excluded": false },
    "contextualSignals": { "included": true, "excluded": true },
    "customerLists": { "included": false, "excluded": true }
  },
  "topicId": 10019,
  "variantCount": 1
}
```

Image ads have `imageUrl`, `imageWidth` and `imageHeight`. Video ads have `youtubeUrl`, `youtubeVideoId` and `videoThumbnailUrl`. The dataset has two views: **Overview** and **Regions & targeting**.

## How much does it cost?

You pay only for the ads you get, and Apify platform usage (including proxies) is included in the price:

| What you get | Price per 1,000 ads (free plan) |
|---|---|
| Ad with details (regions, dates, impressions, targeting, variants) | **$1.50** |
| Ad without details (`includeDetails: false`) | **$0.50** |

Paid Apify plans get an extra discount of up to 30%. Set **Maximum cost per run** in the run options to cap your spend; the Actor stops cleanly when it is reached. See the **Pricing** tab.

## Good to know

- **Impressions and targeting** come from Google's transparency data for ads shown in the EU and UK. For other regions Google publishes where and when an ad ran, not how often.
- Platform filtering works for ads shown since September 2023, as on the Transparency Center itself.
- Text ad content comes from Google's own ad preview. Some ad types (for example HTML5 display ads) have only an image preview.
- Google's numbers of ads per search are approximate ranges.

## FAQ

**Do I need a Google account?** No. The Transparency Center is public.

**Is it legal?** The Transparency Center is a public tool that Google provides so anyone can see ads. This Actor collects that published ad information. Check the rules that apply to your use. If unsure, ask a lawyer.

**How many ads can I get?** As many as the Transparency Center shows for your search. The Actor pages through to the end, or stops at your limit.

**Can I schedule it?** Yes. Create a schedule in Apify, turn on **Only new ads**, and connect Google Sheets, Slack, Make, Zapier or a webhook.

**Something does not work?** Open an issue on the **Issues** tab with your input and I will fix it quickly.


## Run it locally

```bash
pip install -r requirements.txt
apify run   # needs the Apify CLI: https://docs.apify.com/cli
```

Or skip the setup and [run it on Apify](https://apify.com/stesha/google-ads-transparency-scraper) with a free account.

## License

Apache-2.0. Made by Open Data Tools.
