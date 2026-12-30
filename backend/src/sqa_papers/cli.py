"""Command line: ``sqa-papers serve | worker | migrate | create-admin | set-role | embed-missing |
reanalyse | export-project | import-project``."""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys
from pathlib import Path

from .config import settings


def _logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if os.environ.get("LLM_TRACE", "").lower() in ("1", "true", "yes", "on"):  # every model switch
        logging.getLogger("sqa_papers.llm_trace").setLevel(logging.DEBUG)


def _wait_for_db(timeout: float = 60.0) -> None:
    """Retry until Postgres answers (compose/helm start the API and DB together)."""
    import time

    from . import db

    deadline = time.monotonic() + timeout
    while not db.ping():
        if time.monotonic() > deadline:
            raise SystemExit("database not reachable: check DATABASE_URL")
        logging.getLogger(__name__).info("waiting for database ...")
        time.sleep(2)


def cmd_migrate(_: argparse.Namespace) -> int:
    """Idempotent: applies only pending migrations, then bootstraps the first admin from env."""
    from . import db
    from .auth import users

    _wait_for_db()
    applied = db.run_migrations()
    print("applied: " + (", ".join(applied) if applied else "nothing (up to date)"))
    users.bootstrap_admin()
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from . import db, logscrub

    logscrub.install()
    from .api.app import check_settings

    try:
        check_settings()  # fail before migrating; create_app checks again
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
    if not args.no_migrate:
        cmd_migrate(args)
        db.close_pool()  # migrations may wait for locks; the API's connections get its lock timeout
    # Development reload watches the package only (a test file written elsewhere must not restart the
    # API) and does not wait for open live connections (editor sockets, event streams) on a reload.
    dev = {"reload_dirs": [str(Path(__file__).resolve().parent)], "timeout_graceful_shutdown": 3} \
        if args.reload else {}
    uvicorn.run(
        "sqa_papers.api.app:create_app", factory=True, host=args.host or settings.host,
        port=args.port or settings.port, reload=args.reload, proxy_headers=True, **dev,
    )
    return 0


def cmd_worker(_: argparse.Namespace) -> int:
    from . import worker

    worker.run()
    return 0


def cmd_create_admin(args: argparse.Namespace) -> int:
    from .auth import users

    username = args.username or input("username: ").strip()
    password = args.password or getpass.getpass("password: ")
    try:
        row = users.create_user(username, password, args.display_name or "", role="admin")
    except users.UserError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"created admin {row['username']}")
    return 0


def cmd_set_role(args: argparse.Namespace) -> int:
    from .auth import users
    from .config import settings

    try:
        row = users.set_role(args.username, args.role)
    except users.UserError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"{row['username']} is now {row['role']}")
    if settings.oidc_admin_group:
        print(f"note: OIDC_ADMIN_GROUP={settings.oidc_admin_group} sets OIDC accounts' roles again"
              " at their next sign-in")
    return 0


def cmd_embed_missing(args: argparse.Namespace) -> int:
    from .ingest import backfill

    _logging()
    try:
        count = backfill.run(args.paper)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"embedded {count} passages")
    return 0


def _reanalysis_target(conn, ref: str) -> dict | None:
    from .ingest import reanalysis

    found = reanalysis.candidates(conn, ref)
    if len(found) == 1:
        return found[0]
    if not found:
        print(f"error: no paper {ref!r}", file=sys.stderr)
    else:
        print(f"error: {len(found)} projects hold {ref!r}; name one paper id:", file=sys.stderr)
        for row in found:
            print(f"  {row['id']}  project {row['project_id']}  {row['state']}", file=sys.stderr)
    return None


def _wait_for(job_id: int) -> dict:
    import time

    from . import db
    from .ingest import reanalysis

    while True:
        with db.connection() as conn:
            found = reanalysis.status(conn, job_id, rows=True)
        if found["status"] in ("done", "failed"):
            return found
        time.sleep(5)


def cmd_reanalyse(args: argparse.Namespace) -> int:
    """Queue a re-analysis of a paper's current file; ``--wait`` prints how its evidence followed;
    ``--partial`` queues one for every paper analysed without GROBID (``--dry-run``: only list them)."""
    import json

    from . import db
    from .ingest import reanalysis

    if args.partial == bool(args.paper):
        print("error: name a paper or --partial (not both)", file=sys.stderr)
        return 2
    if args.partial:
        return _reanalyse_partial(args.dry_run)
    with db.connection() as conn:
        paper = _reanalysis_target(conn, args.paper)
        if paper is None:
            return 1
        try:
            started = reanalysis.start(conn, str(paper["id"]))
        except reanalysis.ReanalysisError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    print(("queued" if started["queued"] else "already queued or running") + f": job {started['job_id']}")
    if not args.wait:
        return 0
    found = _wait_for(started["job_id"])
    print(json.dumps(found, indent=2, default=str))
    return 0 if found["status"] == "done" else 1


