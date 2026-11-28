"""The FLEURS sanity-set helpers: manifest, checksum, safe extraction, TSV, digits and sampling.

No network and no real FLEURS text: the three sentences below are the golden blood-pressure cases.
"""

import copy
import hashlib
import io
import tarfile
from pathlib import Path
from typing import Any

import pytest
from scripts.evalkit.external import (
    MANIFEST_PATH,
    ChecksumError,
    FileSpec,
    ManifestError,
    choose_clips,
    digit_free,
    download,
    extract_clips,
    load_manifest,
    parse_manifest,
    parse_tsv,
    verify_or_discard,
)

REVISION = "a" * 40
SHA = "b" * 64
ROW_WORDS = "बीपी एक सौ बीस बटा अस्सी है"
ROW_ASCII = "बीपी 120 बटा 80"
ROW_DEVANAGARI = "बीपी १२० बटा ८०"


def good_manifest() -> dict[str, Any]:
    base = f"https://huggingface.co/datasets/x/y/resolve/{REVISION}/data"
    return {
        "dataset": "x/y",
        "config": "hi_in",
        "split": "test",
        "revision": REVISION,
        "license_note": "note",
        "files": [
            {"name": "audio/test.tar.gz", "url": f"{base}/a.tar.gz", "bytes": 10, "sha256": SHA},
            {"name": "test.tsv", "url": f"{base}/t.tsv", "bytes": 5, "sha256": SHA},
        ],
        "clip_ids": ["1.wav", "2.wav"],
        "clip_count": 2,
    }


def _without(key: str) -> dict[str, Any]:
    data = good_manifest()
    del data[key]
    return data


def _edit(mutate: Any) -> dict[str, Any]:
    data = copy.deepcopy(good_manifest())
    mutate(data)
    return data


def test_the_committed_manifest_is_valid_and_pinned():
    manifest = load_manifest(MANIFEST_PATH)
    assert manifest.config == "hi_in" and manifest.split == "test"
    assert len(manifest.revision) == 40 and len(manifest.clip_ids) == 418
    assert all(manifest.revision in spec.url and len(spec.sha256) == 64 for spec in manifest.files)


def test_a_good_manifest_parses():
    manifest = parse_manifest(good_manifest())
    assert manifest.clip_ids == ("1.wav", "2.wav") and manifest.file("test.tsv").bytes == 5


@pytest.mark.parametrize(
    ("data", "needle"),
    [
        (_without("revision"), "revision"),
        (_without("files"), "files"),
        (_without("clip_ids"), "clip_ids"),
        (_edit(lambda d: d["files"][0].pop("sha256")), "sha256"),
        (_edit(lambda d: d["files"][0].update(sha256="b" * 63)), "sha256"),
        (_edit(lambda d: d.update(revision="main")), "revision"),
        (_edit(lambda d: d.update(revision="A" * 40)), "revision"),
        (_edit(lambda d: d.update(clip_ids=["1.wav", "1.wav"], clip_count=2)), "duplicate"),
        (_edit(lambda d: d.update(clip_count=3)), "clip_count"),
        (_edit(lambda d: d["files"][0].update(bytes=0)), "bytes"),
        (_edit(lambda d: d["files"][0].update(url="http://huggingface.co/x")), "https"),
        (_edit(lambda d: d["files"][0].update(url="https://huggingface.co/x/main/a")), "revision"),
        (_edit(lambda d: d["files"][0].update(name="../a.tar.gz")), "name"),
        (_edit(lambda d: d.update(clip_ids=["../x.wav", "2.wav"])), "clip id"),
        (_edit(lambda d: d["files"].pop()), "test.tsv"),
        ([], "object"),
    ],
)
def test_a_bad_manifest_fails_with_a_clear_error(data, needle):
    with pytest.raises(ManifestError, match=needle):
        parse_manifest(data)


@pytest.mark.parametrize(
    "revision",
    [
        "main",
        "a" * 7,  # an abbreviated hash
        "a" * 39,  # one character short: it is still a substring of the pinned URLs
        "a" * 41,
        "A" * 40,
        "g" * 40,
        " " + "a" * 40,
        "a" * 40 + "\n",
    ],
)
def test_the_revision_must_be_exactly_forty_lower_case_hex_characters(revision):
    with pytest.raises(ManifestError, match="40-character commit hash"):
        parse_manifest(_edit(lambda d: d.update(revision=revision)))


# --- checksum ------------------------------------------------------------------------------------


def _spec_for(content: bytes) -> FileSpec:
    return FileSpec(
        "f.bin", "https://h/resolve/x/f", len(content), hashlib.sha256(content).hexdigest()
    )


