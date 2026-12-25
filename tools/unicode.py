#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14"
# ///
"""Write src/index/unicode.cinch: how each character folds, and which characters make words."""

import textwrap
import unicodedata
from collections.abc import Iterator
from itertools import batched
from pathlib import Path

MODULE = Path(__file__).parent.parent / "src/index/unicode.cinch"
ROW = 128
# Without other numbers ("No"). Folding makes digits of those like ² and ½, and the rest stand
# beside words: ❶ before the first of a line, and the Bengali ৷ as a bar between two.
WORD_CATEGORIES = {"Lu", "Ll", "Lt", "Lm", "Lo", "Mn", "Mc", "Nd", "Nl"}
# What decomposition leaves alone, as people type it on a plain keyboard.
PLAIN = {
    "æ": "ae",
    "œ": "oe",
    "ø": "o",
    "đ": "d",
    "ð": "d",
    "ł": "l",
    "þ": "th",
    "ß": "ss",
    "ı": "i",
    "\u2018": "'",
    "\u2019": "'",
    "\u02bb": "'",
    "\u02bc": "'",
}
# Characters that nobody sees: joiners, marks of direction, variation selectors and tags.
INVISIBLE = {
    *(0xAD, 0x34F, 0x61C, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x3164, 0xFEFF, 0xFFA0),
    *range(0x180B, 0x1810),
    *range(0x200B, 0x2010),
    *range(0x202A, 0x202F),
    *range(0x2060, 0x2070),
    *range(0xFE00, 0xFE10),
    *range(0xE0000, 0xE1000),
}
# Scripts that put no spaces between words: Thai, Lao, Myanmar, Khmer, kana and Han.
UNSPACED = [
    *(range(0xE00, 0xF00), range(0x1000, 0x10A0), range(0x1780, 0x1800), range(0x3005, 0x3008)),
    *(range(0x3040, 0x3100), range(0x3400, 0xA000), range(0xF900, 0xFB00), range(0x20000, 0x33480)),
]


def assigned() -> Iterator[str]:
    for code in range(0x110000):
        if unicodedata.category(chr(code)) not in {"Cn", "Cs", "Co"} or code in INVISIBLE:
            yield chr(code)


def folded(character: str) -> str:
    if ord(character) in INVISIBLE:
        return ""
    if "\uac00" <= character <= "\ud7a3":  # Hangul syllables stay whole.
        return character
    decomposed = unicodedata.normalize("NFKD", character)
    bare = "".join(part for part in decomposed if not unicodedata.combining(part))
    plain = "".join(PLAIN.get(part, part) for part in bare.lower())
    # A space ends a replacement in the module, and both kinds of space end a word.
    return (f" {plain} " if is_sign(character) else plain).replace(" ", "\u00a0")


def is_sign(character: str) -> bool:
    """Whether it stands for some letters or digits, and isn't part of a word beside it, as in
    ``Zoom™`` or ``①One``."""
    made_of = unicodedata.decomposition(character)
    return made_of.startswith("<circle>") or (
        made_of != "" and unicodedata.category(character) == "So"
    )


def word_class(character: str) -> int:
    if unicodedata.category(character) not in WORD_CATEGORIES:
        return 0
    return 2 if any(ord(character) in script for script in UNSPACED) else 1


def wrapped(replacements: set[str]) -> str:
    return "\n".join(
        textwrap.wrap(
            " ".join(sorted(replacements)), 98, break_long_words=False, break_on_hyphens=False
        )
    )


def places(text: str) -> dict[str, int]:
    """Where each replacement starts in the text, counted in bytes from one. An empty one is at
    the end."""
    found, at = {"": len(text.encode()) + 1}, 1
    for replacement in text.replace("\n", " ").split(" "):
        found[replacement] = at
        at += len(replacement.encode()) + 1
    return found


def rows(numbers: list[int]) -> list[tuple[int, ...]]:
    """The numbers in rows, each different row once, below rows with the numbers of rows."""
    found: dict[tuple[int, ...], int] = {}
    while len(numbers) > ROW:
        numbers = [found.setdefault(row, len(found) + 1) for row in batched(numbers, ROW)]
    return [tuple(numbers), *found]


def digits(number: int) -> str:
    return "".join(chr(ord("0") + (number >> shift & 63)) for shift in (12, 6, 0))


def source(character: str) -> str:
    plain = (
        character.isprintable()
        and unicodedata.category(character)[0] != "M"
        and character not in '"\\'
    )
    return character if plain or character == "\n" else f"\\u{{{ord(character):x}}}"


def literal(text: str) -> str:
    return textwrap.indent("".join(map(source, text)), "  ")


def main() -> None:
    folds = {one: folded(one) for one in assigned() if ord(one) >= 0x80 and folded(one) != one}
    replacements = wrapped(set(folds.values()) - {""})
    place = places(replacements)
    numbers = [0] * ROW**3
    for one in assigned():
        numbers[ord(one)] = word_class(one) + 4 * (place[folds[one]] if one in folds else 0)
    table = "\n".join("".join(map(digits, row)) for row in rows(numbers))
    MODULE.write_text(f'''\
-- Written by tools/unicode.py from Unicode {unicodedata.unidata_version}. Don't edit it by hand.
export table, replacements

-- | A number for each character: 1 for a part of a word, 2 for a word by itself or 0, and four
-- times the place of what replaces it, counted from one, or 0 if it stays.
--
-- They're in rows of {ROW}, with a line break after each row, and a number has three digits of 64,
-- which are the characters from `0` to `o`. The first row says which row has the numbers of the
-- rows for each {ROW**2:,} characters, and that one which row has the numbers of each {ROW}.
table: String
table = """
{literal(table)}
  """

-- | What replaces characters, with one space or line break between them.
replacements: String
replacements = """
{literal(replacements)}
  """
''')


if __name__ == "__main__":
    main()
