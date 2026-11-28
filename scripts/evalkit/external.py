"""The FLEURS Hindi sanity set: a pinned manifest, a checked download, safe extraction, TSV, choice.

External audio and reference text live only in a cache under the home directory and are never
committed. The repo holds the manifest: the pinned dataset revision, the size and sha256 of each
file, and the clip ids. Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import shutil
import tarfile
import urllib.request
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO, Any

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "fixtures" / "eval" / "external" / "fleurs-hi_in.json"
CACHE_PATH = Path.home() / ".cache" / "boldiary-eval" / "fleurs-hi_in"
ARCHIVE_NAME, TSV_NAME = "audio/test.tar.gz", "test.tsv"
USER_AGENT = "boldiary-eval/1"
TIMEOUT_S = 60
CHUNK_BYTES = 1 << 20
MAX_CLIP_BYTES = 16 << 20  # a FLEURS clip is about 2 MB at most
PROGRESS_STEP = 10  # percent
REVISION = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
CLIP_NAME = re.compile(r"[A-Za-z0-9_-]+\.wav")
DIGIT = re.compile("[0-9०-९]")  # an ASCII or a Devanagari digit

Opener = Callable[[str], AbstractContextManager[IO[bytes]]]
Progress = Callable[[str], None]


class ManifestError(ValueError):
    """The manifest, the TSV or the archive is not what the manifest pins."""


class ChecksumError(ManifestError):
    """A file's size or sha256 differs from the manifest."""


@dataclass(frozen=True)
class FileSpec:
    name: str
    url: str
    bytes: int
    sha256: str


@dataclass(frozen=True)
class Manifest:
    dataset: str
    config: str
    split: str
    revision: str
    license_note: str
    files: tuple[FileSpec, ...]
    clip_ids: tuple[str, ...]

    def file(self, name: str) -> FileSpec:
        return next(spec for spec in self.files if spec.name == name)


def _field(obj: Mapping[str, Any], key: str, kind: type, where: str) -> Any:
    if key not in obj:
        raise ManifestError(f"{where}: missing field {key!r}")
    value = obj[key]
    if not isinstance(value, kind) or isinstance(value, bool):
        raise ManifestError(f"{where}: field {key!r} must be a {kind.__name__}")
    return value


def _file_spec(raw: object, revision: str) -> FileSpec:
    if not isinstance(raw, dict):
        raise ManifestError("files: each entry must be an object")
    name = _field(raw, "name", str, "files")
    where = f"file {name!r}"
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name or not name:
        raise ManifestError(f"{where}: unsafe file name")
    url = _field(raw, "url", str, where)
    if not url.startswith("https://"):
        raise ManifestError(f"{where}: the url must be https")
    if f"/resolve/{revision}/" not in url:
        raise ManifestError(f"{where}: the url must be pinned to the revision")
    size = _field(raw, "bytes", int, where)
    digest = _field(raw, "sha256", str, where)
    if size <= 0:
        raise ManifestError(f"{where}: bytes must be positive")
    if not SHA256.fullmatch(digest):
        raise ManifestError(f"{where}: sha256 must be 64 lower-case hex characters")
    return FileSpec(name, url, size, digest)


def parse_manifest(data: object) -> Manifest:
    """Validate the decoded manifest; every problem is a ``ManifestError`` that names the field."""
    if not isinstance(data, dict):
        raise ManifestError("the manifest must be a JSON object")
    dataset = _field(data, "dataset", str, "manifest")
    config = _field(data, "config", str, "manifest")
    split = _field(data, "split", str, "manifest")
    revision = _field(data, "revision", str, "manifest")
    if not REVISION.fullmatch(revision):
        raise ManifestError("manifest: revision must be a 40-character commit hash")
    note = _field(data, "license_note", str, "manifest")
    files = tuple(_file_spec(raw, revision) for raw in _field(data, "files", list, "manifest"))
    for required in (ARCHIVE_NAME, TSV_NAME):
        if required not in {spec.name for spec in files}:
            raise ManifestError(f"manifest: files must include {required!r}")
    if len({Path(spec.name).name for spec in files}) != len(files):
        raise ManifestError("manifest: file names must differ after dropping their folders")
    ids = tuple(_field(data, "clip_ids", list, "manifest"))
    for clip in ids:
        if not isinstance(clip, str) or not CLIP_NAME.fullmatch(clip):
            raise ManifestError(f"manifest: bad clip id {clip!r}")
    if len(set(ids)) != len(ids):
        raise ManifestError("manifest: duplicate clip ids")
    if _field(data, "clip_count", int, "manifest") != len(ids):
        raise ManifestError(f"manifest: clip_count differs from the {len(ids)} clip ids")
    return Manifest(dataset, config, split, revision, note, files, ids)


