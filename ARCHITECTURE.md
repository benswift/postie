# Architecture

`postie` is one program without a server. Each command opens the index, takes in
what changed in the maildir, answers and ends.

| Directory    | Holds                                                                                           |
| ------------ | ----------------------------------------------------------------------------------------------- |
| src/*.cinch  | the program's entry, options, and helpers for files, text and time                              |
| src/mail     | one message: names of files, headers, addresses, dates, MIME, HTML to text, quotes, invitations |
| src/index    | the database: words, tables, what an update does                                                |
| src/query    | search words, from text to SQL                                                                  |
| src/commands | one module for each command, and what they share                                                |
| src/tests    | Cinch tests, one module for each module they test                                               |
| native       | C for what Cinch can't reach                                                                    |
| tests        | Python tests that run the built program on made-up mail                                         |
| tools        | scripts for building and checking                                                               |

`mail` knows nothing of `index`, and `index` nothing of `query` or `commands`.
Each module starts with a comment that says what it does.

Nothing changes a maildir. A function that makes, renames or removes a file, or
opens the index to change it, takes a path of the type `Own`
(`src/files.cinch`). Only two places claim one: `src/commands/session.cinch` for
the index, and `src/commands/save.cinch` for the folder that `postie save` is
given, which can't be in the maildir.

## The index

The index is an SQLite database with a full-text table. `src/index/schema.sql`
has the tables, with a comment on each column that needs one. It can always be
made again from the maildir, so commits don't wait for the disk. Raise `version`
in `src/index/sql.cinch` when the tables change, or what is stored of a message.
`postie update` then makes a new index with the maildir and the addresses that
the old one has in its table `about`. If that table changes too, people have to
give them again.

- `message` has a row for each message, and `place` one for each file. Files are
  copies of one message if they have the same Message-ID and the same `digest`,
  which covers the headers that matter, the text and the attachments' names. Two
  different messages with one Message-ID both stay.
- An ID that people write is the start of a hash of the Message-ID, or of the
  whole file if there is none (`src/index/ident.cinch`).
- `person` has every way in which a name and an address are written, and `party`
  says who is in the From, To, Cc and Bcc of a message, in order. A name is
  looked for in `person`, which is small, so any part of a name can match.
- `word` is the full-text table. It keeps no text (`content = ''`), so `find`
  and `read` get what they show from the files.
- `word` splits its text at spaces alone. `src/index/words.cinch` decides what a
  word is, for messages and for queries.

The program uses SQLite through
[cinch-sqlite](https://github.com/benswift/cinch-sqlite), whose tool checks
`src/index/statements.sql` against the tables before the program is built.
`mise run sql` writes what it finds to `sql.json`, and the compiler gives each
statement its types from that. The `-- type:` lines at the top of the statements
name the columns that have a type of the program, such as the kind of a folder,
the number of a message (`src/index/number.cinch`) and the hash that an ID
stands for (`src/index/ident.cinch`). Only the statements that depend on a
question are put together at run time, in `src/query/search.cinch`, from pieces
of SQL that have their values with them (`src/query/fragment.cinch`). They share
one condition with `src/index/lookup.cinch`.

## Updating

`src/index/update.cinch` compares names of files, never their contents.

1. Find the folders, and compare the stamp of each, which is the times of its
   `cur` and `new`, with the last one. If all are the same, that's all.
2. In a changed folder, compare the hashes of its files' names with those in
   `place`.
3. Rename the files that only have new flags.
4. Read new files, in the order of their dates, 4,000 in a transaction.
5. Remove files that are gone, and messages without any file. A message that
   moved has its new file by then, so it stays.
6. Compare quotes again where that's needed.
7. Save the folders' stamps.

An update that's cut short keeps the transactions that it finished, and the next
one finds the same folders changed. A folder that changed less than two seconds
ago gets no stamp, since it could change again within the resolution of its
times.

A lock beside the index (`index.db.lock`) keeps two updates apart.
`postie update` waits for it. The other commands don't, and answer from the
index as it is. They also leave more than 3,000 new files to `postie update`,
and say so. A new index is made in `index.db.new` and then takes the place of
the old one.

The output ends with `as of` and the time when mail was last fetched. That's the
time of the folder that changed last, because mbsync replaces a file in a folder
each time that it has looked for its mail.

An index that was updated has the same messages, words and conversations as one
that's made afresh, whatever order the mail came in. `tests/test_same.py` checks
that.

## Conversations

Every message has names: the hashes of its Message-ID, of those in References
and In-Reply-To, and of the first 22 bytes of its Thread-Index. `name` says
which conversation each belongs to. A new message joins the conversation that
knows one of its names. If several do, they become one. When a message goes, its
conversation is divided again by the names that are left. Its own name stays if
an answer has it, so `thread:` still finds the answer.

`answer` has the messages that the owner's messages answer, by Message-ID or by
position in the Thread-Index. `is:answered` looks there, so it knows about
answers from any account and any mail program, besides the maildir's own flag.

## What a sender wrote

`src/mail/line.cinch` turns plain text and HTML into lines, each with the depth
of the quotes around it. `src/mail/quote.cinch` divides them into what the
sender wrote, signatures and quotes. It goes by `>`, blockquotes, "On … wrote:"
and blocks of From, Sent, To and Subject. When in doubt, a line is the sender's
own. In a message that passes another one on, all of it is.

A message's own words go in the column `text`, and signatures in `rest`. Quotes
go in `rest` too, but only what no message of the conversation says itself and
no earlier one quotes. The line that says who wrote a quote is left out if
another message has all of it. To compare them, `src/index/piece.cinch` cuts
texts into pieces of a few words, at words whose hash says so, which gives the
same pieces wherever a text is quoted. `detail.pieces` has the hashes of a
message's own, and `detail.loose` those of its quotes that no other message has.

What the others say changes when messages come, go or join. Those conversations
are noted in `dirty`, and at the end of an update the messages whose quotes are
affected are read again.

## Queries

- `src/query/token.cinch` splits the text of a query into words, fields, phrases
  and brackets.
- `src/query/field.cinch` says what each field means. It also knows the forms of
  other programs, such as `date:3w..`, to suggest the right one.
- `src/query/parse.cinch` makes a `Search` (`src/query/tree.cinch`) of them, or
  says what's wrong. `OR` binds tighter than a space.
- `src/query/search.cinch` turns that into SQL. Parts that only ask for words
  become one full-text expression, and the others conditions on `message`. It
  checks people and places with a list of all their messages. If the dates in a
  query leave few messages, it looks up the people and places of each instead.

Quotes aren't indexed twice, so an answer lacks the words of the message that it
quotes. The words of a query can therefore be in earlier messages of a
conversation. If none of its messages meets the query by itself, the result is
the first that meets everything else after the words were said, provided that no
word that the query excludes was said by then. `from:alice lantern` finds
Alice's answer to a question about lanterns that way. The output marks such a
message, because it doesn't have the words itself. The rule holds for words that
can be anywhere, at the top level of a query.

If a query has words that can be anywhere, the messages that have them all are
ranked by the `bm25` of SQLite's full-text search, which goes by how rare the
words are and how much of a message they make up. That's multiplied by a number
for the message's age: 3 for one from today, 2 for one from 90 days ago, and
close to 1 after some years. The messages whose words were said earlier in the
conversation come after those. A conversation has the place of its best message.
Other queries give the newest first, as do `--newest` and `read`.

A message can have copies in several folders. The places in a query are about one
of them, so `account:work in:inbox` finds what's in the inbox of that account.

Trash and spam are left out unless the query names them, and counted. A message
that also has a copy elsewhere isn't hidden.

## Commands

`src/commands/session.cinch` opens the index and brings it up to date. A command
prints everything that a reader has to know on standard output, errors too, and
ends with status 1 after an error. `path` is the exception, because its output
goes into other commands: its errors go to standard error.

Text from mail passes through `src/visible.cinch`, which takes out control
characters and those that turn text around. `read` says how many lines of text
follow, so that a message can't pass its text off as the program's.

`src/commands/instead.cinch` writes a command that should be run in place of a
wrong one, quoted for a shell.

## Tests

- `src/tests` tests modules with values made by hand. `src/tests/laws.cinch` has
  many made up by the library, and checks what holds for any of them, such as
  that text written by the rules of mail is read back.
- `tests/world.py` makes a maildir and runs the built program on it.
  `tests/corpus.py` has messages of many kinds.
- `tests/test_same.py`, `tests/test_sets.py` and some others test by property,
  with Hypothesis: an index after any changes is the same as a new one,
  conversations don't depend on the order of messages, a query finds what a
  simple model of it finds, and no text is lost between a message's own words
  and its quotes. `--hypothesis-profile=long` tries 3,000 examples of each.
- `mise run test:memory` runs all of them with freed memory overwritten, which
  finds faults of the compiler that nothing else shows.
