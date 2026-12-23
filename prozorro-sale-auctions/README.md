[![Run on Apify](https://img.shields.io/badge/Run%20on-Apify-246DFF?style=for-the-badge)](https://apify.com/stesha/prozorro-sale-auctions-scraper-ukraine)

> Ready to run in the cloud: open **[Prozorro.Sale Auctions Scraper (Ukraine) on Apify](https://apify.com/stesha/prozorro-sale-auctions-scraper-ukraine)**, no setup or servers needed. This repository holds the full source code (Apache-2.0).

# Prozorro.Sale Auctions Scraper (Ukraine): property, land and privatization lots

Get Ukrainian state, municipal and bank-asset auctions from **Prozorro.Sale** as clean, English-keyed JSON, CSV or Excel. Filter by auction type, region, price, area, CAV code, organizer and auction date. Get price per square metre or per hectare, final prices and winners, and send new lots to **Telegram** every morning.

Prozorro.Sale is Ukraine's official e-auction system. It sells and leases buildings, warehouses, offices, land plots, privatized companies, bank collateral, timber and more, from organizers such as the State Property Fund, city councils and the Deposit Guarantee Fund.

**Українською:** опис нижче, в розділі [Українською](#українською).

## Why this scraper

- **Official open data API**, no browser and no proxies, so runs are fast and cheap.
- **Ready-to-use fields:** English region names, coordinates, area in sq m and ha, cadastral numbers, price per sq m and per ha, rent period, lease term, deadlines, photos and documents.
- **Deep filters:** category, status, region, keywords (any or all), exclude words, price, area, CAV classification code, organizer EDRPOU code, auction date range.
- **Monitoring built in:** "Only new since last run" plus Telegram bot messages or a webhook. Schedule it daily and get only fresh lots.
- **Details mode:** paste auction IDs or prozorro.sale links and get those lots, for example to track their status until the contract.
- **Results and winners:** final price, price change in %, number of bids, contract date, and the winner when it is a company.
- **No personal data:** contact names, phones, e-mails and bank accounts are removed, also from free text. Private persons are never named.

## Quick start

Open the **Input** tab, change what you need and press **Start**. Each example below is a full input you can paste into the JSON editor.

### 1. Commercial premises open for bids in Kyiv and Lviv

```json
{
  "categories": ["smallPrivatization", "legitimatePropertyLease", "commercialSell"],
  "onlyOpen": true,
  "regions": ["Kyiv", "Lviv"],
  "keywords": ["приміщення", "склад", "магазин"],
  "maxPrice": 5000000,
  "daysBack": 30
}
```

### 2. Farmland from 10 to 100 ha, with price per hectare

```json
{
  "categories": ["landSell", "landRental"],
  "minAreaHa": "10",
  "maxAreaHa": "100",
  "daysBack": 60,
  "maxItems": 500
}
```

Open the **Land plots** view in the results to compare `areaHa`, `pricePerHa` and `cadastralNumbers`.

### 3. Daily Telegram alerts about new lots

```json
{
  "categories": ["smallPrivatization", "legitimatePropertyLease"],
  "regions": ["Odesa"],
  "onlyNew": true,
  "daysBack": 3,
  "telegramBotToken": "<token from @BotFather>",
  "telegramChatId": "<your chat ID>"
}
```

Then add a schedule (Actor page > **Schedule**, for example every day at 08:00). Each run sends only lots it has not sent before.

### 4. Specific auctions by ID or link

```json
{
  "auctionIds": [
    "SPE001-UA-20261220-97612",
    "https://prozorro.sale/auction/LSE001-UA-20261221-58709/"
  ]
}
```

### 5. Finished auctions with final prices and winners (market research)

```json
{
  "onlyOpen": false,
  "statuses": ["complete"],
  "categories": ["smallPrivatization"],
  "daysBack": 90,
  "maxItems": 1000
}
```

Use the **Results and winners** view: start price, final price, `priceChangePercent`, number of bids and winner.

## Input

| Field | What it does |
| --- | --- |
| `categories` | Small or large privatization, land sale, land lease, state/municipal property lease, commercial lease or sale, basic sale, bank assets, timber, railway cargo, subsoil. Empty means all. |
| `onlyOpen` | On by default: only lots that are published and still open (being edited by the organizer or accepting applications). |
| `statuses` | Exact statuses when `onlyOpen` is off, e.g. `active_auction`, `complete`, `cancelled`. |
| `daysBack` | Look at lots created or updated in the last N days (1 to 365). |
| `regions` | Oblasts in English or Ukrainian: `Kyiv`, `Kyiv Oblast`, `Lviv`, `Одеська`. |
| `keywords`, `keywordsMode` | Words in the title or description, any (OR) or all (AND). Look-alike Latin letters in titles are handled, so `склад` also finds "cклад". |
| `excludeKeywords` | Drop lots that mention these words. |
| `minPrice`, `maxPrice` | Start price in UAH. For leases this is the rent per period, see `pricePeriod`. |
| `minAreaSqm`, `maxAreaSqm` | Area of buildings and premises. |
| `minAreaHa`, `maxAreaHa` | Area of land plots, decimals allowed. |
| `classificationCodes` | CAV codes or prefixes: `06000000-2` land, `04000000-8` real estate, `0423` offices, `34` vehicles. |
| `organizerCodes` | EDRPOU codes of the seller or the asset holder. |
| `auctionDateFrom`, `auctionDateTo` | Auction start date range (UTC). |
| `onlyNew` | Skip lots returned by earlier runs of this Actor (monitoring). |
| `telegramBotToken`, `telegramChatId` | Send each saved lot to your Telegram chat, group or channel. The token is stored as a secret. |
| `webhookUrl` | POST all saved lots as one JSON object at the end of the run. |
| `auctionIds` | Details mode: fetch these lots and ignore the search filters. |
| `maxItems`, `maxScanned` | Stop after this many results, or after reading this many records. |
| `includeDocuments` | Add links to photos and documents. |

## Output

One item per auction. Main fields:

| Field | Example |
| --- | --- |
| `auctionId`, `url` | `SPE001-UA-20261220-97612`, link to the lot page |
| `category`, `categoryTitle`, `auctionType` | `smallPrivatization`, "Small privatization", `english` |
| `status`, `statusTitle`, `openForBids` | `active_tendering`, "Accepting applications", `true` |
| `title`, `description` | Original Ukrainian text |
| `startPrice`, `currency`, `pricePeriod`, `leaseDuration` | 737300, `UAH`, `month` for leases, `P5Y` (5 years) |
| `minimalStep`, `guarantee`, `registrationFee` | 7373, 147460, 1729.4 |
| `region`, `regionUk`, `locality`, `latitude`, `longitude` | "Sumy", "Сумська область", "УЛЯНІВКА", 50.9759, 34.2926 |
| `areaSqm`, `usableAreaSqm`, `areaHa`, `areaSource` | 199.6, null, null, `text` or `structured` |
| `pricePerSqm`, `pricePerHa` | 3693.89, null |
| `cadastralNumbers`, `classificationId`, `classificationEn` | [], `04230000-9`, "Administrative office property" |
| `rectificationEndDate`, `tenderStartDate`, `tenderEndDate`, `auctionDate` | Deadlines and auction start, UTC |
| `sellerName`, `sellerEdrpou`, `assetHolderName`, `assetHolderEdrpou` | Organizer and balance holder |
| `bidsCount`, `finalPrice`, `priceChangePercent`, `contractDate` | After the auction |
| `winnerType`, `winnerName`, `winnerEdrpou` | `organization` with name and code, or `individual` with no name |
| `previousAuctionId`, `tenderAttempts` | History of repeated auctions |
| `photos`, `documents` | Links to public photos, notices and technical passports |

A full example is in `sample_output.json` (a real lot). In the Console, the results have three ready views: **Overview**, **Land plots** and **Results and winners**. Export to JSON, CSV, Excel or HTML, or read them through the Apify API.

## Telegram alerts in 2 minutes

1. In Telegram, open **@BotFather**, send `/newbot` and copy the token.
2. Send any message to your new bot. To get alerts in a group or channel, add the bot there.
3. Find your chat ID, for example with **@userinfobot** (for a channel you can also use `@channelname`).
4. Paste the token and the chat ID into the input and run. Each lot comes as a short message with price, place, area, deadline and a link. Up to 25 messages per run, then one summary with a link to all results.

## Integrations

Send results to Google Sheets, Slack, e-mail, Make, Zapier or n8n through Apify integrations, or use the built-in `webhookUrl`. You can also call the Actor from your own code with the Apify API.

## Pricing

You pay per auction saved to the dataset, not per record scanned, so filters keep the cost down. Lots that do not match your filters are free. Set a maximum cost per run in the run options and the Actor stops when it reaches it.

## FAQ

**Is this legal?** Yes. Prozorro.Sale publishes this data as open data for free reuse, including commercial use, provided the source is cited. Each item carries a `source` field for that.

**How fresh is the data?** It is read live from the official API at run time.

**Why is `areaSqm` sometimes empty or only part of a lot?** When the organizer gives a structured area, it is used (`areaSource: structured`). Otherwise the first area mentioned in the text is taken (`areaSource: text`). Check the lot page for lots with several buildings.

**Is this the same as Prozorro tenders?** No. Prozorro (prozorro.gov.ua) is public procurement, where the state buys. Prozorro.Sale is where the state and banks sell and lease assets. This Actor covers Prozorro.Sale.

**What are the times?** UTC, as published by the API. Kyiv time is UTC+2 in winter and UTC+3 in summer.

**Can I get the full history?** Raise `daysBack` (up to 365) and `maxScanned`. For older lots use details mode with their IDs.

## Українською

Парсер аукціонів **Prozorro.Sale**: приватизація, продаж і оренда землі, оренда державного та комунального майна, активи банків (ФГВФО), ліс, вагони. Дані з офіційного відкритого API.

- **Фільтри:** тип аукціону, статус, область, ключові слова (будь-яке або всі), слова-винятки, ціна, площа (кв. м і га), код CAV, ЄДРПОУ організатора, дата аукціону.
- **Корисні поля:** ціна за кв. м і за гектар, кадастрові номери, координати, строки подання заявок, фото і документи, фінальна ціна, переможець (якщо це юридична особа).
- **Моніторинг:** опція «Only new since last run» і розклад (щоранку), нові лоти приходять у Telegram або на ваш webhook.
- **Режим за ID:** вставте номери аукціонів або посилання з prozorro.sale.
- **Без персональних даних:** імена контактних осіб, телефони, e-mail і рахунки прибрано, фізичні особи не називаються.

Приклад: усі відкриті лоти з оренди приміщень у Києві до 20 000 грн на місяць:

```json
{
  "categories": ["legitimatePropertyLease"],
  "regions": ["Kyiv"],
  "maxPrice": 20000,
  "daysBack": 30
}
```

Оплата лише за збережені аукціони. Лоти, що не пройшли фільтри, безкоштовні.

## Feedback

Missing a field, a filter or an auction type? Open an issue on the **Issues** tab and it will be added.


## Run it locally

```bash
pip install -r requirements.txt
apify run   # needs the Apify CLI: https://docs.apify.com/cli
```

Or skip the setup and [run it on Apify](https://apify.com/stesha/prozorro-sale-auctions-scraper-ukraine) with a free account.

## License

Apache-2.0. Made by Open Data Tools.
