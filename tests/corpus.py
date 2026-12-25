"""A seeded generator of made-up maildirs.

``generate(seed)`` is pure: it returns the files of a maildir tree as data.
``write`` puts them on disk. Everything here is invented.
"""

import base64
import binascii
import itertools
import os
import quopri
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

CLOCK = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
"""The corpus's idea of now. No message is dated later, except the deliberate ones."""

WORDS = [
    "wombat",
    "capybara",
    "quokka",
    "numbat",
    "bilby",
    "budget",
    "meeting",
    "report",
    "draft",
    "agenda",
    "invoice",
    "garden",
    "lantern",
    "harbour",
    "compiler",
    "kernel",
    "sandwich",
    "piano",
    "orchid",
    "ledger",
    "voyage",
    "tundra",
    "pixel",
    "quartz",
    "marmalade",
    "don't",
    "can't",
    "at&t",
    "C++",
    "C#",
    "3.14",
    "1,000",
    "foo-bar",
    "foo_bar",
    "x86_64",
    "e-mail",
    "re-index",
    "naïve",
    "café",
    "Ångström",
    "smørrebrød",
    "Æsir",
    "đorđe",
    "résumé",
    "crème",
    "über",
    "straße",
    "İstanbul",
    "ﬁle",
    "Ⅻ",
    "½",
    "μέλι",
    "θάλασσα",
    "Ωμέγα",
    "привет",
    "молоко",
    "Москва",
    "東京",
    "会議",
    "予算",
    "中文",
    "邮件",
    "한국어",
    "ภาษาไทย",
    "مرحبا",
    "👍",
    "🦘",
]
PLAIN_WORDS = [w for w in WORDS if w.isascii() and w.isalpha()]
PHRASES = [
    "hi there",
    "annual report",
    "budget meeting",
    "garden party",
    "xx, yy",
    "wombat capybara",
]
LINKS = [
    "https://example.com/a/b?c=1&d=2",
    "http://lists.example.org/pipermail/dev/",
    "www.example.net",
    "mailto:quinn@example.com",
    "ftp://files.example.org/x.tar.gz",
    "/usr/local/share/doc",
    "10:30",
]

PEOPLE: list[tuple[str, str]] = [
    ("Quinn Harper", "quinn@example.com"),
    ("Jimbo", "jimbo@example.org"),
    ("Åsa Öberg", "asa.oberg@example.se"),
    ("Zoë Washburne", "zoe@example.net"),
    ("山田太郎", "taro@example.jp"),
    ("Иван Петров", "ivan@example.ru"),
    ("Μαρία Παππά", "maria@example.gr"),
    ("Quill, Esther", "esther@example.com"),
    ("O'Brien, Siobhán", "siobhan.obrien@example.ie"),
    ("", "nameless@example.com"),
    ("Dev List", "dev@lists.example.org"),
    ("Alex Example", "me@example.com"),
    ("Alex Work", "me@work.example.edu"),
    ("No Reply", "no-reply@shop.example.com"),
    ("Plus Tag", "plus+tag@sub.domain.example.co.uk"),
    ("UPPER", "Upper.Case@Example.COM"),
]
ME = ["me@example.com", "me@work.example.edu"]

MAILDIRS = [
    "inbox",
    "archive/2024",
    "archive/2025",
    "lists/dev",
    "Project Notes",
    "Sent Items",
    "drafts",
    "spam",
    "old",
]
ROOT_MAILDIR = ""

LISTS = ["dev.lists.example.org", "announce.example.net", "mu-fans.example.com"]
TAGS = ["projectx", "todo", "Travel", "money", "naïve", "two words", "c++"]
FILE_NAMES = [
    "report.pdf",
    "budget 2025.xlsx",
    "image.jpg",
    "photo.JPG",
    "notes.txt",
    "résumé.doc",
    "予算.pdf",
    "архив.zip",
    "invite.ics",
    "a-very-long-file-name-that-goes-on-and-on-and-needs-continuation-lines-in-the-header.tar.gz",
    "song.mp3",
    "weird?name:with*chars.bin",
    ".hidden",
    "no_extension",
]
MIME_TYPES = [
    "application/pdf",
    "image/jpeg",
    "image/png",
    "text/plain",
    "text/html",
    "text/calendar",
    "application/zip",
    "application/octet-stream",
    "audio/mpeg",
    "message/rfc822",
    "application/pgp-signature",
]
SEAMS = [
    "",
    "orch<span>id</span>s",
    "<font size=2>wom</font><font size=3>bat</font>",
    "caf&eacute;s",
    "Quinn&#8217;s",
    "mar<b>mal</b>ade",
    "<a href=x>tun</a><!-- -->dra",
]
"""Words with a tag or a reference in them."""
DATE_ZONES = [0, 660, 600, -300, -480, 60, 330, 345, -210, 780]
ALL_FLAGS = ["".join(c) for n in range(7) for c in itertools.combinations("DFPRST", n)]