def load_manifest(path: Path) -> Manifest:
    try:
        return parse_manifest(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        if isinstance(exc, ManifestError):
            raise
        raise ManifestError(f"cannot read the manifest {path}: {exc}") from exc


# --- download and checksum -----------------------------------------------------------------------


def open_url(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=TIMEOUT_S)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def matches(path: Path, spec: FileSpec) -> bool:
    """Whether ``path`` exists with the size and sha256 the manifest pins."""
    return path.is_file() and path.stat().st_size == spec.bytes and sha256_of(path) == spec.sha256


def verify_or_discard(path: Path, spec: FileSpec) -> None:
    """Pass when ``path`` matches ``spec``; else remove the bad file and raise ``ChecksumError``."""
    size = path.stat().st_size
    wrong = f"size {size}, not {spec.bytes}" if size != spec.bytes else None
    if wrong is None and sha256_of(path) != spec.sha256:
        wrong = "sha256 differs"
    if wrong is not None:
        path.unlink(missing_ok=True)  # the bad file goes in a step of its own
        raise ChecksumError(f"{spec.name}: {wrong}; the file was removed")


def ensure_private_dir(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)


def download(spec: FileSpec, target: Path, opener: Opener, progress: Progress) -> None:
    """Fetch ``spec`` to ``target`` through a ``.part`` file; an inexact file never stays."""
    part = target.with_name(target.name + ".part")
    part.unlink(missing_ok=True)
    done, step = 0, 0
    try:
        with opener(spec.url) as response, part.open("xb") as out:
            while chunk := response.read(CHUNK_BYTES):
                out.write(chunk)
                done += len(chunk)
                if done * 100 // spec.bytes >= step + PROGRESS_STEP:
                    step = done * 100 // spec.bytes // PROGRESS_STEP * PROGRESS_STEP
                    progress(f"{spec.name}: {step}%")
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    verify_or_discard(part, spec)
    os.replace(part, target)


# --- safe extraction -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Extracted:
    names: tuple[str, ...]
    rejected: tuple[tuple[str, str], ...]  # (member name, why)


def _problem(
    member: tarfile.TarInfo, allowed: Collection[str] | None, seen: set[str]
) -> str | None:
    path = PurePosixPath(member.name)
    if path.is_absolute() or ".." in path.parts or "\\" in member.name or "\x00" in member.name:
        return "unsafe path"
    if not member.isreg():
        return "not a regular file"
    if not CLIP_NAME.fullmatch(path.name):
        return "not a clip file name"
    if allowed is not None and path.name not in allowed:
        return "not in the manifest"
    if path.name in seen:
        return "duplicate name"
    return "too large" if member.size > MAX_CLIP_BYTES else None


def extract_clips(archive: Path, dest: Path, allowed: Collection[str] | None = None) -> Extracted:
    """Write each safe clip of ``archive`` to ``dest/<file name>``; report every member skipped.

    Member names are never trusted: only the last path part is used, and only for a regular file
    whose name looks like a clip. Nothing is ever extracted with ``tarfile.extract``.
    """
    names: list[str] = []
    rejected: list[tuple[str, str]] = []
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            if member.isdir():
                continue
            why = _problem(member, allowed, set(names))
            source = None if why else tar.extractfile(member)
            if why or source is None:
                rejected.append((member.name, why or "not readable"))
                continue
            name = PurePosixPath(member.name).name
            part = dest / f"{name}.part"
            part.unlink(missing_ok=True)
            with source, part.open("xb") as out:
                shutil.copyfileobj(source, out)
            os.replace(part, dest / name)
            names.append(name)
    return Extracted(tuple(names), tuple(rejected))


# --- references, digits, choice ------------------------------------------------------------------


@dataclass(frozen=True)
class Reference:
    raw: str  # the FLEURS raw_transcription column
    norm: str  # the FLEURS transcription column (punctuation dropped, spellings unified)


def parse_tsv(text: str, clip_ids: Collection[str]) -> dict[str, Reference]:
    """The references of ``test.tsv`` (id, file, raw, normalised, ...) by clip id, all checked."""
    found: dict[str, Reference] = {}
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        cells = line.rstrip("\r").split("\t")
        if len(cells) < 4:
            raise ManifestError(f"test.tsv line {number}: expected 7 columns, found {len(cells)}")
        clip, raw, norm = cells[1], cells[2], cells[3]
        if clip in found:
            raise ManifestError(f"test.tsv line {number}: duplicate clip {clip}")
        if not raw.strip() or not norm.strip():
            raise ManifestError(f"test.tsv line {number}: empty transcript for {clip}")
        found[clip] = Reference(raw, norm)
    missing, extra = set(clip_ids) - set(found), set(found) - set(clip_ids)
    if missing or extra:
        raise ManifestError(
            f"test.tsv and the manifest differ: {len(missing)} missing, {len(extra)} unexpected"
        )
    return found


def digit_free(text: str) -> bool:
    """True when ``text`` holds no ASCII digit and no Devanagari digit."""
    return DIGIT.search(text) is None


def choose_clips(
    clip_ids: Sequence[str], *, limit: int | None = None, sample: int | None = None, seed: int = 0
) -> list[str]:
    """All ids in order, the first ``limit``, or ``sample`` of them drawn with ``seed``."""
    if limit is not None and sample is not None:
        raise ValueError("choose one of limit and sample")
    ordered = sorted(clip_ids)
    if sample is not None:
        return sorted(random.Random(seed).sample(ordered, min(sample, len(ordered))))
    return ordered[:limit]
