"""What an index holds, without the numbers that it gives to rows. Two indexes of the same
mail have to be equal in this form."""

import sqlite3
import struct
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

type Key = tuple[int, int]
"""The hash and the digest of a message."""
type Person = tuple[str, str, int, str]


@dataclass
class Message:
    plain: list[object]
    names: tuple[int, ...]
    pieces: tuple[int, ...]
    loose: tuple[int, ...]
    people: list[list[Person]]
    places: set[tuple[str, str]] = field(default_factory=set)
    roles: set[tuple[Person, int]] = field(default_factory=set)
    words: defaultdict[str, list[tuple[int, str]]] = field(
        default_factory=lambda: defaultdict(list)
    )
    """The words of each column with their places."""


@dataclass
class Contents:
    messages: dict[Key, Message]
    conversations: set[frozenset[Key]]
    names: dict[int, frozenset[Key]]
    answers: set[tuple[int, Key]]
    not_messages: set[tuple[str, str]]


def numbers(packed: bytes, size: str) -> tuple[int, ...]:
    return tuple(one for (one,) in struct.iter_unpack(size, packed))


def contents(path: Path) -> Contents:
    """Read an index."""
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as database:
        rows = database.execute
        keys: dict[int, Key] = {
            id: (hash, digest)
            for id, hash, digest in rows(
                "SELECT id, hash, digest FROM message JOIN detail ON message = id"
            )
        }
        assert len(set(keys.values())) == len(keys), "a message is there twice"
        assert not rows("SELECT * FROM dirty").fetchall()
        people: dict[int, Person] = {
            id: (address, name, mine, words)
            for id, address, name, mine, words in rows(
                "SELECT id, address, name, mine, words FROM person"
            )
        }
        messages: dict[Key, Message] = {}
        together: defaultdict[int, set[Key]] = defaultdict(set)
        for id, conversation, *plain, names, pieces, loose, those in rows(
            "SELECT id, conversation, date, flags, position, message_id, subject, files, names,"
            " pieces, loose, people FROM message JOIN detail ON message = id"
        ):
            together[conversation].add(keys[id])
            messages[keys[id]] = Message(
                plain,
                numbers(names, "<q"),
                numbers(pieces, "<I"),
                numbers(loose, "<I"),
                [[people[int(one)] for one in role.split(",") if one] for role in those.split(";")],
            )
        not_messages: set[tuple[str, str]] = set()
        for folder, name, message in rows(
            "SELECT path, name, message FROM place JOIN folder ON folder.id = place.folder"
        ):
            (messages[keys[message]].places if message else not_messages).add((folder, name))
        for person, role, message in rows("SELECT person, role, message FROM party"):
            messages[keys[message]].roles.add((people[person], role))
        rows("CREATE VIRTUAL TABLE temp.spelled USING fts5vocab(main, word, instance)")
        for word, message, column, offset in rows(
            "SELECT term, doc, col, offset FROM temp.spelled ORDER BY doc, col, offset"
        ):
            messages[keys[message]].words[column].append((offset, word))
        return Contents(
            messages,
            {frozenset(some) for some in together.values()},
            {
                name: frozenset(together[conversation])
                for name, conversation in rows("SELECT hash, conversation FROM name")
            },
            {
                (parent, keys[message])
                for parent, message in rows("SELECT parent, message FROM answer")
            },
            not_messages,
        )