@dataclass(frozen=True)
class File:
    path: str
    """Relative to the maildir root."""
    data: bytes
    mtime: int


@dataclass(frozen=True)
class Part:
    headers: tuple[tuple[str, str | bytes], ...]
    body: bytes = b""


def render(part: Part) -> bytes:
    lines = [
        name.encode() + b": " + (value if isinstance(value, bytes) else value.encode())
        for name, value in part.headers
    ]
    return b"".join(line + b"\n" for line in lines) + b"\n" + part.body


def b64(data: bytes) -> bytes:
    return base64.encodebytes(data)


def uuencode(data: bytes, name: str) -> bytes:
    lines = [binascii.b2a_uu(data[i : i + 45]) for i in range(0, len(data), 45)]
    return b"begin 644 " + name.encode() + b"\n" + b"".join(lines) + b"`\nend\n"


def encode_body(data: bytes, encoding: str) -> bytes:
    match encoding:
        case "base64":
            return b64(data)
        case "quoted-printable":
            return quopri.encodestring(data)
        case "x-uuencode":
            return uuencode(data, "body.txt")
        case _:
            return data


def encoded_word(text: str, charset: str, how: str) -> str:
    raw = text.encode(charset, errors="replace")
    if how == "B":
        payload = base64.b64encode(raw).decode()
    else:
        payload = "".join(
            chr(b) if chr(b).isascii() and chr(b).isalnum() else "_" if b == 32 else f"={b:02X}"
            for b in raw
        )
    return f"=?{charset}?{how}?{payload}?="


def header_text(rng: random.Random, text: str) -> str | bytes:
    """A header value: ASCII as it is, anything else encoded or raw."""
    if text.isascii():
        return text
    roll = rng.random()
    if roll < 0.12:
        return text.encode()  # raw UTF-8
    charsets = ["utf-8"]
    for name in ["iso-8859-1", "windows-1252", "iso-2022-jp", "gb18030", "koi8-r"]:
        try:
            text.encode(name)
        except UnicodeEncodeError:
            continue
        charsets.append(name)
    return encoded_word(text, rng.choice(charsets), rng.choice("BQ"))


def address(rng: random.Random, name: str, email: str) -> bytes:
    if not name:
        return rng.choice([email, f"<{email}>"]).encode()
    if not name.isascii():
        value = header_text(rng, name)
        raw = value if isinstance(value, bytes) else value.encode()
        return raw + b" <" + email.encode() + b">"
    if any(c in name for c in ",.'"):
        return f'"{name}" <{email}>'.encode()
    return rng.choice(
        [
            f"{name} <{email}>",
            f'"{name}" <{email}>',
            f"{email} ({name})",
            f"{name} (a comment) <{email}>",
        ]
    ).encode()


def address_list(rng: random.Random, count: int) -> bytes:
    return b", ".join(address(rng, *p) for p in rng.sample(PEOPLE, count))


def format_date(when: datetime, zone: int) -> str:
    return when.astimezone(timezone(timedelta(minutes=zone))).strftime("%a, %d %b %Y %H:%M:%S %z")


def sentence(rng: random.Random, low: int = 3, high: int = 12) -> str:
    words = rng.choices(WORDS, k=rng.randint(low, high))
    if rng.random() < 0.15:
        words.insert(rng.randrange(len(words) + 1), rng.choice(PHRASES))
    if rng.random() < 0.08:
        words.insert(rng.randrange(len(words) + 1), rng.choice(LINKS))
    if rng.random() < 0.08:
        words.insert(rng.randrange(len(words) + 1), rng.choice(PEOPLE)[1])
    return " ".join(words) + rng.choice([".", "?", "", ",", ":"])


def paragraphs(rng: random.Random) -> str:
    blocks = [
        "\n".join(sentence(rng) for _ in range(rng.randint(1, 5))) for _ in range(rng.randint(1, 4))
    ]
    if rng.random() < 0.2:
        blocks.append("> " + sentence(rng) + "\n> " + sentence(rng))
    if rng.random() < 0.2:
        blocks.append("-- \n" + rng.choice(PEOPLE)[0])
    return "\n\n".join(blocks) + "\n"


