#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14"
# ///
"""Write src/index/unicode.cinch: how each character folds, and which characters make words."""

import textwrap
import unicodedata
from collections.abc import Iterator
from itertools import groupby
from pathlib import Path

MODULE = Path(__file__).parent.parent / "src/index/unicode.cinch"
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
INVISIBLE = [
    *(0xAD, 0x34F, 0x61C, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x3164, 0xFEFF, 0xFFA0),
    *range(0x180B, 0x1810),
    *range(0x200B, 0x2010),
    *range(0x202A, 0x202F),
    *range(0x2060, 0x2070),
    *range(0xFE00, 0xFE10),
    *range(0xE0000, 0xE1000),
]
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
    # The table has spaces between its entries, and both kinds of space end a word.
    return (f" {plain} " if is_sign(character) else plain).replace(" ", "\u00a0")


def is_sign(character: str) -> bool:
    """Whether it stands for some letters or digits, and isn't part of a word beside it, as in
    ``Zoom™`` or ``①One``."""
    made_of = unicodedata.decomposition(character)
    return made_of.startswith("<circle>") or (
        made_of != "" and unicodedata.category(character) == "So"
    )


def word_class(character: str) -> str:
    if unicodedata.category(character) not in WORD_CATEGORIES:
        return ""
    return "c" if any(ord(character) in script for script in UNSPACED) else "w"


def source(character: str) -> str:
    plain = (
        character.isprintable() and not unicodedata.combining(character) and character not in '"\\ '
    )
    return (
        character
        if plain and unicodedata.category(character)[0] != "M"
        else f"\\u{{{ord(character):x}}}"
    )


def fold_entries() -> list[str]:
    changed = [(one, folded(one)) for one in assigned() if ord(one) >= 0x80 and folded(one) != one]
    return ["".join(map(source, one + to)) for one, to in changed]


def class_entries() -> list[str]:
    classes = [(ord(one), word_class(one)) for one in assigned()]
    entries = []
    for (_, name), run in groupby(
        enumerate(classes), key=lambda item: (item[1][0] - item[0], item[1][1])
    ):
        codes = [code for _, (code, _) in run]
        if name:
            entries.append(f"{codes[0]:x}" + (f"-{codes[-1]:x}" if len(codes) > 1 else "") + name)
    return entries


def lines(entries: list[str]) -> str:
    packed = textwrap.wrap(" ".join(entries), 100, break_long_words=False, break_on_hyphens=False)
    return "\n".join(f"  {line}" for line in packed)


def main() -> None:
    MODULE.write_text(f'''\
-- Written by tools/unicode.py from Unicode {unicodedata.unidata_version}. Don't edit it by hand.
export folds, classes

-- | Each character that folding changes, and what replaces it. They're in the order of
-- their codes, with one space or line break between them.
folds: String
folds = """
{lines(fold_entries())}
  """

-- | The characters that words are made of, as ranges of codes in order: `w` for parts of
-- words, and `c` for those that are words by themselves.
classes: String
classes = """
{lines(class_entries())}
  """
''')


if __name__ == "__main__":
    main()
