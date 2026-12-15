"""Guard (ADR 3 §9, ``ydocs.identity``): awareness identity is the server's. A socket's awareness
entries get the name and colour the server resolved for it, whatever the browser claimed, and a socket
owns one client id: the first it announced that no other peer holds. Entries for other ids — another
peer's cursor — are dropped."""

import json

from sqa_papers.ydocs import identity, lib0


def _update(*entries: tuple[int, int, object]) -> bytes:
    body = b"".join(lib0.var_uint(c) + lib0.var_uint(k) + lib0.var_string(json.dumps(s))
                    for c, k, s in entries)
    return lib0.var_uint(len(entries)) + body


def _decode(update: bytes) -> list[tuple[int, object]]:
    reader = lib0.Reader(update)
    out = []
    for _ in range(reader.var_uint()):
        cid, _clock = reader.var_uint(), reader.var_uint()
        out.append((cid, json.loads(reader.var_string())))
    return out


def test_a_claimed_name_and_colour_are_replaced_by_the_servers():
    own = identity.Stamp("Gast (guest)", "#30bced")
    out = identity.stamp(_update((7, 1, {"user": {"name": "The Boss", "color": "#ff0000"}, "cursor": 3})),
                         own, lambda _i: False)
    assert _decode(out) == [(7, {"user": {"name": "Gast (guest)", "color": "#30bced"}, "cursor": 3})]


def test_a_socket_cannot_update_another_peers_client_id():
    own = identity.Stamp("Mallory", "#30bced")
    held = {5}
    assert identity.stamp(_update((5, 9, {"cursor": 1})), own, lambda i: i in held) is None
    assert own.client_id is None
    first = identity.stamp(_update((8, 1, {"cursor": 2}), (5, 10, {"cursor": 1})), own, lambda i: i in held)
    assert [cid for cid, _ in _decode(first)] == [8] and own.client_id == 8
    assert identity.stamp(_update((9, 1, {"cursor": 4})), own, lambda _i: False) is None  # one id per socket
    gone = identity.stamp(_update((8, 2, None)), own, lambda _i: False)
    assert _decode(gone) == [(8, None)]  # leaving stays possible


def test_guests_and_tokens_are_marked_in_their_label():
    class V:
        display_name, share_link_id, token_id = "Ada", None, None

    guest, token = V(), V()
    guest.share_link_id, token.token_id = "l", "t"
    assert (identity.label(V()), identity.label(guest), identity.label(token)) == \
        ("Ada", "Ada (guest)", "Ada (agent)")
