"""A tiny fake web used by the tests."""
import httpx

LOG: list[list[str]] = []


def handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    LOG.append([request.method, url])
    host = request.url.host
    path = request.url.path
    if host == 'ok.example':
        return httpx.Response(200, headers={'content-type': 'text/html; charset=utf-8', 'content-length': '1234', 'server': 'nginx'})
    if host == 'old.example':  # http -> https -> www -> final
        if request.url.scheme == 'http':
            return httpx.Response(301, headers={'location': 'https://old.example/'})
        return httpx.Response(302, headers={'location': '/new-page'}) if path == '/' else \
            httpx.Response(308, headers={'location': 'https://ok.example/landing'})
    if host == 'gone.example':
        return httpx.Response(404, headers={'content-type': 'text/html'})
    if host == 'nohead.example':  # rejects HEAD, fine with GET
        return httpx.Response(405) if request.method == 'HEAD' else httpx.Response(200, headers={'content-type': 'application/pdf'})
    if host == 'loop.example':
        return httpx.Response(302, headers={'location': '/b' if path == '/a' else '/a'})
    if host == 'chain.example':  # endless numbered redirects
        n = int(path.strip('/') or 0)
        return httpx.Response(301, headers={'location': f'/{n + 1}'})
    if host == 'evil.example':
        return httpx.Response(302, headers={'location': 'http://169.254.169.254/latest/meta-data/'})
    if host == 'dead.example':
        raise httpx.ConnectError('[Errno -2] Name or service not known', request=request)
    if host == 'slow.example':
        raise httpx.ReadTimeout('timed out', request=request)
    if host == 'err.example':
        return httpx.Response(503)
    return httpx.Response(200)
