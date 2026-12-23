"""Parsing of LinkedIn Ad Library HTML (search pages, pagination fragments and ad detail pages).

The pages are server-rendered. We rely on stable hooks (data-tracking-control-name values and
BEM-style class names such as about-ad__paying-entity) rather than utility CSS classes, and keep
every field optional so one changed block never breaks the whole ad.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag

BASE = 'https://www.linkedin.com'
DETAIL_RE = re.compile(r'/ad-library/detail/(\d+)')

# Right-rail format label -> stable enum. Unknown labels fall back to an upper-snake version.
FORMAT_LABELS = {
    'single image ad': 'SINGLE_IMAGE',
    'image ad': 'SINGLE_IMAGE',
    'video ad': 'VIDEO',
    'carousel ad': 'CAROUSEL',
    'document ad': 'DOCUMENT',
    'text ad': 'TEXT',
    'message ad': 'MESSAGE',
    'conversation ad': 'CONVERSATION',
    'spotlight ad': 'SPOTLIGHT',
    'follower ad': 'FOLLOWER',
    'follow company ad': 'FOLLOWER',
    'job ad': 'JOB',
    'jobs ad': 'JOB',
    'event ad': 'EVENT',
    'linkedin article ad': 'ARTICLE',
    'article ad': 'ARTICLE',
    'newsletter ad': 'NEWSLETTER',
}
# Preview-card class -> format, used when the detail page is not fetched.
CARD_FORMATS = [
    ('carousel', 'CAROUSEL'),
    ('native-document', 'DOCUMENT'),
    ('document', 'DOCUMENT'),
    ('video', 'VIDEO'),
    ('linkedin-article', 'ARTICLE'),
    ('article', 'ARTICLE'),
    ('spotlight', 'SPOTLIGHT'),
    ('follow', 'FOLLOWER'),
    ('job', 'JOB'),
    ('event', 'EVENT'),
    ('conversation', 'CONVERSATION'),
    ('message', 'MESSAGE'),
    ('text-ad', 'TEXT'),
    ('status-update', 'SINGLE_IMAGE'),
]
MONTHS = {m: i for i, m in enumerate(
    ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], start=1)}
TRACKING_PARAMS = {'trk', 'trackingId', 'lipi', 'refId', 'original_referer'}


# ---------------------------------------------------------------- small helpers

def soup_of(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, 'lxml')


def clean_text(s: str | None) -> str | None:
    if s is None:
        return None
    s = s.replace('\xa0', ' ')
    s = re.sub(r'[ \t\r\f\v]+', ' ', s)
    s = re.sub(r' *\n *', '\n', s)
    s = re.sub(r'\n{3,}', '\n\n', s).strip()
    return s or None


def text_of(el: Tag | None) -> str | None:
    if el is None:
        return None
    return clean_text(el.get_text('\n' if el.name in ('p', 'div') else ' ', strip=False))


def one_line(el: Tag | None) -> str | None:
    t = text_of(el)
    return re.sub(r'\s+', ' ', t).strip() if t else None


def abs_url(u: str | None) -> str | None:
    if not u:
        return None
    u = u.strip()
    if u.startswith('//'):
        u = 'https:' + u
    elif u.startswith('/'):
        u = BASE + u
    return u


def strip_tracking(u: str | None) -> str | None:
    """Removes LinkedIn's own tracking parameters (trk=...) and keeps the advertiser's UTM tags."""
    u = abs_url(u)
    if not u:
        return None
    try:
        p = urlsplit(u)
    except ValueError:
        return u
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k not in TRACKING_PARAMS]
    frag = p.fragment
    if frag.startswith('trk=') or '&trk=' in frag:
        frag = re.sub(r'(^|&)trk=[^&]*', '', frag).lstrip('&')
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q, doseq=True), frag))


def img_url(img: Tag | None) -> str | None:
    if img is None:
        return None
    for attr in ('data-delayed-url', 'src', 'data-src', 'data-ghost-url'):
        v = img.get(attr)
        if v and not v.startswith('data:') and 'static.licdn.com/aero' not in v:
            return abs_url(v)
    return None


def tracked(root: Tag, *names: str) -> list[Tag]:
    out = []
    for n in names:
        out.extend(root.select(f'[data-tracking-control-name="{n}"]'))
    return out


def first_tracked(root: Tag, *names: str) -> Tag | None:
    for n in names:
        el = root.select_one(f'[data-tracking-control-name="{n}"]')
        if el is not None:
            return el
    return None


def entity_from_url(u: str | None) -> tuple[str | None, str | None]:
    """('company', '1441') / ('member', 'lisagevelber') / (None, None)."""
    if not u:
        return None, None
    m = re.search(r'linkedin\.com/company/([^/?#]+)', u)
    if m:
        return 'company', m.group(1)
    m = re.search(r'linkedin\.com/(?:in|pub)/([^/?#]+)', u)
    if m:
        return 'member', m.group(1)
    m = re.search(r'linkedin\.com/showcase/([^/?#]+)', u)
    if m:
        return 'showcase', m.group(1)
    return None, None


def format_from_label(label: str | None) -> str | None:
    if not label:
        return None
    key = re.sub(r'\s+', ' ', label).strip().lower()
    if key in FORMAT_LABELS:
        return FORMAT_LABELS[key]
    key = re.sub(r'\bads?\b', '', key).strip()
    return re.sub(r'[^A-Z0-9]+', '_', key.upper()).strip('_') or None


def format_from_card(card: Tag | None) -> str | None:
    if card is None:
        return None
    classes = ' '.join(card.get('class') or [])
    for needle, fmt in CARD_FORMATS:
        if needle in classes:
            return fmt
    return None


# ---------------------------------------------------------------- numbers and dates

def parse_count(s: str) -> int | None:
    s = s.strip().lower().replace(',', '').replace(' ', '')
    m = re.fullmatch(r'(\d+(?:\.\d+)?)([km]?)', s)
    if not m:
        return None
    n = float(m.group(1)) * {'': 1, 'k': 1_000, 'm': 1_000_000}[m.group(2)]
    return int(round(n))


def parse_impressions(raw: str | None) -> tuple[int | None, int | None]:
    """'< 1k' -> (0, 1000); '1k-5k' -> (1000, 5000); '200k-500k'; '> 10M' -> (10_000_000, None)."""
    if not raw:
        return None, None
    s = raw.strip().replace('–', '-').replace('—', '-')
    m = re.fullmatch(r'<\s*([\d.,]+\s*[kKmM]?)', s)
    if m:
        return 0, parse_count(m.group(1))
    m = re.fullmatch(r'>\s*([\d.,]+\s*[kKmM]?)', s)
    if m:
        return parse_count(m.group(1)), None
    m = re.fullmatch(r'([\d.,]+\s*[kKmM]?)\s*-\s*([\d.,]+\s*[kKmM]?)', s)
    if m:
        return parse_count(m.group(1)), parse_count(m.group(2))
    n = parse_count(s)
    return n, n


def parse_percent(raw: str | None) -> float | None:
    """'92%' -> 92.0; '<1%' -> 0.5 (LinkedIn only says 'under 1%')."""
    if not raw:
        return None
    s = raw.strip().replace(' ', '')
    if s.startswith('<'):
        return 0.5
    m = re.search(r'(\d+(?:[.,]\d+)?)', s)
    return float(m.group(1).replace(',', '.')) if m else None


def parse_date(s: str) -> date | None:
    s = s.strip().rstrip('.')
    m = re.fullmatch(r'([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})', s)
    if m and m.group(1).lower() in MONTHS:
        return date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
    m = re.fullmatch(r'(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?,?\s+(\d{4})', s)
    if m and m.group(2).lower() in MONTHS:
        return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
    for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def parse_run_dates(raw: str | None) -> tuple[date | None, date | None, bool]:
    """'Ran from Dec 20, 2026 to Dec 22, 2026' -> (start, end, ongoing)."""
    if not raw:
        return None, None, False
    s = re.sub(r'\s+', ' ', raw).strip()
    m = re.search(r'from (.+?) (?:to|until|-) (.+)$', s, re.I)
    if m:
        start = parse_date(m.group(1))
        end_raw = m.group(2).strip()
        if re.match(r'(present|now|today)', end_raw, re.I):
            return start, None, True
        return start, parse_date(end_raw), False
    m = re.search(r'(?:since|from) (.+)$', s, re.I)
    if m:
        return parse_date(m.group(1)), None, True
    return None, None, False


# ---------------------------------------------------------------- search pages

def parse_search(html: str) -> dict[str, Any]:
    """Returns {'ads': [stub,...], 'token': str|None, 'isLastPage': bool, 'noResults': bool}."""
    soup = soup_of(html)
    ads: list[dict[str, Any]] = []
    seen: set[str] = set()
    for li in soup.select('li.search-result-item'):
        ad_id = None
        for a in li.select('a[href*="/ad-library/detail/"]'):
            m = DETAIL_RE.search(a.get('href', ''))
            if m:
                ad_id = m.group(1)
                break
        if not ad_id or ad_id in seen:
            continue
        seen.add(ad_id)
        stub = parse_preview(li)
        stub['adId'] = ad_id
        stub['adUrl'] = f'{BASE}/ad-library/detail/{ad_id}'
        ads.append(stub)

    token, is_last = None, True
    meta = soup.find(id='paginationMetadata')
    if meta is not None:
        raw = meta.decode_contents()
        raw = re.sub(r'^\s*<!--', '', raw)
        raw = re.sub(r'-->\s*$', '', raw)
        try:
            data = json.loads(raw)
            token = data.get('paginationToken') or None
            is_last = bool(data.get('isLastPage', token is None))
        except (ValueError, AttributeError):
            pass
    no_results = not ads and soup.select_one('.search-results-container') is None
    return {'ads': ads, 'token': token, 'isLastPage': is_last or not token, 'noResults': no_results}


# ---------------------------------------------------------------- the ad preview (left rail / search card)

def parse_preview(root: Tag) -> dict[str, Any]:
    card = root.select_one('.base-ad-preview-card') or root
    out: dict[str, Any] = {'format': format_from_card(card)}

    # Who is shown at the top of the ad: a company/showcase page, or a member (thought leader ad).
    member_link = first_tracked(card, 'ad_library_ad_preview_member')
    adv_link = first_tracked(card, 'ad_library_ad_preview_advertiser')
    if member_link is not None:
        out['isThoughtLeaderAd'] = True
        member_url = strip_tracking(member_link.get('href'))
        img = first_tracked(card, 'ad_library_ad_preview_member_image')
        block = member_link.find_parent('div')
        block = block.find_parent('div') if block is not None else None
        ps = block.find_all('p', recursive=False) if block is not None else []
        headline = one_line(ps[0]) if ps else None
        out['member'] = {
            'name': one_line(member_link),
            'headline': headline if headline and not headline.lower().startswith('promoted') else None,
            'profileUrl': member_url.split('?')[0] if member_url else None,
            'imageUrl': img_url(img.find('img') if img is not None else None),
        }
    else:
        out['isThoughtLeaderAd'] = False
        out['member'] = None

    if adv_link is not None:
        out['advertiserName'] = one_line(adv_link)
        out['advertiserUrl'] = (strip_tracking(adv_link.get('href')) or '').split('?')[0] or None
    logo = first_tracked(card, 'ad_library_ad_preview_advertiser_image')
    if logo is not None:
        out['advertiserLogo'] = img_url(logo.find('img'))
        if not out.get('advertiserUrl'):
            out['advertiserUrl'] = (strip_tracking(logo.get('href')) or '').split('?')[0] or None

    # Ad copy
    body_el = card.select_one('.commentary__content')
    if body_el is not None:
        for br in body_el.find_all('br'):
            br.replace_with('\n')
        out['body'] = clean_text(body_el.get_text(''))
    else:
        out['body'] = None
    links, hashtags, mentions = [], [], []
    if body_el is not None:
        for a in body_el.find_all('a'):
            href = strip_tracking(a.get('href'))
            label = one_line(a)
            if not href:
                continue
            if '/feed/hashtag/' in href:
                if label:
                    hashtags.append(label.lstrip('#'))
            elif re.search(r'linkedin\.com/(company|in|showcase|school)/', href):
                if label:
                    mentions.append({'name': label, 'url': href.split('?')[0]})
            elif href not in links:
                links.append(href)
    out['bodyLinks'] = links
    out['hashtags'] = hashtags
    out['mentions'] = mentions

    # Destination, headline, CTA
    click = first_tracked(card, 'ad_library_ad_preview_headline_content', 'ad_library_ad_preview_content_image',
                          'ad_library_ad_preview_article_content', 'ad_library_ad_preview_cta_button',
                          'ad_library_ad_preview_spotlight_cta', 'ad_library_ad_preview_carousel_item_image')
    click_url = strip_tracking(click.get('href')) if click is not None else None
    if click_url and '/ad-library/' in click_url:
        click_url = None
    out['clickUrl'] = click_url or (links[0] if links else None)

    headline, description = None, None
    hbox = card.select_one('.sponsored-content-headline')
    if hbox is not None:
        h = hbox.find(['h2', 'h3', 'h4'])
        headline = one_line(h) if h is not None else None
        dsc = hbox.select_one('.sponsored-content-headline__description')
        description = one_line(dsc) if dsc is not None else None
    for el in tracked(card, 'ad_library_ad_preview_headline_content', 'ad_library_ad_preview_article_content'):
        if headline:
            break
        spans = [one_line(s) for s in el.find_all(['span', 'h2', 'h3']) if one_line(s)]
        if spans:
            headline = spans[0]
            if len(spans) > 1 and not description:
                description = spans[1]
        else:
            alt = el.find('img')
            if alt is not None and alt.get('alt'):
                headline = alt.get('alt')
    out['headline'] = headline
    out['description'] = description

    ctas = []
    for el in card.select('[data-tracking-control-name*="cta"], button[class*="cta"], a[class*="cta"]'):
        t = one_line(el)
        if t and t not in ctas and len(t) < 60 and 'see more' not in t.lower():
            ctas.append(t)
    out['ctas'] = ctas

    # Media
    images = []
    for img in card.select('img.ad-preview__dynamic-dimensions-image'):
        u = img_url(img)
        if u and u not in images:
            images.append(u)
    out['imageUrls'] = images

    video = card.find('video')
    out['video'] = parse_video(video) if video is not None else None

    iframe = card.select_one('iframe[data-native-document-config]')
    out['document'] = parse_document(iframe) if iframe is not None else None

    cards = []
    for item in card.select('.slide-list__list > div, .slide-list__list > li'):
        im = item.select_one('img')
        title_el = first_tracked(item, 'ad_library_ad_preview_carousel_item_title')
        link = first_tracked(item, 'ad_library_ad_preview_carousel_item_image',
                             'ad_library_ad_preview_carousel_item_title')
        entry = {'title': one_line(title_el) or (im.get('alt') if im is not None else None) or None,
                 'imageUrl': img_url(im),
                 'clickUrl': strip_tracking(link.get('href')) if link is not None else None}
        if any(entry.values()):
            cards.append(entry)
    out['carouselCards'] = cards
    if cards and not out['imageUrls']:
        out['imageUrls'] = [c['imageUrl'] for c in cards if c['imageUrl']]

    # Message / conversation ads: sender and message text
    sender = card.select_one('[class*="sender"]')
    if sender is not None:
        out['sender'] = {'name': one_line(sender), 'imageUrl': img_url(sender.find('img'))}
    return out


def parse_video(video: Tag) -> dict[str, Any]:
    sources = []
    raw = video.get('data-sources')
    if raw:
        try:
            for s in json.loads(raw):
                if isinstance(s, dict) and s.get('src'):
                    sources.append({'url': abs_url(s['src']), 'type': s.get('type'), 'bitrate': s.get('bitrate')})
        except ValueError:
            pass
    for s in video.find_all('source'):
        if s.get('src'):
            sources.append({'url': abs_url(s['src']), 'type': s.get('type'), 'bitrate': None})
    best = max(sources, key=lambda s: s.get('bitrate') or 0)['url'] if sources else None
    return {'url': best, 'posterUrl': abs_url(video.get('data-poster-url') or video.get('poster')),
            'sources': sources}


def parse_document(iframe: Tag) -> dict[str, Any] | None:
    try:
        cfg = json.loads(iframe.get('data-native-document-config') or '{}')
    except ValueError:
        return None
    doc = cfg.get('doc') or {}
    covers = []
    for p in doc.get('coverPages') or []:
        src = ((p or {}).get('config') or {}).get('src')
        if src and src not in covers:
            covers.append(src)
    return {'title': doc.get('title'), 'pageCount': doc.get('totalPageCount'), 'type': doc.get('type'),
            'coverImageUrls': covers, 'manifestUrl': doc.get('manifestUrl')}


# ---------------------------------------------------------------- the detail page (right rail)

def section_by_heading(rail: Tag, *words: str) -> Tag | None:
    for h in rail.find_all(['h2', 'h3']):
        t = (one_line(h) or '').lower()
        if any(w in t for w in words):
            # the heading sits in its own div; the section is that div's parent
            box = h.find_parent('div')
            return box.find_parent('div') if box is not None and box.find_parent('div') is not None else box
    return None


def parse_about(rail: Tag) -> dict[str, Any]:
    out: dict[str, Any] = {}
    adv = first_tracked(rail, 'ad_library_about_ad_advertiser')
    about_box = adv.find_parent('div').find_parent('div') if adv is not None and adv.find_parent('div') else None
    if about_box is None:
        about_box = section_by_heading(rail, 'about the ad') or rail
    label_p = None
    for p in about_box.find_all('p'):
        cls = ' '.join(p.get('class') or [])
        if 'about-ad__' in cls:
            continue
        label_p = p
        break
    out['formatLabel'] = one_line(label_p)
    if adv is not None:
        out['advertiserName'] = one_line(adv)
        out['advertiserUrl'] = (strip_tracking(adv.get('href')) or '').split('?')[0] or None
    pay = rail.select_one('.about-ad__paying-entity')
    if pay is not None:
        t = one_line(pay) or ''
        out['paidBy'] = re.sub(r'^\s*paid for by\s*:?\s*', '', t, flags=re.I).strip() or None
    dur = rail.select_one('.about-ad__availability-duration')
    out['runDatesRaw'] = one_line(dur)
    return out


def parse_impressions_block(rail: Tag) -> dict[str, Any]:
    out: dict[str, Any] = {'impressions': None, 'impressionsMin': None, 'impressionsMax': None,
                           'impressionsByCountry': []}
    box = section_by_heading(rail, 'impression')
    if box is None:
        return out
    ps = box.find_all('p')
    for i, p in enumerate(ps):
        if (one_line(p) or '').lower().strip(' :') == 'total impressions' and i + 1 < len(ps):
            out['impressions'] = one_line(ps[i + 1])
            break
    out['impressionsMin'], out['impressionsMax'] = parse_impressions(out['impressions'])
    for span in box.select('.ad-analytics__country-impressions'):
        texts = [one_line(p) for p in span.find_all('p') if one_line(p)]
        country = texts[0] if texts else None
        share = texts[1] if len(texts) > 1 else None
        if (not country or not share) and span.get('aria-label'):
            m = re.match(r'(.+?),\s*impressions\s*(.+)$', span['aria-label'])
            if m:
                country, share = country or m.group(1), share or m.group(2)
        if country:
            out['impressionsByCountry'].append({'country': country, 'share': share,
                                                'sharePercent': parse_percent(share)})
    return out


def parse_targeting(rail: Tag) -> dict[str, Any]:
    out: dict[str, Any] = {}
    box = section_by_heading(rail, 'targeting')
    if box is None:
        return {'targeting': None}
    t: dict[str, Any] = {}
    for h3 in box.find_all('h3'):
        name = one_line(h3)
        holder = h3.find_parent('div')
        if not name or holder is None:
            continue
        key = re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')
        included, excluded = [], []
        for seg in holder.select('.ad-targeting__segments'):
            visible = seg.find(string=True, recursive=False)
            txt = clean_text(''.join(s for s in seg.find_all(string=True, recursive=False))) or ''
            others = seg.select_one('.ad-targeting__other-segments')
            mode = 'ex' if re.search(r'exclud', txt, re.I) else 'in'
            txt = re.sub(r'^\s*targeting\s+(includes|excludes)\s*:?', '', txt, flags=re.I)
            txt = re.sub(r'\s+and\s*$', '', txt.strip())
            items = [x.strip() for x in re.split(r',\s*|\s+and\s+', txt) if x.strip()]
            if others is not None:
                items += [x.strip() for x in (one_line(others) or '').split(',') if x.strip()]
            (excluded if mode == 'ex' else included).extend(items)
            del visible
        t[key] = {'label': name, 'included': list(dict.fromkeys(included)),
                  'excluded': list(dict.fromkeys(excluded))}
    params = {}
    table = box.find('table')
    if table is not None:
        for tr in table.select('tbody tr'):
            tds = tr.find_all('td')
            if len(tds) < 3:
                continue
            label = one_line(tds[0])
            if not label:
                continue

            def flag(td: Tag) -> bool | None:
                ic = td.find(attrs={'data-icon': True}) or td.find('li-icon')
                kind = (ic.get('data-icon') or ic.get('type') or '') if ic is not None else ''
                if 'check' in kind or 'success' in kind:
                    return True
                if 'minus' in kind or 'dash' in kind or 'close' in kind:
                    return False
                txt = (one_line(td) or '').lower()
                if txt in ('yes', 'true', '✓'):
                    return True
                if txt in ('no', 'false', '-', '—'):
                    return False
                return None
            params[re.sub(r'[^a-z0-9]+', '_', label.lower()).strip('_')] = {
                'label': label, 'targeted': flag(tds[1]), 'excluded': flag(tds[2])}
    out['targeting'] = {
        'language': (t.get('language') or {}).get('included') or [],
        'location': (t.get('location') or {}).get('included') or [],
        'locationExcluded': (t.get('location') or {}).get('excluded') or [],
        'segments': t,
        'parametersUsed': params,
    }
    return out


def parse_detail(html: str, ad_id: str, today: date | None = None) -> dict[str, Any] | None:
    soup = soup_of(html)
    left = soup.select_one('.ad-detail-left-rail')
    rail = soup.select_one('.ad-detail-right-rail')
    if left is None and rail is None:
        return None
    out = parse_preview(left) if left is not None else {}
    if rail is not None:
        about = parse_about(rail)
        out['formatLabel'] = about.get('formatLabel')
        out['format'] = format_from_label(about.get('formatLabel')) or out.get('format')
        for k in ('advertiserName', 'advertiserUrl'):
            if about.get(k):
                out[k] = about[k]
        out['paidBy'] = about.get('paidBy')
        start, end, ongoing = parse_run_dates(about.get('runDatesRaw'))
        out['runDatesRaw'] = about.get('runDatesRaw')
        out['startDate'] = start.isoformat() if start else None
        out['endDate'] = end.isoformat() if end else None
        today = today or date.today()
        last = end or (today if ongoing else None)
        out['daysRunning'] = (last - start).days + 1 if start and last else None
        out['isActive'] = (True if ongoing else (today - end).days <= 1) if (start or end or ongoing) and (end or ongoing) else None
        out.update(parse_impressions_block(rail))
        out.update(parse_targeting(rail))
        lo, hi = out.get('impressionsMin'), out.get('impressionsMax')
        for c in out.get('impressionsByCountry') or []:
            sp = c.get('sharePercent')
            c['estimatedImpressionsMin'] = int(lo * sp / 100) if lo is not None and sp is not None else None
            c['estimatedImpressionsMax'] = int(hi * sp / 100) if hi is not None and sp is not None else None
    kind, key = entity_from_url(out.get('advertiserUrl'))
    out['advertiserType'] = kind
    out['advertiserId'] = key if kind == 'company' and key and key.isdigit() else None
    out['adId'] = ad_id
    out['adUrl'] = f'{BASE}/ad-library/detail/{ad_id}'
    if out.get('clickUrl'):
        out['clickDomain'] = (urlsplit(out['clickUrl']).hostname or '').removeprefix('www.') or None
    return out
