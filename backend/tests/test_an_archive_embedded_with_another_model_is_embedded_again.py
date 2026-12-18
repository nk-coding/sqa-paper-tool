"""Guard (ADR 8 decision 4): the analysis travels as it is (items, links, chunks), but vectors of another
embedding model are useless here. When the manifest's ``embed_model`` differs from this instance's
``EMBED_MODEL`` (or is missing), the imported chunks lose their vectors and one ``embed_missing`` job is
queued per paper; with the same model the vectors are kept."""
# ruff: noqa: F811

from archive_support import export, import_, rewritten, rich_project
from db_fixtures import app, override, temp_db  # noqa: F401
from test_projects_support import live_text  # noqa: F401

from sqa_papers import db


def _vectors_and_jobs(pid: str) -> tuple[int, set[str]]:
    with db.connection() as conn:
        vectors = conn.execute("SELECT count(*) AS n FROM chunks c JOIN papers p ON p.id = c.paper_id"
                               " WHERE p.project_id = %s AND c.embedding IS NOT NULL", (pid,)).fetchone()["n"]
        queued = conn.execute("SELECT j.payload->>'paper_id' AS paper FROM jobs j JOIN papers p"
                              " ON p.id = (j.payload->>'paper_id')::uuid WHERE j.kind = 'embed_missing'"
                              " AND p.project_id = %s", (pid,)).fetchall()
    return vectors, {q["paper"] for q in queued}


def test_an_archive_embedded_with_another_model_is_embedded_again(app, live_text, tmp_path):
    with override(embed_model="embed-a"):
        rich = rich_project(app)
        path = export(rich["pid"], rich["user"]["id"], tmp_path)
        same = import_(path, rich["user"]["id"])["project"]["id"]
    with override(embed_model="embed-b"):
        report = import_(path, rich["user"]["id"])
    other = report["project"]["id"]
    assert _vectors_and_jobs(same) == (1, set())
    vectors, queued = _vectors_and_jobs(other)
    assert (report["embeddings"], vectors, len(queued)) == ("queued", 0, 2)


def test_an_archive_without_an_embedding_model_keeps_no_vectors(app, live_text, tmp_path):
    rich = rich_project(app)
    path = export(rich["pid"], rich["user"]["id"], tmp_path)

    def nameless(name: str, data: bytes) -> bytes:
        return data.replace(b'"embed_model": null', b'"other": null') if name == "manifest.json" else data
    report = import_(rewritten(path, tmp_path / "nameless.zip", nameless), rich["user"]["id"], admin=True)
    assert report["embeddings"] == "cleared" and _vectors_and_jobs(report["project"]["id"]) == (0, set())
