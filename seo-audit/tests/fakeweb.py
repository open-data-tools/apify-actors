"""A tiny fake web for the tests."""
import httpx

LOG: list[str] = []

GOOD = """<!doctype html><html lang="en"><head>
<title>Handmade Oak Tables and Chairs | Good Shop</title>
<meta name="description" content="Solid oak tables and chairs made to order in our workshop. Free delivery, ten year guarantee and samples on request.">
<meta name="viewport" content="width=device-width">
<link rel="canonical" href="https://good.example/">
<link rel="alternate" hreflang="de" href="https://good.example/de/">
<meta property="og:title" content="Good Shop"><meta property="og:image" content="https://good.example/og.jpg">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"Organization","name":"Good"},{"@type":"Product","name":"Table"}]}</script>
<script>var hidden = "these words must not count";</script>
</head><body><h1>Oak furniture</h1><h2>Tables</h2>
<p>""" + ' '.join(['word'] * 400) + """</p>
<img src="/a.jpg" alt="Oak table"><img src="/b.jpg" alt="">
<a href="/about">About</a><a href="/about#team">Team</a><a href="https://other.example/x">Partner</a>
<a href="/files/menu.pdf">Menu</a><a href="mailto:a@good.example">Mail</a>
</body></html>"""

BAD = """<html><head><meta name="robots" content="noindex, nofollow">
<script type="application/ld+json">{broken</script></head>
<body><h1>One</h1><h1>Two</h1><img src="http://cdn.bad.example/x.png"><p>Hi there</p></body></html>"""


def handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    LOG.append(url)
    host, path = request.url.host, request.url.path
    html = {'content-type': 'text/html; charset=utf-8'}
    if host == 'good.example':
        if path == '/robots.txt':
            return httpx.Response(200, text='User-agent: *\nAllow: /\n\nUser-agent: GPTBot\nUser-agent: CCBot\nDisallow: /\n\nSitemap: https://good.example/sm.xml\n')
        if path == '/sm.xml':
            return httpx.Response(200, text='<?xml version="1.0"?><urlset><url><loc>https://good.example/</loc></url></urlset>')
        if path == '/llms.txt':
            return httpx.Response(200, text='# Good Shop\n> Oak furniture\n')
        if path == '/':
            return httpx.Response(200, headers=html, text=GOOD)
        if path == '/about':
            return httpx.Response(200, headers=html, text='<html lang="en"><head><title>About</title></head><body><h1>About us</h1><a href="/">Home</a><a href="/contact">C</a></body></html>')
        if path == '/contact':
            return httpx.Response(200, headers=html, text='<html><head><title>Contact</title></head><body>x</body></html>')
        if path == '/old':
            return httpx.Response(301, headers={'location': '/older'})
        if path == '/older':
            return httpx.Response(301, headers={'location': '/'})
    if host == 'bad.example':
        if path == '/':
            return httpx.Response(200, headers=html, text=BAD)
        if path == '/robots.txt':
            return httpx.Response(200, headers=html, text='<html>not a robots file</html>')
        return httpx.Response(404, headers=html, text='<html>nope</html>')
    if host == 'blocked.example':
        if path == '/robots.txt':
            return httpx.Response(200, text='User-agent: *\nDisallow: /\n')
        return httpx.Response(200, headers=html, text=GOOD.replace('good.example', 'blocked.example'))
    if host == 'evil.example':
        return httpx.Response(302, headers={'location': 'http://169.254.169.254/latest/meta-data/'})
    if host == 'dead.example':
        raise httpx.ConnectError('[Errno -2] Name or service not known', request=request)
    return httpx.Response(404)
