"""The in-memory audio cache is bounded in bytes as well as in items (finding V-07): one read-back
can be several megabytes, so thirty-two of them must not be able to fill the memory."""

from pathlib import Path

from app.voice.tts import MEMORY_BYTES, MEMORY_ITEMS, WavStore

BUDGET = 100
ENTRY = 40
MEGABYTE = 1024 * 1024
MAX_DEFAULT_BUDGET = 64 * MEGABYTE


def keys(count: int) -> list[str]:
    return [f"{index:032x}" for index in range(count)]


def test_the_oldest_entries_go_when_the_byte_budget_is_spent(tmp_path: Path) -> None:
    store = WavStore(tmp_path, memory_items=MEMORY_ITEMS, memory_bytes=BUDGET)
    names = keys(4)
    for name in names:
        store.put(name, bytes(ENTRY), persist=False)
    assert [store.get(name) for name in names[:2]] == [None, None]
    assert [store.get(name) is not None for name in names[2:]] == [True, True]


def test_the_newest_entry_is_kept_even_when_it_alone_is_over_budget(tmp_path: Path) -> None:
    store = WavStore(tmp_path, memory_items=MEMORY_ITEMS, memory_bytes=BUDGET)
    small, huge = keys(2)
    store.put(small, bytes(ENTRY), persist=False)
    store.put(huge, bytes(BUDGET * 3), persist=False)
    assert store.get(small) is None
    assert store.get(huge) == (bytes(BUDGET * 3), False)


def test_putting_a_key_again_does_not_count_it_twice(tmp_path: Path) -> None:
    store = WavStore(tmp_path, memory_items=MEMORY_ITEMS, memory_bytes=BUDGET)
    first, second = keys(2)
    store.put(first, bytes(60), persist=False)
    store.put(first, bytes(60), persist=False)
    store.put(second, bytes(30), persist=False)
    assert store.get(first) is not None
    assert store.get(second) is not None


def test_the_item_limit_still_applies_under_a_large_budget(tmp_path: Path) -> None:
    store = WavStore(tmp_path, memory_items=2, memory_bytes=BUDGET * BUDGET)
    names = keys(3)
    for name in names:
        store.put(name, b"x", persist=False)
    assert store.get(names[0]) is None
    assert store.get(names[2]) is not None


def test_an_entry_read_back_from_disk_counts_towards_the_budget(tmp_path: Path) -> None:
    names = keys(3)
    for name in names:
        WavStore(tmp_path).put(name, bytes(ENTRY), persist=True)
    store = WavStore(tmp_path, memory_items=MEMORY_ITEMS, memory_bytes=BUDGET)
    for name in names:
        assert store.get(name) == (bytes(ENTRY), True)  # from disk, and then from memory
    assert store.get(names[0]) == (bytes(ENTRY), True)  # evicted from memory, found on disk again


def test_the_default_budget_is_a_few_dozen_megabytes() -> None:
    assert MEGABYTE <= MEMORY_BYTES <= MAX_DEFAULT_BUDGET
