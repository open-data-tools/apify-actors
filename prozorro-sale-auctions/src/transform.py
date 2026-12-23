"""Turn raw Prozorro.Sale procedure records into clean, flat, English-keyed items.

Personal data is left out on purpose: contact person names, phone numbers,
e-mails and bank account numbers that the API carries are never copied.
"""

from __future__ import annotations

import re
from typing import Any

AUCTION_URL = 'https://prozorro.sale/auction/{auction_id}/'

# sellingMethod prefix (part before the first '-') -> category key used in input/output.
CATEGORY_BY_PREFIX: dict[str, str] = {
    'smallPrivatization': 'smallPrivatization',
    'largePrivatization': 'largePrivatization',
    'landSell': 'landSell',
    'landRental': 'landRental',
    'landArrested': 'landSell',
    'legitimatePropertyLease': 'legitimatePropertyLease',
    'commercialPropertyLease': 'commercialPropertyLease',
    'commercialSell': 'commercialSell',
    'basicSell': 'basicSell',
    'alienation': 'basicSell',
    'dgf': 'bankAssets',
    'nonperformingLoans': 'bankAssets',
    'timber': 'timber',
    'railwayCargo': 'railwayCargo',
    'subsoil': 'subsoil',
}

CATEGORY_TITLES: dict[str, str] = {
    'smallPrivatization': 'Small privatization',
    'largePrivatization': 'Large privatization',
    'landSell': 'Land sale',
    'landRental': 'Land lease',
    'legitimatePropertyLease': 'State/municipal property lease',
    'commercialPropertyLease': 'Commercial property lease',
    'commercialSell': 'Commercial sale',
    'basicSell': 'Basic sale',
    'bankAssets': 'Bank assets (Deposit Guarantee Fund)',
    'timber': 'Timber',
    'railwayCargo': 'Railway cargo',
    'subsoil': 'Subsoil use permit',
    'other': 'Other',
}

STATUS_TITLES: dict[str, str] = {
    'active_rectification': 'Being edited by organizer',
    'active_tendering': 'Accepting applications',
    'active_auction': 'Auction in progress',
    'active_qualification': 'Winner qualification',
    'active_awarded': 'Winner awarded',
    'pending_payment': 'Waiting for payment',
    'pending_admission': 'Waiting for admission',
    'complete': 'Completed (sold / leased)',
    'unsuccessful': 'Unsuccessful',
    'cancelled': 'Cancelled',
}

# Ukrainian oblast name stem -> English name. Matching is done on lowercase stems.
REGIONS: list[tuple[str, str]] = [
    ('вінниц', 'Vinnytsia'),
    ('волин', 'Volyn'),
    ('дніпропетров', 'Dnipropetrovsk'),
    ('донец', 'Donetsk'),
    ('житомир', 'Zhytomyr'),
    ('закарпат', 'Zakarpattia'),
    ('запорі', 'Zaporizhzhia'),
    ('івано-франків', 'Ivano-Frankivsk'),
    ('київська', 'Kyiv Oblast'),
    ('київ', 'Kyiv'),
    ('кіровоград', 'Kirovohrad'),
    ('луган', 'Luhansk'),
    ('львів', 'Lviv'),
    ('миколаїв', 'Mykolaiv'),
    ('одес', 'Odesa'),
    ('полтав', 'Poltava'),
    ('рівнен', 'Rivne'),
    ('сумськ', 'Sumy'),
    ('тернопіль', 'Ternopil'),
    ('харків', 'Kharkiv'),
    ('херсон', 'Kherson'),
    ('хмельниц', 'Khmelnytskyi'),
    ('черкас', 'Cherkasy'),
    ('чернівец', 'Chernivtsi'),
    ('чернігів', 'Chernihiv'),
    ('автономна республіка крим', 'Crimea'),
    ('крим', 'Crimea'),
    ('севастопол', 'Sevastopol'),
]