def _reanalyse_partial(dry_run: bool) -> int:
    from . import db
    from .ingest import reanalysis

    with db.connection() as conn:
        found = reanalysis.partial(conn)
        for row in found:
            line = f"{row['id']}  {row['ref']}  project {row['project_id']}"
            if dry_run:
                print(line)
                continue
            started = reanalysis.start(conn, str(row["id"]))
            print(f"{line}  " + ("queued" if started["queued"] else "already queued or running")
                  + f": job {started['job_id']}")
    print(f"{len(found)} papers analysed without GROBID" + ("" if dry_run else "; re-analyses queued"))
    return 0


def cmd_export_project(args: argparse.Namespace) -> int:
    """The whole project to one archive (ADR 8), as its owner exports it; the audit row names the owner."""
    import json

    from . import db
    from .projects.archive.export import export_project

    with db.connection() as conn:
        row = conn.execute("SELECT id, owner_id FROM projects"
                           " WHERE (id::text = %s OR slug = %s) AND deleted_at IS NULL",
                           (args.project, args.project)).fetchone()
    if row is None:
        print(f"error: no project {args.project!r}", file=sys.stderr)
        return 1
    manifest = export_project(str(row["id"]), str(row["owner_id"]), Path(args.file).resolve())
    print(json.dumps({"file": args.file, "rows": manifest["rows"], "blobs": manifest["blobs"],
                      "missing_blobs": len(manifest["missing_blobs"]), "git": manifest["git"],
                      "confidential": manifest["confidential"]}, indent=2))
    return 0


def cmd_import_project(args: argparse.Namespace) -> int:
    """An archive as a new project of ``--owner``; run by an admin of the instance, so people are matched
    as members (ADR 8 §5) even when the archive comes from another instance."""
    import json

    from . import db
    from .projects.archive.importing import import_archive
    from .projects.archive.reading import Refused

    with db.connection() as conn:
        owner = conn.execute("SELECT id FROM users WHERE username = %s AND NOT disabled",
                             (args.owner,)).fetchone()
    if owner is None:
        print(f"error: no user {args.owner!r}", file=sys.stderr)
        return 1
    try:
        report = import_archive(Path(args.file).resolve(), str(owner["id"]), admin=not args.untrusted)
    except Refused as exc:
        print("error: " + "; ".join(exc.problems), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sqa-papers")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the API (applies migrations first)")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.add_argument("--reload", action="store_true")
    serve.add_argument("--no-migrate", action="store_true")
    serve.set_defaults(func=cmd_serve)
    sub.add_parser("worker", help="run the background job worker").set_defaults(func=cmd_worker)
    sub.add_parser("migrate", help="apply pending SQL migrations").set_defaults(func=cmd_migrate)
    admin = sub.add_parser("create-admin", help="create an admin account")
    admin.add_argument("--username")
    admin.add_argument("--password")
    admin.add_argument("--display-name")
    admin.set_defaults(func=cmd_create_admin)
    role = sub.add_parser("set-role",
                          help="set an account's role (e.g. the first admin without OIDC_ADMIN_GROUP)")
    role.add_argument("username")
    role.add_argument("role", choices=["admin", "member"])
    role.set_defaults(func=cmd_set_role)
    embed = sub.add_parser("embed-missing",
                           help="embed passages without vector (after EMBED_MODEL was turned on)")
    embed.add_argument("--paper", help="only this paper id")
    embed.set_defaults(func=cmd_embed_missing)
    again = sub.add_parser("reanalyse", help="analyse a paper's current file again; its claim evidence "
                           "follows its sentences, evidence whose sentence is gone becomes lost")
    again.add_argument("paper", nargs="?",
                       help="paper id, or a ref (doi:…, arxiv:…, sqa:…) one project holds")
    again.add_argument("--wait", action="store_true", help="wait for the job and print its evidence report")
    again.add_argument("--partial", action="store_true",
                       help="every paper analysed without GROBID (no sections, references, citations)")
    again.add_argument("--dry-run", action="store_true", help="with --partial: only list the papers")
    again.set_defaults(func=cmd_reanalyse)
    out = sub.add_parser("export-project", help="export a whole project to one archive file (ADR 8)")
    out.add_argument("project", help="project id or slug")
    out.add_argument("file", help="the archive to write (.sqaproj.zip)")
    out.set_defaults(func=cmd_export_project)
    into = sub.add_parser("import-project", help="import a project archive as a new project")
    into.add_argument("file", help="the archive (.sqaproj.zip)")
    into.add_argument("--owner", required=True, help="username of the new project's owner")
    into.add_argument("--untrusted", action="store_true",
                      help="invite matched people instead of making them members (as a browser upload "
                           "of an archive from elsewhere)")
    into.set_defaults(func=cmd_import_project)
    return parser


def main(argv: list[str] | None = None) -> int:
    _logging()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    finally:
        from sqa_papers import db

        db.close_pool()


if __name__ == "__main__":
    raise SystemExit(main())
