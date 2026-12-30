# postie

A read-only maildir indexer and search CLI for AI agents and mail clients,
written in [Cinch](https://cinch.systems/).

`postie` can't send, move, mark or delete mail, and never opens a network
connection. Use another tool, such as `mbsync`, to fetch your mail.

## Usage

Build the initial index with all of your email addresses:

```sh
postie update --me=me@example.com,me@work.example.edu
```

By default, `postie update` reads `~/Maildir` (or `--maildir`) and writes the
index to `~/.cache/postie/index.db` (or `POSTIE_INDEX`). Every later command
indexes new mail before it runs.

```console
$ postie find with:alice before:2026-11-22
9svexc  2026-11-21 08:00  Alice Baker  Re: Budget  [home/INBOX; unread]
2mcbmg  2026-11-20 10:00  you to Alice Baker  Budget  [work/Sent Items; 1 file]
8c5wa3  2026-11-02 10:00  you to Alice Baker  Re: Garden party  [home/Sent]
3kja35  2026-11-02 09:00  Alice Baker  Garden party  [home/INBOX; answered]
4 messages, newest first; as of 22:59

$ postie read 8c5wa3
8c5wa3  [home/Sent]
From: Alex Example <me@example.com>
To: Alice Baker <alice@example.org>
Date: Mon 2026-11-02 10:00
Subject: Re: Garden party
Message-ID: <yes@mail.example>
1 line of text:
Yes, a big one.
(2 quoted lines left out: --quotes)
```

- `postie find` lists matching messages, or threads with `--threads`. Queries
  use Gmail-style syntax such as `from:alice has:attachment newer_than:3w`.
  Full-text queries rank results by BM25 relevance weighted by recency;
  `--newest` sorts newest first.
- `postie read` prints messages as plain text, without the text that they quote;
  `--thread` prints the full thread.
- `postie save` extracts attachments to disk without overwriting existing files.
- `postie path` prints the file path of a message for other programs.
- `postie people` lists names and addresses, ordered by who you emailed most
  recently.
- `postie help` prints the full reference for commands, flags and query syntax.

Pass `--json` to `find`, `read` or `people` for newline-delimited JSON (one
object per line). Message objects include the full Message-ID, thread ID and
file paths.

## Installing

Download [prebuilt binaries](https://github.com/benswift/postie/releases) for
Linux (x86-64) and macOS (Apple silicon), or install `postie` with
[mise](https://mise.jdx.dev/):

```sh
mise use -g github:benswift/postie
```

## Building

```sh
mise trust
mise install
mise run setup
mise run install
```

`mise run install` builds and installs `postie` into `~/.local/bin` as a
standalone binary. `mise run setup` fetches and builds the Cinch compiler,
SQLite and [cinch-sqlite](https://github.com/benswift/cinch-sqlite) under
`.work`, without root. That takes over 1 GB.

Read about [how `postie` works](ARCHITECTURE.md) and the
[notes on Cinch and its compiler](CINCH.md).

## Licence

[MIT](LICENSE). The tables in `src/index/unicode.cinch` are derived from the
[Unicode Character Database](https://www.unicode.org/ucd/), © Unicode, Inc.,
under the [Unicode License v3](https://www.unicode.org/license.txt).
