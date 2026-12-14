"""Guard (ADR 2 §9 "Fetching links", SSRF): a web link is refused before any byte goes out when its URL,
its name or *any* address the name resolves to is internal: loopback, private, link-local (the cloud
metadata address 169.254.169.254), CGNAT, multicast, unspecified, reserved, also inside IPv4-mapped,
IPv4-compatible, 6to4 and NAT64 forms; single-label names, ``*.svc`` and ``*.cluster.local``; other
schemes, ports, userinfo, over-long URLs. Every redirect hop is vetted again. The connection goes to the
vetted address with the name kept for ``Host``, SNI and the certificate check, so DNS rebinding finds
no second lookup to subvert and a certificate for another name fails.

These tests run the real vetting code: only the resolver is a dictionary, and only where a test talks
to its local server is exactly 127.0.0.1/32 let through (the explicit test seam).
"""

import ipaddress

import httpcore
import pytest
from web_fetch_support import Answer, LocalServer, Names, policy, strict

from sqa_papers.sources import fetch

HTML = Answer(200, b"<html><body><p>Public page.</p></body></html>")


@pytest.fixture
def server():
    srv = LocalServer()
    srv.answers["/ok"] = HTML
    yield srv
    srv.close()


def _refused(url: str, pol: fetch.Policy) -> str:
    with pytest.raises(fetch.FetchError) as caught:
        fetch.fetch(url, pol)
    assert caught.value.code == "refused", caught.value.detail
    return caught.value.detail


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://127.1.2.3/", "http://[::1]/", "http://0.0.0.0/", "http://[::]/",
    "http://169.254.169.254/latest/meta-data/", "http://[fe80::1]/", "http://10.0.0.5/", "http://172.16.0.1/",
    "http://192.168.1.1/", "http://[fc00::1]/", "http://[fd12:3456::1]/", "http://100.64.0.1/",
    "http://224.0.0.1/", "http://[ff02::1]/", "http://240.0.0.1/", "http://255.255.255.255/",
    "http://198.18.0.1/", "http://[fec0::1]/",
    "http://[::ffff:127.0.0.1]/", "http://[::ffff:169.254.169.254]/", "http://[::127.0.0.1]/",
    "http://[2002:a9fe:a9fe::1]/", "http://[2002:7f00:1::1]/", "http://[64:ff9b::a9fe:a9fe]/",
    "http://[64:ff9b::7f00:1]/", "http://[64:ff9b:1::a00:1]/",
])
def test_internal_address_literals_are_refused_without_a_lookup(url):
    names = Names({})
    detail = _refused(url, fetch.Policy(resolver=names))
    assert "address" in detail and names.calls == []


@pytest.mark.parametrize("url", [
    "http://localhost/", "http://intranet/", "http://2130706433/", "http://api.default.svc/",
    "http://db.team.svc.cluster.local/", "http://printer.local/", "http://metadata.google.internal/",
    "http://LOCALHOST./",
])
def test_internal_names_are_refused_before_any_lookup(url):
    names = Names({})
    _refused(url, fetch.Policy(resolver=names))
    assert names.calls == []


@pytest.mark.parametrize(("url", "why"), [
    ("ftp://example.org/x", "http and https"), ("file:///etc/passwd", "http and https"),
    ("gopher://example.org/", "http and https"), ("http://example.org:8080/", "port 8080"),
    ("https://example.org:22/", "port 22"), ("http://user:secret@example.org/", "user name"),
    ("http://example.org/" + "a" * 2050, "longer than"), ("http://exa mple.org/", "spaces"),
])
def test_other_schemes_ports_userinfo_and_long_urls_are_refused(url, why):
    assert why in _refused(url, fetch.Policy(resolver=Names({"example.org": ["93.184.216.34"]})))


@pytest.mark.parametrize("bad", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "100.100.100.200", "::1",
                                 "::ffff:10.0.0.1", "64:ff9b::a9fe:a9fe", "fd00::1", "0.0.0.0"])
