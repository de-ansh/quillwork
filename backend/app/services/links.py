"""Reading a link a user put in an idea. Users choose the URL, so the server must never be steered at internal addresses."""
import asyncio
import ipaddress
import socket
import urllib.parse

import httpx

from app.services.writing import URL, page_text

MAX_BYTES, MAX_REDIRECTS = 2_000_000, 3


async def _public_host(host: str, port: int) -> None:
    """Raise unless every address the host resolves to is public (no loopback, private, link-local, metadata, ...)."""
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ValueError(f"cannot resolve {host}") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise ValueError(f"{host} is not a public address")


async def check_url(url: str) -> None:
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("only http and https links")
    if u.port not in (None, 80, 443):
        raise ValueError("only standard web ports")
    await _public_host(u.hostname, u.port or (443 if u.scheme == "https" else 80))


async def read_link(url: str, transport: httpx.AsyncBaseTransport | None = None) -> str:
    # shortcut: a host whose DNS answer changes between this check and the connect (DNS rebinding) could still slip
    # through; pin the connection to the checked IP if links start being abused.
    async with httpx.AsyncClient(timeout=15, follow_redirects=False, transport=transport, headers={"User-Agent": "Mozilla/5.0 (compatible; Quillwork/1.0)"}) as client:
        for _ in range(MAX_REDIRECTS + 1):
            await check_url(url)
            async with client.stream("GET", url) as r:
                if r.is_redirect:
                    url = urllib.parse.urljoin(url, r.headers.get("location", ""))
                    continue  # every hop is checked again
                r.raise_for_status()
                kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
                if kind not in ("text/html", "text/plain", "application/xhtml+xml"):
                    raise ValueError(f"not a web page ({kind or 'unknown type'})")
                raw = b""
                async for chunk in r.aiter_bytes():
                    raw += chunk
                    if len(raw) >= MAX_BYTES:
                        break
                text = raw[:MAX_BYTES].decode(r.encoding or "utf-8", errors="replace")
                break
        else:
            raise ValueError("too many redirects")
    text = text[:8000] if kind == "text/plain" else page_text(text)
    if len(text) < 500:
        raise ValueError("page has almost no readable text")
    return text


async def link_source(idea: str | None) -> tuple[str, str | None] | None:
    """(url, page text or None) for the first link in an idea; None when it has no link. Failures just drop the text."""
    m = idea and URL.search(idea)
    if not m:
        return None
    url = m[0].rstrip(".,;:!?)]'\"")
    try:
        return url, await read_link(url)
    except (ValueError, httpx.HTTPError):  # unreadable or refused: write from the note alone
        return url, None