def html(text: str, rng: random.Random) -> str:
    body = "".join(f"<p>{line}</p>\n" for line in text.splitlines() if line)
    return (
        "<!DOCTYPE html>\n<html><head><title>hidden title</title>"
        "<style>p { color: red }</style><script>var secretscript = 1;</script></head>\n"
        f"<body><h1>{rng.choice(PLAIN_WORDS)}</h1>\n{body}<p>{rng.choice(SEAMS)}</p>\n"
        '<a href="https://example.com/linked">linked&nbsp;text</a> &amp; &lt;tags&gt; &eacute;&#233;&#x6771;'
        "<!-- commentword --><table><tr><td>cell</td><td>next</td></tr></table></body></html>\n"
    )


def text_part(rng: random.Random, text: str, subtype: str = "plain") -> Part:
    charset = "utf-8"
    for name in rng.sample(["iso-8859-1", "windows-1252", "iso-2022-jp", "gb18030", "koi8-r"], 5):
        if rng.random() < 0.5:
            try:
                text.encode(name)
            except UnicodeEncodeError:
                continue
            charset = name
            break
    data = text.encode(charset)
    declared = charset
    roll = rng.random()
    if roll < 0.04:
        declared = ""  # missing
    elif roll < 0.07:
        declared = rng.choice(["us-ascii", "utf-8", "iso-8859-7"])  # perhaps wrong
    elif roll < 0.09:
        declared = "x-unknown-charset"
    encoding = rng.choice(
        ["7bit", "8bit", "base64", "quoted-printable", "quoted-printable", "x-uuencode"]
    )
    if encoding == "7bit" and not data.isascii():
        encoding = "8bit"
    content_type = f"text/{subtype}" + (f'; charset="{declared}"' if declared else "")
    headers = [("Content-Type", content_type), ("Content-Transfer-Encoding", encoding)]
    return Part(tuple(headers), encode_body(data, encoding))


def multipart(subtype: str, parts: Sequence[Part], boundary: str, params: str = "") -> Part:
    body = b"".join(b"--" + boundary.encode() + b"\n" + render(p) + b"\n" for p in parts)
    body = b"This is the preamble.\n" + body + b"--" + boundary.encode() + b"--\n"
    content_type = f'multipart/{subtype}; boundary="{boundary}"{params}'
    return Part((("Content-Type", content_type),), body)


def filename_param(rng: random.Random, key: str, name: str) -> bytes:
    """A file name parameter, written in one of the ways seen in real mail."""
    how = rng.choice(["quoted", "rfc2231", "rfc2231-split", "rfc2047", "raw"])
    if how == "quoted" and name.isascii():
        return f'{key}="{name}"'.encode()
    if how == "rfc2231":
        escaped = "".join(f"%{b:02X}" for b in name.encode())
        return f"{key}*=utf-8''{escaped}".encode()
    if how == "rfc2231-split":
        half = len(name) // 2
        escaped = "".join(f"%{b:02X}" for b in name[:half].encode())
        rest = "".join(f"%{b:02X}" for b in name[half:].encode())
        return f"{key}*0*=utf-8''{escaped};\n {key}*1*={rest}".encode()
    if how == "rfc2047" or (not name.isascii() and rng.random() < 0.5):
        return f'{key}="{encoded_word(name, "utf-8", rng.choice("BQ"))}"'.encode()
    return f'{key}="'.encode() + name.encode() + b'"'


def attachment(rng: random.Random, name: str | None = None, mime: str | None = None) -> Part:
    name = name or rng.choice(FILE_NAMES)
    mime = mime or rng.choice([m for m in MIME_TYPES if m != "message/rfc822"])
    content = (sentence(rng) + "\n").encode() * rng.randint(1, 40)
    disposition = rng.choice(["attachment", "attachment", "inline", None])
    content_type = mime.encode()
    if disposition is None or rng.random() < 0.5:
        content_type += b"; " + filename_param(rng, "name", name)
    headers: list[tuple[str, str | bytes]] = [("Content-Type", content_type)]
    if disposition:
        headers.append(
            (
                "Content-Disposition",
                disposition.encode() + b"; " + filename_param(rng, "filename", name),
            )
        )
    headers.append(("Content-Transfer-Encoding", "base64"))
    if rng.random() < 0.15:
        headers.append(("Content-ID", f"<part{rng.randrange(1000)}@example.com>"))
    return Part(tuple(headers), b64(content))


