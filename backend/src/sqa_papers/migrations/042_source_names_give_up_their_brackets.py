"""Data step of migration 042: uploads named ``AppConfig.kt (repo ∕ platform)`` become the name
``AppConfig.kt`` with the detail ``repo/platform`` (``sources.names.split``), and every code source's format
is read from its name again (the brackets hid the extension, and the language table has grown since).

Keys, versions, evidence and the kind stay: addresses written in claims and manuscripts keep working (a
``package.json`` uploaded as code is still cited by lines), and no claim fingerprint covers a name.
"""

from __future__ import annotations

from sqa_papers.sources import names
from sqa_papers.sources.resolve import code


def run(conn) -> None:
    rows = conn.execute("SELECT id, kind, format, name, detail, origin FROM sources "
                        "WHERE origin = 'upload' OR kind = 'code'").fetchall()
    for row in rows:
        name, detail = row["name"], row["detail"]
        if row["origin"] == "upload" and not detail:
            name, detail = names.split(name)
        fmt = code.language(name) if row["kind"] == "code" else row["format"]
        if (name, detail, fmt) != (row["name"], row["detail"], row["format"]):
            conn.execute("UPDATE sources SET name = %s, detail = %s, format = %s WHERE id = %s",
                         (name, detail, fmt, row["id"]))