_AREA_SQM_RE = re.compile(r'(\d[\d\s]*(?:[.,]\d+)?)\s*(?:кв\.?\s*м|м\s*2|м²)', re.IGNORECASE)
_AREA_HA_RE = re.compile(r'(\d[\d\s]*(?:[.,]\d+)?)\s*га\b', re.IGNORECASE)


def text(value: Any) -> str | None:
    """Return Ukrainian (or English) text from a multilingual {'uk_UA': ..., 'en_US': ...} value."""
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, dict):
        for key in ('uk_UA', 'en_US', 'ru_RU'):
            v = value.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return None


_EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
_PHONE_RE = re.compile(r'(?<![\w/])(?:\+?38)?[\s(-]*0\d{2}[\s)-]*\d{2,3}[\s-]*\d{2}[\s-]*\d{2,3}(?![\w/])')
_CONTACT_RE = re.compile(r'(контактн\w*\s+особ\w*|відповідальн\w*\s+особ\w*)\s*[:\-–—]?\s*[^.;,\n]*', re.IGNORECASE)


def scrub(value: str | None) -> str | None:
    """Remove contact persons' names, phone numbers and e-mails that organizers put into free text."""
    if not value:
        return value
    value = _EMAIL_RE.sub('[e-mail removed]', value)
    value = _CONTACT_RE.sub(lambda m: m.group(1) + ': [removed]', value)
    value = _PHONE_RE.sub('[phone removed]', value)
    return value


def text_en(value: Any) -> str | None:
    if isinstance(value, dict):
        v = value.get('en_US')
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def category_of(selling_method: str | None) -> str:
    if not selling_method:
        return 'other'
    prefix = selling_method.split('-', 1)[0]
    if prefix in CATEGORY_BY_PREFIX:
        return CATEGORY_BY_PREFIX[prefix]
    for known, cat in CATEGORY_BY_PREFIX.items():
        if prefix.startswith(known):
            return cat
    return 'other'


def region_en(region_uk: str | None) -> str | None:
    if not region_uk:
        return None
    low = region_uk.lower().replace('’', "'")
    for stem, name in REGIONS:
        if stem in low:
            return name
    return None


def region_matches(item: dict[str, Any], wanted: list[str]) -> bool:
    if not wanted:
        return True
    haystack = ' '.join(filter(None, [item.get('region'), item.get('regionUk')])).lower()
    return any(w.strip().lower() in haystack for w in wanted if w.strip())


def _num(s: str) -> float | None:
    try:
        return float(s.replace(' ', '').replace('\u00a0', '').replace(',', '.'))
    except ValueError:
        return None


def parse_area(*texts: str | None) -> tuple[float | None, float | None]:
    """Best-effort area from free text: (square metres, hectares). Takes the first match."""
    sqm = ha = None
    for t in texts:
        if not t:
            continue
        if sqm is None:
            m = _AREA_SQM_RE.search(t)
            if m:
                sqm = _num(m.group(1))
        if ha is None:
            m = _AREA_HA_RE.search(t)
            if m:
                ha = _num(m.group(1))
    return sqm, ha


def _amount(obj: Any) -> float | None:
    if isinstance(obj, dict) and isinstance(obj.get('amount'), (int, float)):
        return float(obj['amount'])
    return None


def _org(entity: Any) -> dict[str, Any]:
    """Organization name and code only. Contact persons, phones and e-mails are dropped."""
    if not isinstance(entity, dict):
        return {}
    ident = entity.get('identifier') or {}
    addr = entity.get('address') or {}
    name = text(ident.get('legalName')) or text(entity.get('name'))
    if name and name.lower() in ('відсутній', 'відсутня', '-'):
        name = None
    code = ident.get('id') if ident.get('scheme') == 'UA-EDR' else None
    if code in ('00000000', '', None):
        code = None
    return {
        'name': name,
        'edrpou': code,
        'region': text(addr.get('region')),
        'locality': text(addr.get('locality')),
    }


