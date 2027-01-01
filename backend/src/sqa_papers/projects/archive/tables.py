"""What a project archive carries (ADR 8 §2): every exported table with the SQL that scopes it to one
project, parents before children, and every other project-scoped table with the reason it stays.

The guard ``test_every_project_table_is_exported_or_excluded_with_a_reason.py`` walks the foreign keys
of the live catalogue from ``projects``: a table that reaches ``projects`` and is in neither list fails
it, so a new migration cannot silently fall out of the archive. A column added to an exported table
travels on its own (rows are written and read as JSON with every column).
"""

from __future__ import annotations

from dataclasses import dataclass

ROOT = "projects"  # the archive's own row (``tables/projects.jsonl``); the import makes a new one

_PAPERS = "SELECT id FROM papers WHERE project_id = %(p)s"
_PAPER_FILES = f"SELECT id FROM paper_files WHERE paper_id IN ({_PAPERS})"
_ITEMS = f"SELECT id FROM items WHERE paper_id IN ({_PAPERS})"
_FILES = "SELECT id FROM project_files WHERE project_id = %(p)s"
_SOURCES = "SELECT id FROM sources WHERE project_id = %(p)s"
_VERSIONS = f"SELECT id FROM source_versions WHERE source_id IN ({_SOURCES})"
_CHATS = "SELECT id FROM chats WHERE project_id = %(p)s"
_CLAIMS = "SELECT id FROM claims WHERE project_id = %(p)s"
_GROUPS = "SELECT id FROM validation_groups WHERE project_id = %(p)s"
_THREADS = "SELECT id FROM comment_threads WHERE project_id = %(p)s"
_COMMENTS = f"SELECT id FROM comments WHERE thread_id IN ({_THREADS})"
_OWN = "t.project_id = %(p)s"

NEVER = "never"  # a reference that never travels (token, share link): always NULL in the import
MONOTONE = "ydoc_updates~"  # a position in the edit log: the newest imported update at or before it


@dataclass(frozen=True)
class Table:
    name: str
    where: str                                # condition on alias ``t`` selecting the project's rows
    order: str = ""                           # ``ORDER BY`` (bigint keys: the import keeps their order)
    deferred: tuple[str, ...] = ()            # foreign keys written after every row (cycles)
    refs: tuple[tuple[str, str], ...] = ()    # id columns without a foreign key: column → table


TABLES: tuple[Table, ...] = (
    Table("papers", _OWN, deferred=("current_file_id",)),
    Table("paper_aliases", f"t.paper_id IN ({_PAPERS})"),
    Table("paper_files", f"t.paper_id IN ({_PAPERS})"),
    Table("items", f"t.paper_id IN ({_PAPERS})", "t.id", deferred=("parent_id",)),
    Table("item_links", f"t.src_id IN ({_ITEMS})"),
    Table("item_citations", f"t.file_id IN ({_PAPER_FILES})", "t.id"),
    Table("chunks", f"t.file_id IN ({_PAPER_FILES})", "t.id", refs=(("item_ids", "items"),)),
    Table("project_files", _OWN),
    Table("ydoc_updates", f"t.file_id IN ({_FILES})", "t.id", refs=(("share_link_id", NEVER),)),
    Table("ydoc_snapshots", f"t.file_id IN ({_FILES})", refs=(("upto_update_id", MONOTONE),)),
    Table("file_editors", f"t.file_id IN ({_FILES})"),
    Table("project_papers", _OWN),
    Table("project_bib_keys", _OWN),
    Table("sources", _OWN, deferred=("head_version_id",)),
    Table("source_versions", f"t.source_id IN ({_SOURCES})"),
    Table("source_vision", f"t.version_id IN ({_VERSIONS})"),
    Table("chats", _OWN, refs=(("paper_ids", "papers"),)),
    Table("chat_turns", f"t.chat_id IN ({_CHATS})"),
    Table("chat_messages", f"t.chat_id IN ({_CHATS})", "t.id"),
    Table("chat_sources", f"t.chat_id IN ({_CHATS})", refs=(("paper_id", "papers"),)),
    Table("reports", _OWN, refs=(("shared_with", "users"),)),
    Table("anchors", _OWN),
    Table("validation_groups", _OWN),
    Table("claims", _OWN),
    Table("claim_evidence", f"t.claim_id IN ({_CLAIMS})"),
    Table("claim_source_evidence", f"t.claim_id IN ({_CLAIMS})"),
    Table("evidence_proposals", f"t.claim_id IN ({_CLAIMS})", "t.id", refs=(("search_id", NEVER),)),
    Table("claim_review_log", f"t.claim_id IN ({_CLAIMS})", "t.id"),
    Table("validation_group_log", f"t.group_id IN ({_GROUPS})", "t.id"),
    Table("comment_threads", _OWN),
    Table("comments", f"t.thread_id IN ({_THREADS})"),
    Table("comment_mentions", f"t.comment_id IN ({_COMMENTS})"),
    Table("suggestions", _OWN),
    Table("written_statements", _OWN),
    Table("project_builds", _OWN, "t.number"),
    Table("project_build_targets", _OWN),
    Table("project_versions", _OWN),
    Table("git_pushes", _OWN, "t.id"),
)

BY_NAME = {t.name: t for t in TABLES}

EXCLUDED: dict[str, str] = {
    "project_members": "carried as roles in people.json; the import restores or invites people (ADR 8 §5)",
    "api_tokens": "agent tokens never travel: an imported project starts without any",
    "project_share_links": "share links never travel: an imported project starts without any",
    "project_invitations": "pending invitations belong to this instance's people; matched people are "
                           "invited anew by the import",
    "suggestion_previews": "made on request from the suggestions, which do travel; made again when asked for",
    "project_presence": "who has the project open right now",
    "project_tag_links": "personal tags of each user, not part of the project",
    "notification_events": "notifications were delivered on this instance",
    "notifications": "notifications were delivered on this instance",
    "notification_deliveries": "notifications were delivered on this instance",
    "audit_log": "the instance's record of agent calls and flips; export and import write their own rows",
    "llm_usage": "the instance's model usage accounting",
    "excerpt_budget_resets": "agent excerpt budgets belong to this instance's tokens and people",
    "cited_quote_searches": "a quote search is a request to this instance's worker (its job and requester); "
                            "what it found travels as evidence_proposals",
}

# People columns whose person the import cannot name (unmatched, or an archive it cannot vouch for).
OWNER_COLUMNS = {("chats", "owner_id"), ("reports", "owner_id")}  # the importer owns the row
NAME_COLUMNS = {("comment_threads", "created_by"): "guest_name",  # the name stays as text
                ("comments", "author_id"): "guest_name"}