def calendar(rng: random.Random, when: datetime) -> Part:
    start = (when + timedelta(days=3)).strftime("%Y%m%dT%H%M%SZ")
    text = (
        "BEGIN:VCALENDAR\nVERSION:2.0\nMETHOD:REQUEST\nBEGIN:VEVENT\n"
        f"UID:{rng.randrange(10**9)}@example.com\nDTSTART:{start}\n"
        f"SUMMARY:{sentence(rng, 2, 4)}\nLOCATION:Room {rng.randint(1, 9)}\n"
        "ORGANIZER:mailto:quinn@example.com\nEND:VEVENT\nEND:VCALENDAR\n"
    )
    return Part(
        (("Content-Type", 'text/calendar; method=REQUEST; charset="utf-8"'),), text.encode()
    )


def nested(rng: random.Random, when: datetime, serial: int) -> Part:
    inner = text_part(rng, paragraphs(rng))
    headers: tuple[tuple[str, str | bytes], ...] = (
        ("From", address(rng, *rng.choice(PEOPLE))),
        ("To", address(rng, *rng.choice(PEOPLE))),
        ("Subject", header_text(rng, "inner " + sentence(rng, 2, 5))),
        ("Date", format_date(when - timedelta(days=1), 0)),
        ("Message-ID", f"<inner{serial}@example.com>"),
        *inner.headers,
    )
    kind: tuple[tuple[str, str | bytes], ...] = (("Content-Type", "message/rfc822"),)
    if rng.random() < 0.5:
        kind += (("Content-Disposition", 'attachment; filename="forwarded.eml"'),)
    return Part(kind, render(Part(headers, inner.body)))


def body_part(rng: random.Random, shape: str, when: datetime, serial: int) -> Part:
    text = paragraphs(rng)
    edge = f"=_b{serial}_{rng.randrange(10**6)}"
    plain = lambda: text_part(rng, text)  # noqa: E731
    rich = lambda: text_part(rng, html(text, rng), "html")  # noqa: E731
    match shape:
        case "html":
            return rich()
        case "alternative":
            return multipart("alternative", [plain(), rich()], edge)
        case "mixed":
            parts = [plain()] + [attachment(rng) for _ in range(rng.randint(1, 4))]
            return multipart("mixed", parts, edge)
        case "related":
            image = attachment(rng, "image.jpg", "image/jpeg")
            return multipart("related", [rich(), image], edge)
        case "deep":
            alternative = multipart("alternative", [plain(), rich()], edge + "a")
            related = multipart(
                "related", [alternative, attachment(rng, "photo.JPG", "image/png")], edge + "r"
            )
            return multipart("mixed", [related, attachment(rng)], edge)
        case "rfc822":
            return multipart("mixed", [plain(), nested(rng, when, serial)], edge)
        case "calendar":
            if rng.random() < 0.5:
                return multipart("alternative", [plain(), calendar(rng, when)], edge)
            return calendar(rng, when)
        case "signed":
            signature = Part(
                (("Content-Type", 'application/pgp-signature; name="signature.asc"'),),
                b"-----BEGIN PGP SIGNATURE-----\n\nbWFkZSB1cA==\n-----END PGP SIGNATURE-----\n",
            )
            params = '; micalg=pgp-sha256; protocol="application/pgp-signature"'
            return multipart("signed", [plain(), signature], edge, params)
        case "encrypted":
            version = Part((("Content-Type", "application/pgp-encrypted"),), b"Version: 1\n")
            data = Part(
                (("Content-Type", 'application/octet-stream; name="encrypted.asc"'),),
                b"-----BEGIN PGP MESSAGE-----\n\nbWFkZSB1cA==\n-----END PGP MESSAGE-----\n",
            )
            return multipart(
                "encrypted", [version, data], edge, '; protocol="application/pgp-encrypted"'
            )
        case "smime":
            kind = rng.choice(["signed-data", "enveloped-data"])
            content_type = f'application/pkcs7-mime; smime-type={kind}; name="smime.p7m"'
            headers = (("Content-Type", content_type), ("Content-Transfer-Encoding", "base64"))
            return Part(headers, b64(b"made up, not a real signature"))
        case _:
            return plain()


SHAPES = {
    "plain": 40,
    "html": 8,
    "alternative": 12,
    "mixed": 12,
    "related": 4,
    "deep": 4,
    "rfc822": 4,
    "calendar": 4,
    "signed": 3,
    "encrypted": 3,
    "smime": 1,
}


