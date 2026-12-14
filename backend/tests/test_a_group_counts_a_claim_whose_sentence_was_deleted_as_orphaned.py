"""Guard: a member claim whose sentence was deleted has the review status ``orphaned``; a group's progress
counts it as such (listing the groups and the report must not fail on it), and it is not verified."""

from sqa_papers.writing import groups


def test_an_orphaned_member_is_counted_and_not_verified():
    members = [{"id": "a", "review": {"status": "verified"}, "evidence": [1], "check": None},
               {"id": "b", "review": {"status": "orphaned"}, "evidence": [], "check": None}]
    p = groups.progress(members)
    assert (p["total"], p["verified"], p["orphaned"], p["unsupported"]) == (2, 1, 1, 1)