def transform(raw: dict[str, Any], include_documents: bool = True) -> dict[str, Any]:
    items = raw.get('items') or []
    first = items[0] if items else {}
    first_addr = first.get('address') or {}
    seller = _org(raw.get('sellingEntity'))
    holder = _org(raw.get('assetHolder'))

    region_uk = text(first_addr.get('region')) or seller.get('region')
    locality = text(first_addr.get('locality'))
    title = text(raw.get('title'))
    description = scrub(text(raw.get('description')))

    selling_method = raw.get('sellingMethod')
    category = category_of(selling_method)
    status = raw.get('status')
    value = raw.get('value') or {}

    # Area: structured item properties first (land: itemProps.landArea in ha; buildings:
    # itemProps/reProps.totalObjectArea in sq m), then the first area mentioned in the text.
    area_ha = sqm_sum = usable_sum = None
    cadastral_numbers: list[str] = []
    for it in items:
        for props in (it.get('itemProps') or {}, it.get('reProps') or {}):
            land_area = props.get('landArea')
            if isinstance(land_area, (int, float)) and land_area > 0:
                area_ha = (area_ha or 0.0) + float(land_area)
            total = props.get('totalObjectArea')
            if isinstance(total, (int, float)) and total > 0:
                sqm_sum = (sqm_sum or 0.0) + float(total)
            usable = props.get('usableArea')
            if isinstance(usable, (int, float)) and usable > 0:
                usable_sum = (usable_sum or 0.0) + float(usable)
            cad = props.get('cadastralNumber')
            if isinstance(cad, str) and cad.strip() and cad.strip() not in cadastral_numbers:
                cadastral_numbers.append(cad.strip())
    t_sqm, t_ha = parse_area(title, description)
    area_sqm = round(sqm_sum, 4) if sqm_sum is not None else t_sqm
    ha_structured = area_ha is not None
    area_ha = round(area_ha, 6) if ha_structured else t_ha
    if sqm_sum is not None or ha_structured:
        area_source = 'structured'
    elif t_sqm is not None or t_ha is not None:
        area_source = 'text'
    else:
        area_source = None

    classification_ids = sorted({
        (it.get('classification') or {}).get('id') for it in items if (it.get('classification') or {}).get('id')
    })
    winner = _winner(raw)
    start_price = _amount(value)
    final_price = _final_price(raw)

    location = first.get('location') or {}
    lat = location.get('latitude')
    lon = location.get('longitude')

    auction_id = raw.get('auctionId')
    out: dict[str, Any] = {
        'auctionId': auction_id,
        'procedureId': raw.get('_id'),
        'url': AUCTION_URL.format(auction_id=auction_id) if auction_id else None,
        'category': category,
        'categoryTitle': CATEGORY_TITLES.get(category, category),
        'sellingMethod': selling_method,
        'status': status,
        'statusTitle': STATUS_TITLES.get(status or '', status),
        'title': title,
        'description': description,
        'startPriceUah': _amount(value) if value.get('currency', 'UAH') == 'UAH' else None,
        'startPrice': start_price,
        'currency': value.get('currency'),
        'vatIncluded': value.get('valueAddedTaxIncluded'),
        'vatCharged': raw.get('valueAddedTaxCharged'),
        'minimalStep': _amount(raw.get('minimalStep')),
        'guarantee': _amount(raw.get('guarantee')),
        'registrationFee': _amount(raw.get('registrationFee')),
        'pricePeriod': raw.get('valuePeriod'),
        'leaseDuration': raw.get('leaseDuration'),
        'auctionType': _auction_type(selling_method),
        'region': region_en(region_uk),
        'regionUk': region_uk,
        'locality': locality,
        'latitude': float(lat) if _is_float(lat) else None,
        'longitude': float(lon) if _is_float(lon) else None,
        'areaSqm': area_sqm,
        'areaHa': area_ha,
        'usableAreaSqm': round(usable_sum, 4) if usable_sum is not None else None,
        'areaSource': area_source,
        'pricePerSqm': round(start_price / area_sqm, 2) if start_price and area_sqm else None,
        'pricePerHa': round(start_price / area_ha, 2) if start_price and area_ha else None,
        'cadastralNumbers': cadastral_numbers,
        'classificationId': (first.get('classification') or {}).get('id'),
        'classification': text((first.get('classification') or {}).get('description')),
        'classificationEn': text_en((first.get('classification') or {}).get('description')),
        'classificationIds': classification_ids,
        'itemsCount': len(items),
        'ownershipType': raw.get('ownershipType'),
        'tenderAttempts': raw.get('tenderAttempts'),
        'previousAuctionId': raw.get('previousAuctionId'),
        'datePublished': raw.get('datePublished'),
        'dateModified': raw.get('dateModified'),
        'rectificationEndDate': (raw.get('rectificationPeriod') or {}).get('endDate'),
        'tenderStartDate': (raw.get('tenderPeriod') or {}).get('startDate'),
        'tenderEndDate': (raw.get('tenderPeriod') or {}).get('endDate'),
        'openForBids': status in OPEN_STATUSES,
        'auctionDate': (raw.get('auctionPeriod') or {}).get('startDate'),
        'inspectionInfo': scrub(text(raw.get('accessDetails'))),
        'sellerName': seller.get('name'),
        'sellerEdrpou': seller.get('edrpou'),
        'sellerRegion': region_en(seller.get('region')),
        'assetHolderName': holder.get('name'),
        'assetHolderEdrpou': holder.get('edrpou'),
        'bidsCount': len(raw.get('bids') or []) if 'bids' in raw else None,
        'finalPrice': final_price,
        'priceChangePercent': round((final_price - start_price) / start_price * 100, 2) if final_price and start_price else None,
        'winnerType': winner.get('type'),
        'winnerName': winner.get('name'),
        'winnerEdrpou': winner.get('edrpou'),
        'contractDate': _contract_date(raw),
        'source': 'Prozorro.Sale open data (prozorro.sale)',
    }
    if include_documents:
        docs = raw.get('documents') or []
        out['photos'] = [d.get('url') for d in docs if d.get('documentType') == 'illustration' and d.get('url')]
        out['documents'] = [
            {'title': text(d.get('title')), 'type': d.get('documentType'), 'url': d.get('url')}
            for d in docs
            if d.get('documentType') != 'illustration' and d.get('url')
        ]
    return out