def extra_headers(rng: random.Random) -> list[tuple[str, str | bytes]]:
    headers: list[tuple[str, str | bytes]] = []
    if rng.random() < 0.18:
        list_id = rng.choice(LISTS)
        headers.append(("List-Id", rng.choice([f"<{list_id}>", f"Some list <{list_id}>", list_id])))
        if rng.random() < 0.6:
            headers.append(("List-Unsubscribe", f"<mailto:leave@{list_id}>"))
        if rng.random() < 0.6:
            headers.append(
                ("List-Post", rng.choice([f"<mailto:post@{list_id}>", "NO (read only)"]))
            )
    elif rng.random() < 0.05:
        headers.append(("List-Unsubscribe", "<https://shop.example.com/leave>"))
    if rng.random() < 0.05:
        name = rng.choice(["Sender", "Reply-To"])
        headers.append((name, address(rng, *rng.choice(PEOPLE))))
    if rng.random() < 0.2:
        headers.append(
            rng.choice(
                [
                    ("X-Priority", rng.choice(["1", "2", "3", "4", "5", "1 (Highest)"])),
                    ("Importance", rng.choice(["high", "Low", "normal"])),
                    ("Precedence", rng.choice(["bulk", "list", "junk", "first-class"])),
                    ("X-MSMail-Priority", rng.choice(["High", "Low"])),
                    ("Priority", rng.choice(["urgent", "non-urgent"])),
                ]
            )
        )
    if rng.random() < 0.15:
        name = rng.choice(["Keywords", "X-Keywords", "X-Label"])
        separator = rng.choice([", ", " ", ","])
        headers.append(
            (name, header_text(rng, separator.join(rng.sample(TAGS, rng.randint(1, 3)))))
        )
    if rng.random() < 0.05:
        headers.append(("X-Mailer", "made-up mailer 1.0"))
    return headers


def message_name(rng: random.Random, serial: int, when: int, flags: str, subdir: str) -> str:
    base = rng.choice(
        [
            f"{when}.{serial}.host",
            f"{when}.M{serial}P{rng.randrange(9999)}.host",
            f"{when}.R{serial}.host,U={serial}",
        ]
    )
    if subdir == "new" and not flags:
        return base
    return f"{base}:2,{flags}"


@dataclass(frozen=True)
class Spec:
    """One message to be filed: its content and where it goes."""

    data: bytes
    when: int
    maildir: str
    subdir: str
    flags: str


def file_of(rng: random.Random, serial: int, spec: Spec) -> File:
    name = message_name(rng, serial, spec.when, spec.flags, spec.subdir)
    path = "/".join(p for p in [spec.maildir, spec.subdir, name] if p)
    return File(path, spec.data, spec.when)


def timestamps(rng: random.Random, count: int) -> list[datetime]:
    """Distinct times, so that sorting by date has no accidental ties."""
    recent = count // 6
    spans = [(timedelta(days=21), recent), (timedelta(days=8 * 365), count - recent)]
    seen: set[datetime] = set()
    for span, wanted in spans:
        goal = len(seen) + wanted
        while len(seen) < goal:
            seen.add(CLOCK - timedelta(seconds=rng.randrange(3600, int(span.total_seconds()))))
    result = sorted(seen)
    rng.shuffle(result)
    return result


