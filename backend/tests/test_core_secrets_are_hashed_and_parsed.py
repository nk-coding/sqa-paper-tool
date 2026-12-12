"""Passwords and agent-token secrets are never stored in clear; token format is strict."""

import pytest

from sqa_papers.auth import passwords, tokens


def test_a_password_hash_verifies_only_the_right_password():
    h = passwords.hash_password("correct horse")
    assert "correct horse" not in h
    assert passwords.verify_password(h, "correct horse")
    assert not passwords.verify_password(h, "wrong horse")
    assert not passwords.verify_password("not-a-hash", "correct horse")


def test_short_passwords_are_rejected():
    assert passwords.check_strength("short") is not None
    assert passwords.check_strength("long enough") is None


def test_a_new_token_parses_back_to_its_prefix_and_secret():
    prefix, secret, full = tokens.new_token()
    assert full.startswith("sqa_pat_")
    assert tokens.parse_token(full) == (prefix, secret)
    assert tokens.hash_secret(secret) != secret


@pytest.mark.parametrize(
    "bad", ["", "Bearer x", "sqa_pat_short_x", "sqa_pat_ABCDEFGHIJKL_tooshort", "ghp_abc"]
)
def test_malformed_tokens_do_not_parse(bad):
    assert tokens.parse_token(bad) is None


def test_scopes_are_validated_and_ordered():
    assert tokens.normalise_scopes(None) == ["read"]
    assert tokens.normalise_scopes(["verify", "read"]) == ["read", "verify"]
    with pytest.raises(ValueError):
        tokens.normalise_scopes(["admin"])
