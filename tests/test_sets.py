"""Queries on the made-up corpus: what operators do to the results of their parts."""

from collections import defaultdict
from functools import cache

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from world import World, letter

WORDS = [
    "budget",
    "wombat",
    "capy*",
    '"garden party"',
    "予算",
    "привет",
    "foo_bar",
    "report",
    "tea",
]
PARTS = [
    *WORDS, "from:me", "to:me", "from:quinn", "with:zoe",
    "cc:jimbo", "from:@example.org", "from:example.com", "subject:report", "subject:re", "filename:pdf", "has:attachment",
    "is:unread", "is:read", "is:flagged", "is:answered", "is:invitation", "in:inbox", "in:sent", "in:archive", "in:drafts", "in:lists/dev",
    "account:archive", "after:2026-12-01", "before:2025-06-01", "newer_than:2y", "older_than:3y",
]  # fmt: skip

atoms = st.sampled_from(PARTS)
queries = st.recursive(
    atoms.map(lambda one: ("part", one)),
    lambda inner: (
        st.tuples(st.just("not"), inner)
        | st.tuples(st.just("all"), st.lists(inner, min_size=2, max_size=3))
        | st.tuples(st.just("any"), st.lists(inner, min_size=2, max_size=3))
    ),
    max_leaves=6,
)


@cache
def found(world: World, query: str) -> frozenset[str]:
    rows = world.objects("find", "--all", "--newest", query)
    total = rows.pop()
    assert total["total"] == total["shown"] == len(rows)
    times = [row["time"] for row in rows]
    assert times == sorted(times, reverse=True)
    return frozenset(place["path"] for row in rows for place in row["places"][:1])


@given(queries)
def test_order(everything: World, query) -> None:
    """The usual order has the same messages as the one by date. Those that lack a word come
    last, and the first few are the first of all."""
    text = written(query)
    rows = everything.objects("find", "--all", text)[:-1]
    paths = [row["places"][0]["path"] for row in rows]
    assert len(paths) == len(set(paths)) and set(paths) == found(everything, text)
    lacking = [row["words_earlier"] for row in rows]
    assert lacking == sorted(lacking)
    assert everything.objects("find", "-n", "3", text)[:-1] == rows[:3]


@cache
def copies(world: World) -> dict[str, frozenset[str]]:
    """The folders that each message has a copy in."""
    rows = world.objects("find", "--all", "in:anywhere")[:-1]
    return {
        row["places"][0]["path"]: frozenset(place["folder"] for place in row["places"])
        for row in rows
    }


def lies(place: str, folder: str) -> bool:
    field, _, name = place.partition(":")
    return folder.startswith(f"{name}/") if field == "account" else name in folder.lower()


def written(query) -> str:
    match query:
        case ("part", one):
            return one
        case ("not", inner):
            return f"-({written(inner)})"
        case ("all", some):
            return "(" + " ".join(map(written, some)) + ")"
        case _:
            return "(" + " OR ".join(map(written, query[1])) + ")"


def both_ways(query) -> list:
    """The query, and the same with a date that every message has. If the dates leave few
    messages, a search looks up the people and places of each."""
    return [query, ("all", [query, ("part", "after:1900-01-01")])]


def expected(world: World, query) -> frozenset[str]:
    """What the parts of a query say of the messages that match, each taken by itself."""
    match query:
        case ("part", one):
            return found(world, f"in:anywhere {one}")
        case ("not", inner):
            return found(world, "in:anywhere") - expected(world, inner)
        case ("all", _):
            some = [(one, where(world, one)) for one in parts(query)]
            inside, outside = one_copy([known for _, known in some if known])
            fits = frozenset(
                path
                for path, folders in copies(world).items()
                if (inside is None or folders & inside)
                and not any(folders & one for one in outside)
            )
            return fits.intersection(*(expected(world, one) for one, known in some if not known))
        case _:
            return frozenset.union(*(expected(world, one) for one in query[1]))


def where(world: World, query) -> tuple[bool, frozenset[str]] | None:
    """The folders that a query asks for, if it asks for nothing else, and whether a copy has
    to be in one of them, or none may."""
    match query:
        case ("part", one) if one.startswith(("in:", "account:")):
            every = frozenset.union(*copies(world).values())
            return True, frozenset(folder for folder in every if lies(one, folder))
        case ("not", inner):
            known = where(world, inner)
            return known and (not known[0], known[1])
        case ("any", some):
            named = [known for one in some if (known := where(world, one)) and known[0]]
            if len(named) == len(some):
                return True, frozenset.union(*(folders for _, folders in named))
        case ("all", _):
            some = [where(world, one) for one in parts(query)]
            inside, outside = one_copy([known for known in some if known])
            if None not in some and inside is not None and not outside:
                return True, inside
    return None