def random_specs(rng: random.Random, count: int) -> list[Spec]:
    specs: list[Spec] = []
    threads: list[list[str]] = []  # each is a chain of message ids
    subjects: list[str] = []
    times = sorted(timestamps(rng, count))
    for serial, when in enumerate(times):
        msgid = f"m{serial}.{rng.randrange(10**6)}@{rng.choice(['example.com', 'mail.example.org', 'host.local'])}"
        headers: list[tuple[str, str | bytes]] = []
        sender = rng.choice(PEOPLE)
        headers.append(("From", address(rng, *sender)))
        headers.append(("To", address_list(rng, rng.choice([1, 1, 1, 2, 3]))))
        if rng.random() < 0.3:
            headers.append(("Cc", address_list(rng, rng.randint(1, 3))))
        if rng.random() < 0.08:
            headers.append(("Bcc", address_list(rng, 1)))
        if threads and rng.random() < 0.4:
            index = rng.randrange(max(0, len(threads) - 25), len(threads))
            chain = list(threads[index])
            if rng.random() < 0.1:
                chain.append(f"missing{serial}@example.com")
            subject = "Re: " + subjects[index]
            refs = " ".join(f"<{m}>" for m in chain)
            how = rng.random()
            if how < 0.6:
                headers.append(("References", refs.replace(" ", "\n ")))
                headers.append(("In-Reply-To", f"<{chain[-1]}>"))
            elif how < 0.8:
                headers.append(("In-Reply-To", f"<{chain[-1]}>"))
            else:
                headers.append(("References", refs))
            if rng.random() < 0.6:
                threads[index] = [*chain, msgid]
            else:
                threads.append([*chain, msgid])
                subjects.append(subjects[index])
        else:
            subject = sentence(rng, 1, 7)
            if rng.random() < 0.08:
                subject = rng.choice(["Fwd: ", "RE: ", "[dev] "]) + subject
            threads.append([msgid])
            subjects.append(subject)
        headers.append(("Subject", header_text(rng, subject)))
        headers.append(("Date", format_date(when, rng.choice(DATE_ZONES))))
        headers.append(("Message-ID", f"<{msgid}>"))
        headers.extend(extra_headers(rng))
        headers.append(("MIME-Version", "1.0"))
        shape = rng.choices(list(SHAPES), weights=list(SHAPES.values()))[0]
        part = body_part(rng, shape, when, serial)
        data = render(Part((*headers, *part.headers), part.body))
        if rng.random() < 0.06:
            data = data.replace(b"\n", b"\r\n")

        maildir = rng.choice([*MAILDIRS, "inbox", "inbox", "inbox", ROOT_MAILDIR])
        # The first messages have every combination of flags, which those in new don't.
        subdir = "new" if serial >= len(ALL_FLAGS) and rng.random() < 0.12 else "cur"
        flags = (
            ""
            if subdir == "new"
            else (
                ALL_FLAGS[serial % len(ALL_FLAGS)]
                if serial < 2 * len(ALL_FLAGS)
                else rng.choice(["S", "S", "", "RS", "F", "FS", "T"])
            )
        )
        spec = Spec(data, int(when.timestamp()), maildir, subdir, flags)
        specs.append(spec)
        if rng.random() < 0.05:  # the same message in another folder
            specs.append(
                Spec(data, spec.when, rng.choice(MAILDIRS[:6]), "cur", rng.choice(["S", "", "FS"]))
            )
    return specs


