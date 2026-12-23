"""Reading an archive that may be hostile (ADR 8 §3, ADR 3): only the entry names the format defines
(so no path from the archive ever reaches the file system), capped entry count, unpacked size and
compression ratio, room on the data disk for all of it (``KEEP_FREE`` left over), every ``blobs/``
entry hashing to its name, JSON lines parsed one by one."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import zipfile
from collections.abc import Iterator
from pathlib import Path

from ... import blobs
from ...config import settings
from . import signature

MANIFEST, PEOPLE, BUNDLE = "manifest.json", "people.json", "git.bundle"
_NAME = re.compile(r"^(?:manifest\.json|people\.json|signature|git\.bundle|tables/[a-z_]{1,63}\.jsonl"
                   r"|blobs/[0-9a-f]{64})$")
MAX_ENTRIES = 500_000
MAX_RATIO = 200                    # unpacked / packed of one entry above ``RATIO_FROM`` bytes
RATIO_FROM = 1 << 20
MAX_UNPACKED = 64 << 30            # the whole archive unpacked
KEEP_FREE = 2 << 30                # left free on the data disk after unpacking (a full disk stops Postgres)
MAX_SMALL = 64 << 20               # manifest, people, signature
MAX_LINE = 512 << 20               # one table row
_CHUNK = 1 << 20


class Refused(Exception):
    """The archive cannot be imported; ``problems`` says why (shown to the importer)."""

    def __init__(self, *problems: str):
        super().__init__("; ".join(problems))
        self.problems = list(problems)


def _check_infos(infos: list[zipfile.ZipInfo]) -> None:
    names = [i.filename for i in infos]
    if len(infos) > MAX_ENTRIES:
        raise Refused(f"the archive has more than {MAX_ENTRIES} entries")
    if len(set(names)) != len(names):
        raise Refused("the archive names an entry twice")
    if MANIFEST not in names:
        raise Refused("the ZIP is neither a project archive nor a LaTeX project (no .tex file)")
    if bad := [n for n in names if not _NAME.match(n)]:
        raise Refused(f"the archive holds entries this format does not define: {', '.join(bad[:5])}")
    unpacked = sum(i.file_size for i in infos)
    if unpacked > MAX_UNPACKED:
        raise Refused("the archive unpacks to more than the import allows")
    if unpacked + KEEP_FREE > shutil.disk_usage(settings.data_dir).free:
        raise Refused("the instance has not enough free disk space for this archive")
    for i in infos:
        if i.file_size > RATIO_FROM and i.file_size > MAX_RATIO * max(i.compress_size, 1):
            raise Refused(f"entry {i.filename} is compressed suspiciously well")


class Archive:
    """An opened archive; use as a context manager."""

    def __init__(self, path: Path):
        try:
            self.zf = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError) as exc:
            raise Refused("not a zip file") from exc
        self.infos = {i.filename: i for i in self.zf.infolist()}
        _check_infos(list(self.infos.values()))
        self.manifest = self.json(MANIFEST, dict)
        self._check_manifest()

    def __enter__(self) -> Archive:
        return self

    def __exit__(self, *_exc) -> None:
        self.zf.close()

    def _check_manifest(self) -> None:
        m = self.manifest
        if m.get("format") != signature.FORMAT:
            raise Refused("manifest.json does not describe a project archive")
        version = m.get("version")
        if not isinstance(version, int) or version < 1:
            raise Refused("the archive names no format version")
        if version > signature.VERSION:
            raise Refused(f"the archive has format version {version}; this instance reads up to "
                          f"{signature.VERSION} (it was exported by a newer instance)")

    def has(self, name: str) -> bool:
        return name in self.infos

    def chunks(self, name: str) -> Iterator[bytes]:
        """The entry's bytes in pieces; never more than its declared size (zipfile checks it and the CRC)."""
        try:
            with self.zf.open(self.infos[name]) as fh:
                while chunk := fh.read(_CHUNK):
                    yield chunk
        except (zipfile.BadZipFile, EOFError, ValueError) as exc:
            raise Refused(f"entry {name} is damaged") from exc

    def json(self, name: str, kind: type):
        if self.infos[name].file_size > MAX_SMALL:
            raise Refused(f"{name} is too large")
        try:
            value = json.loads(b"".join(self.chunks(name)))
        except (ValueError, UnicodeDecodeError) as exc:
            raise Refused(f"{name} is not valid JSON") from exc
        if not isinstance(value, kind):
            raise Refused(f"{name} has the wrong shape")
        return value

    def text(self, name: str) -> str | None:
        return b"".join(self.chunks(name)).decode("ascii", "replace")[:256] if self.has(name) else None

    def tables(self) -> set[str]:
        return {n[len("tables/"):-len(".jsonl")] for n in self.infos if n.startswith("tables/")}

    def blob_names(self) -> set[str]:
        return {n[len("blobs/"):] for n in self.infos if n.startswith("blobs/")}

    def rows(self, table: str) -> Iterator[dict]:
        """The table's rows, one JSON object per line (none when the archive has no such entry)."""
        name = f"tables/{table}.jsonl"
        if not self.has(name):
            return
        try:
            with self.zf.open(self.infos[name]) as fh:
                yield from _lines(fh, name)
        except (zipfile.BadZipFile, EOFError) as exc:
            raise Refused(f"entry {name} is damaged") from exc

    def hash_and_store(self, progress=None) -> dict[str, str]:
        """sha256 of every entry (for the signature); each blob is stored on the way, checked against
        its name. Returns ``entry → sha256``."""
        hashes = {}
        for n, name in enumerate(sorted(self.infos)):
            if name == signature.ENTRY:
                continue
            if name.startswith("blobs/"):
                try:
                    hashes[name] = blobs.put_stream(self.chunks(name), expected=name[len("blobs/"):])
                except ValueError as exc:
                    raise Refused(f"{name} does not hash to its name") from exc
            else:
                digest = hashlib.sha256()
                for chunk in self.chunks(name):
                    digest.update(chunk)
                hashes[name] = digest.hexdigest()
            if progress and n % 50 == 0:
                progress("files", n, len(self.infos))
        return hashes

    def extract(self, name: str, target: Path) -> None:
        with target.open("wb") as fh:
            for chunk in self.chunks(name):
                fh.write(chunk)


def _lines(fh, name: str) -> Iterator[dict]:
    while line := fh.readline(MAX_LINE + 1):
        if len(line) > MAX_LINE:
            raise Refused(f"{name} has a row larger than the import allows")
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except (ValueError, UnicodeDecodeError) as exc:
            raise Refused(f"{name} has a line that is not JSON") from exc
        if not isinstance(row, dict):
            raise Refused(f"{name} has a line that is not a row")
        yield row
