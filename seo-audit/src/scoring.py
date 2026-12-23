"""Turns page and site facts into a list of issues and a 0-100 score."""

from __future__ import annotations

WEIGHT = {'critical': 20, 'warning': 8, 'notice': 3}


def issues_for(page: dict, site: dict) -> list[dict]:
    out: list[dict] = []

    def add(code: str, severity: str, message: str) -> None:
        out.append({'code': code, 'severity': severity, 'message': message})

    st = page.get('statusCode')
    if st != 200:
        add('http-status', 'critical', f'Page answered with HTTP {st}, search engines will not index it.')
    if page.get('noindex'):
        add('noindex', 'critical', 'Page is marked noindex (meta robots or X-Robots-Tag), it will not appear in search.')
    if site.get('robotsBlocksAll'):
        add('robots-blocks-all', 'critical', 'robots.txt blocks the whole site for Google.')
    if not page.get('finalUrl', '').startswith('https://'):
        add('no-https', 'warning', 'Page is not served over HTTPS.')
    if page.get('redirects', 0) > 1:
        add('redirect-chain', 'notice', f'Reached after {page["redirects"]} redirects, link to the final URL directly.')
    if (page.get('responseTimeMs') or 0) > 3000:
        add('slow-response', 'notice', f'Server took {page["responseTimeMs"]} ms to answer.')
    if not page.get('isHtml', True):
        return out
    t = page.get('titleLength', 0)
    if not t:
        add('title-missing', 'critical', 'No <title> tag.')
    elif t < 30:
        add('title-short', 'notice', f'Title is {t} characters, 30 to 60 works best.')
    elif t > 60:
        add('title-long', 'notice', f'Title is {t} characters and may be cut in search results (aim for up to 60).')
    d = page.get('metaDescriptionLength', 0)
    if not d:
        add('description-missing', 'warning', 'No meta description.')
    elif d < 70:
        add('description-short', 'notice', f'Meta description is {d} characters, 70 to 160 works best.')
    elif d > 160:
        add('description-long', 'notice', f'Meta description is {d} characters and may be cut (aim for up to 160).')
    h1 = page.get('h1Count', 0)
    if h1 == 0:
        add('h1-missing', 'warning', 'No H1 heading.')
    elif h1 > 1:
        add('h1-multiple', 'notice', f'{h1} H1 headings, one is clearer.')
    if not page.get('canonical'):
        add('canonical-missing', 'notice', 'No canonical link.')
    elif page['canonical'].rstrip('/') != page.get('finalUrl', '').split('?')[0].rstrip('/'):
        add('canonical-other', 'notice', 'Canonical points to another URL, this page may not be indexed itself.')
    if not page.get('hasViewport'):
        add('viewport-missing', 'warning', 'No mobile viewport meta tag.')
    if not page.get('lang'):
        add('lang-missing', 'notice', 'No lang attribute on <html>.')
    if page.get('imagesMissingAlt'):
        add('img-alt-missing', 'notice', f'{page["imagesMissingAlt"]} of {page["imageCount"]} images have no alt text.')
    if page.get('wordCount', 0) < 300:
        add('thin-content', 'notice', f'Only about {page.get("wordCount", 0)} words of visible text.')
    if not page.get('structuredDataTypes'):
        add('no-structured-data', 'notice', 'No JSON-LD structured data (helps rich results and AI answers).')
    if page.get('invalidJsonLd'):
        add('invalid-json-ld', 'warning', f'{page["invalidJsonLd"]} JSON-LD block(s) are not valid JSON.')
    og = page.get('openGraph') or {}
    if not og.get('title') or not og.get('image'):
        add('open-graph-incomplete', 'notice', 'Open Graph title or image missing, link previews will look plain.')
    if page.get('mixedContent'):
        add('mixed-content', 'warning', f'{page["mixedContent"]} resources load over plain http on an https page.')
    if not site.get('robotsTxt'):
        add('robots-missing', 'notice', 'No robots.txt.')
    if not site.get('sitemapFound'):
        add('sitemap-missing', 'warning', 'No XML sitemap found (checked robots.txt and /sitemap.xml).')
    if not site.get('llmsTxt'):
        add('llms-txt-missing', 'notice', 'No /llms.txt for AI assistants.')
    if site.get('aiBotsBlocked'):
        add('ai-bots-blocked', 'notice', 'robots.txt blocks AI crawlers: ' + ', '.join(site['aiBotsBlocked']) + '.')
    return out


def score(issues: list[dict]) -> int:
    return max(0, 100 - sum(WEIGHT[i['severity']] for i in issues))


def ai_readiness(page: dict, site: dict) -> int:
    """0-100: how easy it is for AI search (ChatGPT, Perplexity, Claude, Google AI) to read and cite the page."""
    pts = 0
    pts += 25 if not site.get('aiBotsBlocked') else max(0, 25 - 5 * len(site['aiBotsBlocked']))
    pts += 20 if site.get('llmsTxt') else 0
    pts += 20 if page.get('structuredDataTypes') else 0
    pts += 15 if page.get('statusCode') == 200 and not page.get('noindex') else 0
    pts += 10 if page.get('wordCount', 0) >= 300 else 0
    pts += 10 if page.get('metaDescriptionLength', 0) else 0
    return pts