def edge_messages(rng: random.Random) -> list[bytes]:
    """Messages that are malformed or unusual in one way each."""
    date = "Date: Tue, 03 Mar 2020 10:00:00 +0000"

    def msg(*lines: str | bytes, body: str | bytes = "edge body wombat\n") -> bytes:
        head = b"".join((x if isinstance(x, bytes) else x.encode()) + b"\n" for x in lines)
        return head + b"\n" + (body if isinstance(body, bytes) else body.encode())

    def at(minute: int) -> str:
        return f"Date: Tue, 03 Mar 2020 10:{minute:02d}:00 +0000"

    who = "From: Quinn Harper <quinn@example.com>"
    cases = [
        msg(
            who,
            "To: jimbo@example.org",
            "Subject: no date capybara",
            "Message-ID: <nodate@example.com>",
        ),
        msg(
            who,
            "Subject: bad date numbat",
            "Date: yesterday-ish",
            "Message-ID: <baddate@example.com>",
        ),
        msg(
            who,
            "Subject: odd date",
            "Date: 3 Mar 20 10:01 EST",
            "Message-ID: <olddate@example.com>",
        ),
        msg(
            who,
            "Subject: future bilby",
            "Date: Fri, 01 Jan 2100 00:00:00 +0000",
            "Message-ID: <future@example.com>",
        ),
        msg(
            who,
            "Subject: ancient",
            "Date: Thu, 01 Jan 1970 00:00:01 +0000",
            "Message-ID: <epoch@example.com>",
        ),
        msg(who, at(2), "Message-ID: <nosubject@example.com>"),
        msg(who, "Subject:", at(3), "Message-ID: <emptysubject@example.com>"),
        msg("Subject: nobody sent this", at(4), "Message-ID: <nofrom@example.com>"),
        msg(
            "From: ",
            "To: <>",
            "Subject: empty addresses",
            at(5),
            "Message-ID: <emptyfrom@example.com>",
        ),
        msg(
            "From: not an address", "Subject: bad from", at(6), "Message-ID: <badfrom@example.com>"
        ),
        msg(who, "Subject: no message id quartz", at(7)),
        msg(who, "Subject: bad message id", at(8), "Message-ID: no brackets or at"),
        msg(who, "Subject: empty message id", at(9), "Message-ID: <>"),
        msg(who, "Subject: no content type", at(10), "Message-ID: <noct@example.com>"),
        msg(
            who,
            "Subject: bad content type",
            at(11),
            "Message-ID: <badct@example.com>",
            "Content-Type: nonsense;;;=",
        ),
        msg(
            who,
            "Subject: no semicolon",
            at(45),
            "Message-ID: <semicolon@example.com>",
            "Content-Type: text/html charset=utf-8",
            body="<p>quokka <b>capybara</b></p>\n",
        ),
        msg(
            who,
            "Subject: broken multipart",
            at(12),
            "Message-ID: <broken@example.com>",
            'Content-Type: multipart/mixed; boundary="nowhere"',
            body="no boundary here marmalade\n",
        ),
        msg(
            who,
            "Subject: unterminated multipart",
            at(13),
            "Message-ID: <unterminated@example.com>",
            'Content-Type: multipart/mixed; boundary="x"',
            body="--x\nContent-Type: text/plain\n\nunterminated tundra\n",
        ),
        msg(
            who,
            "Reply-To: Answers <answers@example.com>, jimbo@example.org",
            "Subject: answer elsewhere",
            at(39),
            "Message-ID: <replyto@example.com>",
        ),
        msg(
            who,
            "Sender: me@example.com",
            "Subject: sent for somebody",
            at(40),
            "Message-ID: <sender@example.com>",
        ),
        msg(
            who,
            "Subject: brackets in brackets",
            at(41),
            "Message-ID: <nested@<host@example.com>>",
        ),
        msg(
            who,
            "Subject: Re: brackets in brackets",
            at(42),
            "Message-ID: <renested@example.com>",
            "In-Reply-To: <nested@<host@example.com>>",
        ),
        msg(
            who,
            "Subject: Re: an encoded reference",
            at(43),
            "Message-ID: <encodedref@example.com>",
            "References: =?utf-8?Q?<first=40example.com>_<gone@example.com>?=",
        ),
        msg(
            who,
            "Subject: an enclosed message that is encoded",
            at(44),
            "Message-ID: <enclosed@example.com>",
            'Content-Type: message/rfc822; name="sealed.eml"',
            "Content-Disposition: attachment",
            "Content-Transfer-Encoding: base64",
            body=b64(b"Subject: sealed\n\nsealed wombat\n"),
        ),
        msg(
            who,
            "Subject: group addresses",
            at(14),
            "Message-ID: <group@example.com>",
            "To: Team: Quinn <quinn@example.com>, jimbo@example.org;, undisclosed-recipients:;",
            'Cc: "Quoted \\"Nick\\" Name" <nick@example.com>, (only a comment), esther@example.com (Esther (nested) Q)',
        ),
        msg(
            who,
            "Subject: folded\n subject\n\twith several\n lines of pixel",
            at(15),
            "Message-ID: <folded@example.com>",
        ),
        msg(
            who,
            "Subject: long " + "harbour " * 200,
            at(16),
            "Message-ID: <long@example.com>",
            body="piano " * 3000 + "\n",
        ),
        msg(
            who,
            b"Subject: raw latin1 caf\xe9 \xfcber",
            at(17),
            "Message-ID: <rawlatin@example.com>",
            body=b"raw latin1 body cr\xe8me\n",
        ),
        msg(
            who,
            "Subject: nul bytes",
            at(18),
            "Message-ID: <nul@example.com>",
            body=b"before\x00after orchid\x00\n",
        ),
        msg(
            who,
            "Subject: header only, no body",
            at(19),
            "Message-ID: <nobody@example.com>",
            body="",
        ),
        msg(who, "Subject: =?utf-8?B?broken", at(20), "Message-ID: <badword@example.com>"),
        msg(
            who,
            "Subject: =?x-nope?Q?unknown_charset?= =?utf-8?Q?split_?= =?utf-8?Q?words?=",
            at(21),
            "Message-ID: <words@example.com>",
        ),
        msg(who, "Subject: tab\there  and   spaces  ", at(22), "Message-ID: <spaces@example.com>"),
        msg(
            who,
            'Subject: control \x01\x07 chars "quotes" <angles> & amp \\ back',
            at(23),
            "Message-ID: <ctrl@example.com>",
        ),
        msg(
            who,
            "Subject: thread loop a",
            at(24),
            "Message-ID: <loopa@example.com>",
            "References: <loopb@example.com>",
        ),
        msg(
            who,
            "Subject: thread loop b",
            at(25),
            "Message-ID: <loopb@example.com>",
            "References: <loopa@example.com>",
        ),
        msg(
            who,
            "Subject: self reference",
            at(26),
            "Message-ID: <self@example.com>",
            "In-Reply-To: <self@example.com>",
        ),
        msg(
            who,
            "Subject: Re: orphan",
            at(27),
            "Message-ID: <orphan1@example.com>",
            "References: <gone@example.com>",
        ),
        msg(
            who,
            "Subject: Re: orphan",
            at(28),
            "Message-ID: <orphan2@example.com>",
            "References: <gone@example.com>",
        ),
        msg(
            who,
            "Subject: two ids",
            at(29),
            "Message-ID: <first@example.com>",
            "Message-ID: <second@example.com>",
        ),
        msg(
            who,
            "subject: lower-case header names",
            at(30),
            "message-id: <lower@example.com>",
            "to: me@example.com",
        ),
        msg(
            "From nobody Tue Mar  3 10:00:00 2020",
            who,
            "Subject: mbox from line",
            at(31),
            "Message-ID: <mbox@example.com>",
        ),
        msg(
            who,
            "Subject: 会議の予算 Résumé NAÏVE 東京",
            at(32),
            "Message-ID: <mixedcjk@example.com>",
            "Content-Type: text/plain; charset=utf-8",
            body="Café 中文 Ångström WOMBAT 邮件 ภาษาไทย\n",
        ),
        msg(
            who,
            "Subject: punctuation phrase",
            at(33),
            "Message-ID: <punct@example.com>",
            body="xx, yy and a/b/c and key:value and end. don't 3.14 C++ foo-bar\n",
        ),
        msg(
            who,
            "Subject: uuencoded in body",
            at(34),
            "Message-ID: <uu@example.com>",
            body=b"see below\n" + uuencode(b"hidden wombat payload\n" * 5, "data.txt"),
        ),
        msg(
            "no colon on this line", "Subject: junk header", date, "Message-ID: <junk@example.com>"
        ),
        msg(
            who,
            "To: " + ", ".join(f"user{i}@example.com" for i in range(120)),
            "Subject: many recipients",
            at(35),
            "Message-ID: <many@example.com>",
        ),
        msg(who, "Subject: emoji 👍🦘 subject", at(36), "Message-ID: <emoji@example.com>"),
        msg(who, "Subject: very long id", at(37), f"Message-ID: <{'x' * 300}@example.com>"),
        msg(
            who,
            "Subject: long word",
            at(38),
            "Message-ID: <longword@example.com>",
            body="y" * 200 + " ledger\n",
        ),
    ]
    whole = [
        b"",
        b"\n",
        b"just some text with no headers at all, voyage\n",
        b"Subject: headers and nothing else\nMessage-ID: <headonly@example.com>",
        b"\x00\x01\x02\xff\xfe binary rubbish\n",
        cases[0].replace(b"nodate@", b"nodatecrlf@").replace(b"\n", b"\r\n"),
    ]
    rng.shuffle(cases)
    return cases + whole


def edge_specs(rng: random.Random) -> list[Spec]:
    base = int(datetime(2021, 6, 1, tzinfo=UTC).timestamp())
    specs = []
    for index, data in enumerate(edge_messages(rng)):
        maildir = rng.choice(["inbox", "archive/2024", "Sent Items", "Project Notes"])
        specs.append(Spec(data, base + index * 3600, maildir, "cur", rng.choice(["S", "", "F"])))
    return specs


def generate(seed: int = 1, count: int = 260) -> list[File]:
    rng = random.Random(seed)
    specs = random_specs(rng, count) + edge_specs(rng)
    files = [file_of(rng, serial, spec) for serial, spec in enumerate(specs)]
    return files


def write(root: Path, files: Sequence[File]) -> None:
    """Make the maildir tree under ``root``, which must not exist yet."""
    root.mkdir(parents=True)
    maildirs = {m for m in [*MAILDIRS, ROOT_MAILDIR]}
    for maildir in maildirs:
        for subdir in ["cur", "new", "tmp"]:
            (root / maildir / subdir).mkdir(parents=True, exist_ok=True)
    for file in files:
        path = root / file.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(file.data)
        os.utime(path, (file.mtime, file.mtime))
