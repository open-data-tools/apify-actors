# Test fixtures

- `real_record_SPE001-UA-20261220-97612.json`: one real record copied on 2026-12-21 from
  `https://procedure.prozorro.sale/api/search/byDateModified/2026-12-20T00:00:00.000Z?limit=3`
  (first element). The photo/document list was trimmed to 4 entries, and contact person names,
  phones and e-mails were replaced with placeholders, so no personal data is stored here.
- Synthetic records are generated in `tests/test_actor.py` (clearly marked `synthetic`) to test
  pagination, filters, land lots and finished auctions. They are not real auctions.
