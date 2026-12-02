"""Link reading must never reach internal addresses: other users choose these URLs."""
import socket

import httpx
import pytest

from app.services import links

PAGE = "<title>Article</title><p>" + "Real readable words. " * 40 + "</p>"


@pytest.fixture
def dns(monkeypatch):
    table = {}

    def fake(host, port, *a, **kw):
        if host not in table:
            raise socket.gaierror("no such host")
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in table[host]]
    monkeypatch.setattr(links.socket, "getaddrinfo", fake)
    return table


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "172.18.0.5", "192.168.1.1", "169.254.169.254", "::1", "fd00::1", "0.0.0.0", "100.64.0.1"])
async def test_internal_addresses_refused(dns, ip):
    dns["target.example"] = [ip]
    with pytest.raises(ValueError, match="not a public address"):
        await links.check_url("http://target.example/")


async def test_any_internal_answer_refuses_the_host(dns):
    dns["mixed.example"] = ["93.184.216.34", "10.0.0.1"]
    with pytest.raises(ValueError):
        await links.check_url("https://mixed.example/")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://x.example/", "http://x.example:5432/", "http://x.example:8787/", "gopher://x"])
async def test_only_web_urls(dns, url):
    dns["x.example"] = ["93.184.216.34"]
    with pytest.raises(ValueError):
        await links.check_url(url)


async def test_redirect_to_internal_is_refused(dns):
    dns["public.example"], dns["internal.example"] = ["93.184.216.34"], ["10.0.0.7"]

    def handler(req):
        if req.url.host == "public.example":
            return httpx.Response(302, headers={"location": "http://internal.example/admin"})
        return httpx.Response(200, html=PAGE)  # must never be reached
    with pytest.raises(ValueError, match="internal.example is not a public address"):
        await links.read_link("https://public.example/post", transport=httpx.MockTransport(handler))


async def test_reads_public_page_and_follows_public_redirect(dns):
    dns["a.example"] = dns["b.example"] = ["93.184.216.34"]

    def handler(req):
        if req.url.host == "a.example":
            return httpx.Response(301, headers={"location": "https://b.example/final"})
        return httpx.Response(200, html=PAGE)
    text = await links.read_link("https://a.example/", transport=httpx.MockTransport(handler))
    assert text.startswith("Article") and "Real readable words" in text


async def test_redirect_loop_and_non_html(dns):
    dns["loop.example"] = dns["pdf.example"] = ["93.184.216.34"]
    loop = httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "https://loop.example/again"}))
    with pytest.raises(ValueError, match="too many redirects"):
        await links.read_link("https://loop.example/", transport=loop)
    pdf = httpx.MockTransport(lambda r: httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"}))
    with pytest.raises(ValueError, match="not a web page"):
        await links.read_link("https://pdf.example/", transport=pdf)