def one_copy(
    places: list[tuple[bool, frozenset[str]]],
) -> tuple[frozenset[str] | None, list[frozenset[str]]]:
    """The folders where one copy has to be, unless none are named, and those where no copy
    may be."""
    named = [folders for has, folders in places if has]
    excluded = [folders for has, folders in places if not has]
    if not named:
        return None, excluded
    inside = frozenset.intersection(*named)
    taken = [folders for folders in excluded if folders & inside]
    return inside.difference(*taken), [one for one in excluded if one not in taken]


def parts(query) -> list:
    """What a query asks for, one after another. Brackets in brackets change nothing."""
    return [part for one in query[1] for part in parts(one)] if query[0] == "all" else [query]


def kind(query) -> str:
    """Whether a part asks for words that can be anywhere, for messages without them, or for
    something else."""
    match query:
        case ("part", one):
            return "words" if one in WORDS else "other"
        case ("not", inner):
            return {"words": "without", "without": "words", "other": "other"}[kind(inner)]
        case ("any", some) if all(kind(one) == "words" for one in some):
            return "words"
        case _:
            return "other"


@cache
def conversations(world: World) -> list[list[tuple[int, str]]]:
    """The messages of each conversation, oldest first."""
    rows = world.objects("find", "--all", "in:anywhere")[:-1]
    members = defaultdict(list)
    for row in rows:
        members[row["thread"]].append((row["time"], row["places"][0]["path"]))
    return [sorted(some) for some in members.values()]


def completing(world: World, query) -> list[set[str]]:
    """For each conversation without a message that meets the query, the first message that
    does, but for words in earlier ones. Several can have the same time."""
    sets = defaultdict(list)
    places = [one for one in parts(query) if where(world, one)]
    for one in [one for one in parts(query) if one not in places] + [("all", places)] * bool(
        places
    ):
        sets[kind(one)].append(expected(world, one))
    everything = found(world, "in:anywhere")
    said, others = sets["words"], sets["other"]
    unwanted = [everything - one for one in sets["without"]]
    if not said or (len(said) == 1 and not others and not unwanted):
        return []
    allowed = frozenset.intersection(found(world, ""), *others)
    whole = allowed & expected(world, query)
    out = []
    for members in conversations(world):
        until = {
            path: [other for at, other in members if at <= time]
            for time, path in members
            if path in allowed
        }
        completed = [
            (time, path)
            for time, path in members
            if path in until
            and all(any(other in some for other in until[path]) for some in said)
            and not any(other in some for other in until[path] for some in unwanted)
            and (others or unwanted or any(path in some for some in said))
        ]
        if completed and not any(path in whole for _, path in members):
            out.append({path for time, path in completed if time == completed[0][0]})
    return out


@given(queries)
def test_operators(everything: World, query) -> None:
    for one in both_ways(query):
        rows = found(everything, written(one))
        whole = expected(everything, one) & found(everything, "")
        assert whole <= rows
        rest = rows - whole
        some = completing(everything, one)
        assert len(rest) == len(some) and all(len(rest & first) == 1 for first in some)


@given(queries)
def test_conversations(everything: World, query) -> None:
    """A conversation is found if one of its messages is."""
    text = written(query)
    rows = everything.objects("find", "--all", "--threads", text)
    matching = {row["thread"] for row in everything.objects("find", "--all", text)[:-1]}
    assert {row["thread"] for row in rows[:-1]} == matching
    assert rows[-1]["total"] == len(matching) == len(rows) - 1


FOLDERS = [f"{account}/{name}" for account in ("home", "work", "role") for name in ("INBOX", "Old")]

places = st.recursive(
    st.sampled_from(
        ["in:inbox", "in:old", "account:home", "account:work", "account:role", "subject:odd"]
    ).map(lambda one: ("part", one)),
    lambda inner: (
        st.tuples(st.just("not"), inner)
        | st.tuples(st.just("all"), st.lists(inner, min_size=2, max_size=4))
        | st.tuples(st.just("any"), st.lists(inner, min_size=2, max_size=3))
    ),
    max_leaves=7,
)


@pytest.fixture(scope="module")
def scattered(tmp_path_factory: pytest.TempPathFactory) -> World:
    """A message for each way to have copies in some folders."""
    world = World(tmp_path_factory.mktemp("scattered") / "world")
    for number in range(1, 2 ** len(FOLDERS)):
        subject = "Odd" if number % 2 else "Even"
        data = letter("a@example.org", "me@example.com", subject, "Hello", name=f"n{number}")
        for at, folder in enumerate(FOLDERS):
            if number >> at & 1:
                world.put(data, folder)
    world.make()
    return world


@settings(max_examples=300)
@given(places)
def test_places(scattered: World, query) -> None:
    for one in both_ways(query):
        assert found(scattered, written(one)) == expected(scattered, one)
