# postie

An index of the mail in maildirs, and a search engine for it, for AI agents and
for programs that show mail. It's written in [Cinch](https://cinch.systems/).

`postie` only reads. It can't send, move, mark or delete mail, and it never
opens a connection. Another program, such as `mbsync`, has to fetch the mail.

## Using it

Make the index once, with every address that's yours:

```sh
postie update --me=me@example.com,me@work.example.edu
```

That reads `~/Maildir`, or the folder that `--maildir` names. The index is
`~/.cache/postie/index.db`, or the file that `POSTIE_INDEX` names. After that,
each command takes in new mail before it answers.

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

- `postie find` lists messages, or conversations with `--threads`. The search
  words are Gmail's, such as `from:alice has:attachment newer_than:3w`. A search
  for words gives the best matches first, going by how rare the words are, how
  much of a message they make up and how old it is. `--newest` gives the newest
  first.
- `postie read` prints messages as text, without what they quote. `--thread`
  prints a whole conversation.
- `postie save` writes attachments to files, and never over one that's there.
- `postie path` prints the file of a message, for other programs.
- `postie people` lists names and addresses, those that you wrote to last first.
- `postie help` has the rest.

With `--json`, `find`, `read` and `people` print an object on each line. That of
a message has the full Message-ID, the conversation and the paths.

## Installing

The [releases](https://github.com/benswift/postie/releases) have the program for
Linux on x86-64 and for macOS on Apple silicon. [mise](https://mise.jdx.dev/)
can install it:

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

That puts `postie` in `~/.local/bin`. It needs no other files. `mise run setup`
fetches and builds the Cinch compiler, SQLite and
[cinch-sqlite](https://github.com/benswift/cinch-sqlite) under `.work`, which
takes about 1.5 GB. It doesn't need root.

[ARCHITECTURE.md](ARCHITECTURE.md) explains how it works, and
[CINCH.md](CINCH.md) has notes on the language and its compiler.

## Licence

[MIT](LICENSE). The tables in `src/index/unicode.cinch` are derived from the
[Unicode Character Database](https://www.unicode.org/ucd/), © Unicode, Inc.,
under the [Unicode License v3](https://www.unicode.org/license.txt).