def test_a_matching_file_passes_and_stays(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(b"hello world")
    verify_or_discard(path, _spec_for(b"hello world"))
    assert path.read_bytes() == b"hello world"


def test_a_flipped_byte_fails_and_the_bad_file_is_removed(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(b"hello worle")  # one byte differs, same size
    with pytest.raises(ChecksumError, match="sha256"):
        verify_or_discard(path, _spec_for(b"hello world"))
    assert not path.exists()


def test_a_short_file_fails_on_size_and_is_removed(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(b"hello")
    with pytest.raises(ChecksumError, match="size"):
        verify_or_discard(path, _spec_for(b"hello world"))
    assert not path.exists()


# --- safe extraction -----------------------------------------------------------------------------


def _add(tar: tarfile.TarFile, name: str, data: bytes = b"RIFFdata") -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def _evil_tar(path: Path) -> None:
    with tarfile.open(path, "w:gz") as tar:
        directory = tarfile.TarInfo("test")
        directory.type = tarfile.DIRTYPE
        tar.addfile(directory)
        _add(tar, "test/good1.wav", b"one")
        _add(tar, "../evil.wav")
        _add(tar, "/abs/evil2.wav")
        link = tarfile.TarInfo("test/link.wav")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(link)
        _add(tar, "test/notes.txt")
        _add(tar, "test/good1.wav", b"two")  # the same name again


def test_extraction_keeps_only_the_good_member_and_reports_the_rest(tmp_path):
    archive, dest = tmp_path / "evil.tar.gz", tmp_path / "out"
    _evil_tar(archive)
    dest.mkdir()
    report = extract_clips(archive, dest)
    assert report.names == ("good1.wav",)
    assert (dest / "good1.wav").read_bytes() == b"one"
    assert sorted(path.name for path in dest.iterdir()) == ["good1.wav"]
    assert not (tmp_path / "evil.wav").exists()
    reasons = dict(report.rejected)
    assert reasons["../evil.wav"] == "unsafe path"
    assert reasons["/abs/evil2.wav"] == "unsafe path"
    assert reasons["test/link.wav"] == "not a regular file"
    assert reasons["test/notes.txt"] == "not a clip file name"
    assert len(report.rejected) == 5  # the second good1.wav is a duplicate


def test_extraction_with_an_allow_list_skips_what_the_manifest_does_not_name(tmp_path):
    archive, dest = tmp_path / "evil.tar.gz", tmp_path / "out"
    _evil_tar(archive)
    dest.mkdir()
    report = extract_clips(archive, dest, allowed={"other.wav"})
    assert report.names == () and ("test/good1.wav", "not in the manifest") in report.rejected


# --- TSV and digits ------------------------------------------------------------------------------


def _tsv(*rows: tuple[str, str, str]) -> str:
    return "".join(
        f"{i}\t{clip}\t{raw}\t{norm}\ttokens\t16000\tFEMALE\n"
        for i, (clip, raw, norm) in enumerate(rows)
    )


def test_tsv_rows_are_read_by_clip_id():
    text = _tsv(("a.wav", ROW_WORDS + "।", ROW_WORDS), ("b.wav", ROW_ASCII, ROW_ASCII))
    refs = parse_tsv(text, ["a.wav", "b.wav"])
    assert refs["a.wav"].raw == ROW_WORDS + "।" and refs["a.wav"].norm == ROW_WORDS
    assert set(refs) == {"a.wav", "b.wav"}


@pytest.mark.parametrize(
    ("text", "ids", "needle"),
    [
        ("0\ta.wav\tonly three\n", ["a.wav"], "columns"),
        (_tsv(("a.wav", ROW_WORDS, ROW_WORDS)) * 2, ["a.wav"], "duplicate"),
        (_tsv(("a.wav", ROW_WORDS, ROW_WORDS)), ["a.wav", "b.wav"], "missing"),
        (
            _tsv(("a.wav", ROW_WORDS, ROW_WORDS), ("c.wav", ROW_WORDS, ROW_WORDS)),
            ["a.wav"],
            "unexpected",
        ),
        (_tsv(("a.wav", " ", ROW_WORDS)), ["a.wav"], "empty"),
    ],
)
def test_a_bad_tsv_fails_with_a_clear_error(text, ids, needle):
    with pytest.raises(ManifestError, match=needle):
        parse_tsv(text, ids)


def test_digit_free_sees_ascii_and_devanagari_digits():
    assert digit_free(ROW_WORDS)
    assert not digit_free(ROW_ASCII)
    assert not digit_free(ROW_DEVANAGARI)


# --- choosing clips ------------------------------------------------------------------------------

IDS = [f"{n:03d}.wav" for n in range(50)]


def test_sampling_is_deterministic_per_seed_and_differs_between_seeds():
    first = choose_clips(IDS, sample=10, seed=7)
    assert first == choose_clips(list(reversed(IDS)), sample=10, seed=7)
    assert first != choose_clips(IDS, sample=10, seed=8)
    assert len(set(first)) == 10 and first == sorted(first)


def test_limit_takes_the_first_ids_in_order_and_both_options_are_refused():
    assert choose_clips(list(reversed(IDS)), limit=3) == IDS[:3]
    assert choose_clips(IDS) == IDS and choose_clips(IDS, sample=500) == IDS
    with pytest.raises(ValueError, match="one of"):
        choose_clips(IDS, limit=3, sample=3)


# --- download ------------------------------------------------------------------------------------


class DyingStream(io.BytesIO):
    """A response that delivers its first chunk and then loses the connection."""

    def __init__(self, first: bytes) -> None:
        super().__init__(first)
        self.sent = False

    def read(self, size: int | None = -1) -> bytes:
        if self.sent:
            raise ConnectionResetError("connection reset by peer")
        self.sent = True
        return super().read(size)


def test_a_stream_that_fails_midway_leaves_neither_a_part_file_nor_a_target(tmp_path):
    content = b"hello world"
    target = tmp_path / "f.bin"
    with pytest.raises(ConnectionResetError):
        download(
            _spec_for(content), target, lambda url: DyingStream(content[:5]), lambda message: None
        )
    assert list(tmp_path.iterdir()) == []


def test_a_complete_download_is_renamed_into_place_and_leaves_no_part_file(tmp_path):
    content = b"hello world"
    target = tmp_path / "f.bin"
    download(_spec_for(content), target, lambda url: io.BytesIO(content), lambda message: None)
    assert [path.name for path in tmp_path.iterdir()] == ["f.bin"]
    assert target.read_bytes() == content