OPEN_STATUSES = ('active_rectification', 'active_tendering')


def _auction_type(selling_method: str | None) -> str | None:
    """english (price goes up), dutch (price goes down), etc. Taken from the sellingMethod suffix."""
    if not selling_method or '-' not in selling_method:
        return None
    return selling_method.split('-', 1)[1].split('-', 1)[0] or None


def _masked(s: str | None) -> bool:
    return bool(s) and '*' in s


def _winner(raw: dict[str, Any]) -> dict[str, Any]:
    """Who won. Organizations (EDRPOU code) are named; private persons and sole proprietors
    are reported only as a type, never by name or tax number (the API masks them anyway)."""
    parties: list[Any] = []
    for contract in raw.get('contracts') or []:
        parties.extend(contract.get('buyers') or [])
    if not parties:
        for award in raw.get('awards') or []:
            if award.get('status') in ('active', 'pending', 'pending_payment', 'pending_waiting', 'pending_admission'):
                parties.extend(award.get('buyers') or [])
    for party in parties:
        if not isinstance(party, dict):
            continue
        ident = party.get('identifier') or {}
        scheme = ident.get('scheme') or ''
        if scheme == 'UA-EDR':
            name = text(ident.get('legalName')) or text(party.get('name'))
            code = ident.get('id')
            if _masked(name) or _masked(code):
                return {'type': 'organization'}
            return {'type': 'organization', 'name': name, 'edrpou': code}
        if scheme.startswith('UA-IPN') or scheme:
            return {'type': 'individual'}
    return {}


