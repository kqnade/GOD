"""Remembered utterances and a compact store for the seed corpus."""

from __future__ import annotations

import re
from array import array
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import overload

_NON_REUDY_TAIL_CHARS = re.compile(r"[^ぁ-んー−？！?!\.]+")
_HASH_MASK = (1 << 64) - 1
_BUCKET_SHIFT = 56
_BUCKET_COUNT = 1 << (64 - _BUCKET_SHIFT)
_INT32_MIN = -(1 << 31)
_INT32_MAX = (1 << 31) - 1


@dataclass(frozen=True, slots=True)
class MemoryMessage:
    message_id: int
    author_id: int
    content: str
    conversation_id: int = 0


def normalize_tail(text: str) -> str:
    """Match Reudy's hiragana-and-punctuation-only tail normalizer."""
    normalized = _NON_REUDY_TAIL_CHARS.sub("", text)
    return (
        normalized.replace("？", "?")
        .replace("！", "!")
        .replace("−", "ー")
    )


def tail_keys(text: str, *, comparison_length: int = 6) -> set[str]:
    """Return the same tail and one-character-omission keys Reudy indexes."""
    normalized = normalize_tail(text)
    if len(normalized) <= 1:
        return set()
    if len(normalized) < comparison_length:
        return {normalized}

    tail = normalized[-comparison_length:]
    keys = {tail}
    keys.update(tail[:index] + tail[index + 1 :] for index in range(len(tail)))
    return keys


def _tail_hash(key: str) -> int:
    # Only compared within this process, so the salted built-in hash is fine.
    return hash(key) & _HASH_MASK


class SeedCorpus(Sequence[MemoryMessage]):
    """A read-only corpus held as packed bytes instead of Python objects.

    A few hundred thousand ``MemoryMessage`` objects plus a ``dict`` of
    tail keys cost over 100 MB. Here the text is one UTF-8 blob, the
    per-message fields are typed arrays, and the tail index is a sorted
    array of key hashes pointing into one array of message indices.
    Messages are numbered like the old list: ids count down from -1 and
    authors alternate, so consecutive lines read as a two-person dialogue.
    """

    __slots__ = (
        "_blob",
        "_offsets",
        "_lengths",
        "_conversation_ids",
        "_tail_hashes",
        "_tail_starts",
        "_tail_postings",
    )

    def __init__(self, entries: Iterable[tuple[int, str]] = ()) -> None:
        blob = bytearray()
        offsets = array("I", [0])
        lengths = array("I")
        conversation_ids = array("q")
        bucket_hashes = [array("Q") for _ in range(_BUCKET_COUNT)]
        bucket_indices = [array("I") for _ in range(_BUCKET_COUNT)]

        for index, (conversation_id, content) in enumerate(entries):
            blob += content.encode("utf-8", "surrogatepass")
            offsets.append(len(blob))
            lengths.append(len(content))
            conversation_ids.append(conversation_id)
            for key in tail_keys(content):
                key_hash = _tail_hash(key)
                bucket = key_hash >> _BUCKET_SHIFT
                bucket_hashes[bucket].append(key_hash)
                bucket_indices[bucket].append(index)

        if conversation_ids and (
            _INT32_MIN <= min(conversation_ids)
            and max(conversation_ids) <= _INT32_MAX
        ):
            conversation_ids = array("i", conversation_ids)

        # Sorting bucket by bucket keeps the temporary int objects small.
        tail_hashes = array("Q")
        tail_starts = array("I")
        tail_postings = array("I")
        for hashes, indices in zip(bucket_hashes, bucket_indices):
            previous: int | None = None
            order = sorted(range(len(hashes)), key=hashes.__getitem__)
            for position in order:
                key_hash = hashes[position]
                if key_hash != previous:
                    tail_hashes.append(key_hash)
                    tail_starts.append(len(tail_postings))
                    previous = key_hash
                tail_postings.append(indices[position])
        tail_starts.append(len(tail_postings))

        self._blob = bytes(blob)
        self._offsets = offsets
        self._lengths = lengths
        self._conversation_ids = conversation_ids
        self._tail_hashes = tail_hashes
        self._tail_starts = tail_starts
        self._tail_postings = tail_postings

    @classmethod
    def from_messages(cls, messages: Iterable[MemoryMessage]) -> SeedCorpus:
        return cls(
            (message.conversation_id, message.content)
            for message in messages
        )

    @classmethod
    def load(cls, path: Path) -> SeedCorpus:
        return cls(_read_corpus_file(path))

    def __len__(self) -> int:
        return len(self._lengths)

    @overload
    def __getitem__(self, index: int) -> MemoryMessage: ...

    @overload
    def __getitem__(self, index: slice) -> list[MemoryMessage]: ...

    def __getitem__(
        self,
        index: int | slice,
    ) -> MemoryMessage | list[MemoryMessage]:
        if isinstance(index, slice):
            return [
                self[position]
                for position in range(*index.indices(len(self)))
            ]
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError("seed corpus index out of range")
        return MemoryMessage(
            message_id=-(index + 1),
            author_id=index % 2,
            content=self.content(index),
            conversation_id=self._conversation_ids[index],
        )

    def __iter__(self) -> Iterator[MemoryMessage]:
        for index in range(len(self)):
            yield self[index]

    def content(self, index: int) -> str:
        return self._blob[
            self._offsets[index] : self._offsets[index + 1]
        ].decode("utf-8", "surrogatepass")

    def content_length(self, index: int) -> int:
        """Length in characters, without decoding the text."""
        return self._lengths[index]

    def tail_matches(self, keys: Iterable[str]) -> set[int]:
        """Indices of messages that share at least one tail key."""
        matches: set[int] = set()
        hashes = self._tail_hashes
        for key in keys:
            key_hash = _tail_hash(key)
            position = bisect_left(hashes, key_hash)
            if position < len(hashes) and hashes[position] == key_hash:
                matches.update(
                    self._tail_postings[
                        self._tail_starts[position] : self._tail_starts[
                            position + 1
                        ]
                    ]
                )
        return matches

    def indices_containing(self, word: str) -> list[int]:
        """Ascending indices of messages whose text contains ``word``."""
        if not word:
            return list(range(len(self)))
        needle = word.encode("utf-8", "surrogatepass")
        blob = self._blob
        offsets = self._offsets
        indices: list[int] = []
        position = blob.find(needle)
        while position >= 0:
            index = bisect_right(offsets, position) - 1
            end = offsets[index + 1]
            if position + len(needle) <= end:
                indices.append(index)
                position = blob.find(needle, end)
            else:
                # The match straddles two messages; it is not a real one.
                position = blob.find(needle, position + 1)
        return indices


def _read_corpus_file(path: Path) -> Iterator[tuple[int, str]]:
    with path.open(encoding="utf-8") as lines:
        for raw_line in lines:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            conversation_id = 0
            content = line
            prefix, separator, remainder = line.partition("\t")
            if separator and prefix.lstrip("-").isdigit():
                conversation_id = int(prefix)
                content = remainder.strip()
            if content:
                yield conversation_id, content


def load_seed_corpus(path: Path | None) -> SeedCorpus:
    if path is None:
        return SeedCorpus()
    return SeedCorpus.load(path)
