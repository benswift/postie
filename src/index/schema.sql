-- The tables of the index. ARCHITECTURE.md says how they work together. Raise `version` in
-- sql.cinch when they change.

-- What the index was made with, and how far it is: always one row. Every version of the program
-- has to be able to read it.
CREATE TABLE about (
  maildir TEXT NOT NULL,
  mine TEXT NOT NULL,           -- the owner's addresses, with commas between them
  complete INTEGER NOT NULL,    -- whether every file has been read once
  fetched INTEGER               -- when mail was last fetched, in seconds since 1970, if that's known
) STRICT;

-- The folders with messages in them
CREATE TABLE folder (
  id INTEGER PRIMARY KEY,
  path TEXT NOT NULL UNIQUE,    -- below the maildir, as in `work/Sent Items`
  kind INTEGER NOT NULL,        -- from `mail/mailbox`
  stamp TEXT NOT NULL           -- when its files last changed, as `index/scan` says it
) STRICT;

-- The files, each a copy of a message
CREATE TABLE place (
  id INTEGER PRIMARY KEY,       -- a hash of the folder and the name
  folder INTEGER NOT NULL,
  message INTEGER NOT NULL,     -- 0 for a file that isn't one
  name TEXT NOT NULL            -- in the folder, as in `cur/1712.5_1.host,U=7:2,FS`
) STRICT;
CREATE INDEX place_folder ON place (folder, message);
CREATE INDEX place_message ON place (message);

-- What searches need of a message
CREATE TABLE message (
  id INTEGER PRIMARY KEY,
  hash INTEGER NOT NULL,        -- what its ID stands for
  conversation INTEGER NOT NULL,
  date INTEGER NOT NULL,        -- in seconds since 1970
  flags INTEGER NOT NULL,       -- from `mail/flag`
  position INTEGER              -- a hash of its Thread-Index
) STRICT;
CREATE INDEX message_hash ON message (hash);
CREATE INDEX message_date ON message (date);
CREATE INDEX message_conversation ON message (conversation, date);

-- The rest of it
CREATE TABLE detail (
  message INTEGER PRIMARY KEY,
  digest INTEGER NOT NULL,      -- the same for copies of one message alone
  message_id TEXT,
  subject TEXT NOT NULL,
  files TEXT NOT NULL,          -- a line for each attachment
  names BLOB NOT NULL,          -- its rows in `name`
  pieces BLOB NOT NULL,         -- hashes of the pieces of what its sender wrote
  loose BLOB NOT NULL           -- and of what it quotes from messages that aren't here
) STRICT;

-- Every way in which somebody's name and address are written
CREATE TABLE person (
  id INTEGER PRIMARY KEY,
  address TEXT NOT NULL,        -- in lower case
  name TEXT NOT NULL,
  mine INTEGER NOT NULL,        -- whether the address is the owner's
  words TEXT NOT NULL,          -- both, without case and accents, and again without apostrophes
  UNIQUE (address, name)
) STRICT;

-- Who a message is from and to
CREATE TABLE party (
  message INTEGER NOT NULL,
  -- With IN, SQLite would make a temporary table for every row that's added
  role TEXT NOT NULL CHECK (role = 'from' OR role = 'to' OR role = 'cc' OR role = 'bcc'),
  place INTEGER NOT NULL,       -- among those in this role
  person INTEGER NOT NULL,
  PRIMARY KEY (message, role, place)
) STRICT, WITHOUT ROWID;
CREATE INDEX party_person ON party (person, role, message);

-- What links the messages of a conversation: hashes of Message-IDs and Thread-Indexes
CREATE TABLE name (hash INTEGER PRIMARY KEY, conversation INTEGER NOT NULL) STRICT;

-- The messages that the owner's messages answer, by hash or position
CREATE TABLE answer (
  parent INTEGER NOT NULL,
  message INTEGER NOT NULL,
  PRIMARY KEY (parent, message)
) STRICT, WITHOUT ROWID;
CREATE INDEX answer_message ON answer (message);

-- Conversations whose quotes have to be compared again: all of them, or those that a
-- message that's here now may make unnecessary
CREATE TABLE dirty (conversation INTEGER PRIMARY KEY, entirely INTEGER NOT NULL) STRICT;

-- The words of each message. `index/words` has made them, so only the space and the control
-- characters separate them here: all punctuation can be part of one.
CREATE VIRTUAL TABLE word USING fts5(
  subject, people, text, rest, file,
  content = '', contentless_delete = 1, tokenize = "ascii tokenchars '!""#$%&''()*+,-./:;<=>?@[\]^_`{|}~'");
-- Words to gather in memory, in bytes, before they are written
INSERT INTO word (word, rank) VALUES ('hashsize', 33554432);