def _contract_date(raw: dict[str, Any]) -> str | None:
    for contract in raw.get('contracts') or []:
        if contract.get('dateSigned'):
            return contract['dateSigned']
    return None


def _is_float(v: Any) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def _final_price(raw: dict[str, Any]) -> float | None:
    """Winning price, if an award or contract exists."""
    for contract in raw.get('contracts') or []:
        amt = _amount(contract.get('value'))
        if amt is not None:
            return amt
    for award in raw.get('awards') or []:
        if award.get('status') in ('active', 'pending', 'pending_payment', 'pending_waiting'):
            amt = _amount(award.get('value'))
            if amt is not None:
                return amt
    return None


# Real lot titles mix Latin look-alike letters into Ukrainian words ("cклад" with a Latin c).
# Both the text and the keywords are folded the same way, so English keywords still work.
_FOLD = str.maketrans({'a': 'а', 'c': 'с', 'e': 'е', 'i': 'і', 'o': 'о', 'p': 'р', 'x': 'х', 'y': 'у',
                       'k': 'к', 'm': 'м', 't': 'т', 'h': 'н', '’': "'", 'ʼ': "'", '`': "'"})


def fold(s: str) -> str:
    return ' '.join(s.lower().translate(_FOLD).split())


def _norm_cav(code: str) -> str:
    """'06000000-2' -> '06', '04230000' -> '0423'. Used as a prefix of item classification codes."""
    digits = code.strip().split('-', 1)[0].strip()
    digits = ''.join(ch for ch in digits if ch.isdigit())
    return digits.rstrip('0') or digits[:2]


def _date_part(value: str | None) -> str | None:
    return value[:10] if isinstance(value, str) and len(value) >= 10 else None


def matches(item: dict[str, Any], *, categories: list[str], statuses: list[str], regions: list[str],
            keywords: list[str], min_price: float | None, max_price: float | None,
            keywords_mode: str = 'any', exclude_keywords: list[str] | None = None,
            classification_codes: list[str] | None = None, organizer_codes: list[str] | None = None,
            auction_date_from: str | None = None, auction_date_to: str | None = None,
            min_area_sqm: float | None = None, max_area_sqm: float | None = None,
            min_area_ha: float | None = None, max_area_ha: float | None = None) -> bool:
    if categories and item['category'] not in categories:
        return False
    if statuses and item['status'] not in statuses:
        return False
    if not region_matches(item, regions):
        return False
    hay = fold(' '.join(filter(None, [item.get('title'), item.get('description')])))
    words = [fold(k) for k in keywords if k and k.strip()]
    if words:
        hits = [w in hay for w in words]
        if not (all(hits) if keywords_mode == 'all' else any(hits)):
            return False
    if exclude_keywords and any(fold(k) in hay for k in exclude_keywords if k and k.strip()):
        return False
    if classification_codes:
        prefixes = [_norm_cav(c) for c in classification_codes if c and c.strip()]
        codes = [c.split('-', 1)[0] for c in item.get('classificationIds') or []]
        if prefixes and not any(code.startswith(pref) for code in codes for pref in prefixes):
            return False
    if organizer_codes:
        wanted = {c.strip() for c in organizer_codes if c and c.strip()}
        if wanted and not ({item.get('sellerEdrpou'), item.get('assetHolderEdrpou')} & wanted):
            return False
    if auction_date_from or auction_date_to:
        day = _date_part(item.get('auctionDate'))
        if day is None:
            return False
        if auction_date_from and day < auction_date_from[:10]:
            return False
        if auction_date_to and day > auction_date_to[:10]:
            return False
    price = item.get('startPrice')
    if min_price is not None and (price is None or price < min_price):
        return False
    if max_price is not None and (price is None or price > max_price):
        return False
    for value, lo, hi in ((item.get('areaSqm'), min_area_sqm, max_area_sqm), (item.get('areaHa'), min_area_ha, max_area_ha)):
        if lo is not None and (value is None or value < lo):
            return False
        if hi is not None and (value is None or value > hi):
            return False
    return True