def test_a_name_with_any_internal_address_is_refused(bad):
    detail = _refused("https://docs.example.org/guide", strict({"docs.example.org": ["93.184.216.34", bad]}))
    assert bad in detail


def test_public_addresses_and_public_embedded_forms_pass_the_vetting():
    for ok in ("93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946", "64:ff9b::5db8:d822",
               "::ffff:93.184.216.34"):
        assert fetch.address_problem(ipaddress.ip_address(ok)) is None, ok
    assert fetch.vet("https://docs.example.org/a#frag", strict({"docs.example.org": ["93.184.216.34"]}),
                     5).ip == "93.184.216.34"


def test_allow_and_deny_patterns_narrow_the_hosts():
    names = {"docs.example.org": ["93.184.216.34"], "evil.example.net": ["93.184.216.35"]}
    allow = strict(names, allow=("*.example.org",))
    assert fetch.vet("https://docs.example.org/", allow, 5).host == "docs.example.org"
    assert "allow list" in _refused("https://evil.example.net/", allow)
    assert "deny list" in _refused("https://docs.example.org/", strict(names, deny=("docs.example.org",)))


def test_the_seam_lets_only_its_own_network_through(server):
    got = fetch.fetch(server.url("/ok"), policy(server))
    assert got.status == 200 and got.format == "html"
    _refused(server.url("/ok", host="127.0.0.2"), policy(server))
    _refused(server.url("/ok", host="loop.test"), policy(server, {"loop.test": ["127.0.0.2"]}))


@pytest.mark.parametrize("location", [
    "http://169.254.169.254/latest/meta-data/iam/", "http://metadata.test/latest/meta-data/",
    "http://[::ffff:10.0.0.1]/", "http://localhost/admin", "http://10.0.0.1/", "gopher://fetch.test/",
    "http://user:pw@fetch.test/", "http://kubernetes.default.svc/",
])
def test_every_redirect_hop_is_vetted_again(server, location):
    server.answers["/jump"] = Answer(302, b"", {"Location": location})
    _refused(server.url("/jump"), policy(server, {"metadata.test": ["169.254.169.254"]}))
    assert [s.path for s in server.seen] == ["/jump"]


def test_redirects_stop_after_five_hops(server):
    for n in range(7):
        server.answers[f"/hop{n}"] = Answer(302, b"", {"Location": f"/hop{n + 1}"})
    assert "more than 5 redirects" in _refused(server.url("/hop0"), policy(server))
    assert len(server.seen) == 6


def test_dns_rebinding_finds_no_second_lookup(server):
    answers = iter([["127.0.0.1"], ["169.254.169.254"], ["169.254.169.254"]])
    names = Names({"rebind.test": lambda: next(answers)})
    got = fetch.fetch(server.url("/ok", host="rebind.test"), policy(server, resolver=names))
    assert got.status == 200 and names.calls == ["rebind.test"]  # one lookup, the socket went to it

    server.answers["/again"] = Answer(302, b"", {"Location": server.url("/ok", host="rebind.test")})
    _refused(server.url("/again", host="rebind.test"), policy(server, resolver=names))


def test_the_pinned_connection_goes_nowhere_but_the_vetted_address():
    backend = fetch._Backend(fetch._Deadline(5), ("docs.example.org", "127.0.0.1"))
    with pytest.raises(httpcore.ConnectError):
        backend.connect_tcp("evil.example.net", 80)


def test_tls_keeps_the_name_for_sni_and_the_certificate_check(tmp_path):
    srv = LocalServer(tls_dir=tmp_path)
    srv.answers["/ok"] = HTML
    try:
        got = fetch.fetch(srv.url("/ok", scheme="https"), policy(srv))
        assert got.status == 200 and srv.sni == ["fetch.test"]
        with pytest.raises(fetch.FetchError) as caught:  # same address, a name the certificate lacks
            fetch.fetch(srv.url("/ok", host="other.test", scheme="https"),
                        policy(srv, {"other.test": ["127.0.0.1"]}))
        assert caught.value.code == "failed" and "certificate" in caught.value.detail
        assert len(srv.seen) == 1
    finally:
        srv.close()
