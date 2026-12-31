-- The statements that ask for something in the index or change it. The compiler makes a
-- typed value of each: see sql.cinch. query/search has those that depend on what's asked.

-- type: message.id MessageNumber
-- type: detail.message MessageNumber
-- type: place.message MessageNumber
-- type: party.message MessageNumber
-- type: answer.message MessageNumber
-- type: message.conversation ConversationNumber
-- type: name.conversation ConversationNumber
-- type: dirty.conversation ConversationNumber
-- type: folder.id FolderNumber
-- type: place.folder FolderNumber
-- type: person.id PersonNumber
-- type: party.person PersonNumber
-- type: message.hash Hash
-- type: detail.digest Hash
-- type: detail.names Hashes
-- type: message.position Hash
-- type: name.hash Hash
-- type: answer.parent Hash
-- enum: party.role Role
-- type: folder.kind Kind
-- type: message.flags Flags
-- type: person.mine Bool
-- type: dirty.entirely Bool
-- type: about.complete Bool

-- The index itself

-- An update that was stopped as it began leaves a file without tables.
-- name: count-tables
SELECT count(*) FROM sqlite_master;

-- The version of the tables, or 0 if nothing has set it
-- name: made-by
-- gives: version INTEGER
SELECT user_version AS version FROM pragma_user_version;

-- name: start
INSERT INTO about (maildir, mine, complete) VALUES (:maildir, :mine, 0);

-- name: about
SELECT maildir, mine, complete, fetched FROM about;

-- name: set-complete
UPDATE about SET complete = 1;

-- name: set-fetched
UPDATE about SET fetched = :fetched;

-- Put the words together, which makes searches quicker and the index smaller.
-- name: optimise-words
INSERT INTO word (word) VALUES ('optimize');

-- Adding
--
-- What runs for each message has to do without a statement journal. SQLite needs one for a
-- statement that can fail after it has changed something, such as an `INSERT … SELECT`, or an
-- `INSERT OR REPLACE` into a table with an index. Before each such statement, the full-text
-- table writes out the words that it has gathered in memory, and an update takes half as
-- long again.

-- name: add-folder
INSERT OR IGNORE INTO folder (path, kind, stamp) VALUES (:path, :kind, '');

-- name: folder-called
SELECT id FROM folder WHERE path = :path;

-- name: message-like
SELECT m.id FROM message m JOIN detail d ON d.message = m.id WHERE m.hash = :hash AND d.digest = :digest LIMIT 1;

-- name: next-message
-- gives: INTEGER AS MessageNumber
SELECT coalesce(max(id), 0) + 1 FROM message;

-- name: next-conversation
-- gives: INTEGER AS ConversationNumber
SELECT coalesce(max(conversation), 0) + 1 FROM message;

-- A file that isn't a message has the message 0.
-- name: add-place
INSERT OR IGNORE INTO place (id, folder, message, name) VALUES (:id, :folder, :message, :name);

-- name: add-message
INSERT INTO message (id, hash, conversation, date, flags, position) VALUES (:id, :hash, :conversation, :date, :flags, :position);

-- name: add-detail
INSERT INTO detail (message, digest, message_id, subject, files, names, pieces, loose)
VALUES (:message, :digest, :message_id, :subject, :files, :names, :pieces, :loose);

-- name: add-words
-- takes: message MessageNumber, subject UTF8, people UTF8, text UTF8, rest UTF8, file UTF8
INSERT INTO word (rowid, subject, people, text, rest, file) VALUES (:message, :subject, :people, :text, :rest, :file);

-- name: add-party
INSERT INTO party (message, role, place, person) VALUES (:message, :role, :place, :person);

-- name: add-answer
INSERT OR IGNORE INTO answer (parent, message) VALUES (:parent, :message);

-- name: person-called
SELECT id FROM person WHERE address = :address AND name = :name;

-- name: add-person
INSERT INTO person (address, name, mine, words) VALUES (:address, :name, :mine, :words);

-- Copies of a message

-- name: facts
SELECT d.names, m.position, m.conversation, m.date, m.flags FROM message m JOIN detail d ON d.message = m.id WHERE m.id = :id;

-- name: answers-of
SELECT parent FROM answer WHERE message = :message ORDER BY parent;

-- name: set-names
UPDATE detail SET names = :names WHERE message = :message;

-- name: set-message
UPDATE message SET date = :date, position = :position, flags = :flags WHERE id = :id;

-- name: copies
SELECT p.id, p.name, p.folder, f.path, f.kind FROM place p JOIN folder f ON f.id = p.folder WHERE p.message = :message ORDER BY f.kind, f.path, p.name;

-- Of the flags in `among`, a message then has those that are in `added` too.
-- name: set-flags
-- takes: among Flags, added Flags
UPDATE message SET flags = (flags & ~:among) | :added WHERE id = :id;

-- Conversations

-- name: conversation-named
SELECT conversation FROM name WHERE hash = :hash;

-- name: add-name
INSERT OR REPLACE INTO name (hash, conversation) VALUES (:hash, :conversation);

-- In the order in which their quotes are compared
-- name: members
-- row: member
SELECT m.id, m.date, m.hash, d.digest, m.flags, d.pieces, d.loose FROM message m JOIN detail d ON d.message = m.id WHERE m.conversation = :conversation ORDER BY m.date, m.hash, d.digest;

-- name: names-in
SELECT m.id, d.names FROM message m JOIN detail d ON d.message = m.id WHERE m.conversation = :conversation ORDER BY m.id;

-- name: join-conversations
UPDATE message SET conversation = :into WHERE conversation = :other;

-- name: set-conversation
UPDATE message SET conversation = :conversation WHERE id = :id;

-- name: soil
INSERT INTO dirty (conversation, entirely) VALUES (:conversation, :entirely) ON CONFLICT DO UPDATE SET entirely = max(entirely, excluded.entirely);

-- name: how-dirty
SELECT entirely FROM dirty WHERE conversation = :conversation;

-- name: dirty
SELECT conversation, entirely FROM dirty;

-- name: clean
DELETE FROM dirty WHERE conversation = :conversation;

-- name: set-loose
UPDATE detail SET loose = :loose WHERE message = :message;

-- Moving and removing

-- name: message-at
SELECT message FROM place WHERE id = :id;

-- name: remove-place
DELETE FROM place WHERE id = :id;

-- name: mixed-at
-- takes: mixed Flags
SELECT p.message FROM place p JOIN message m ON m.id = p.message WHERE p.id = :id AND m.flags & :mixed <> 0;

-- name: count-places
SELECT count(*) FROM place WHERE message = :message;

-- name: remove-name
DELETE FROM name WHERE hash = :hash;

-- name: remove-parties
DELETE FROM party WHERE message = :message;

-- name: remove-answers
DELETE FROM answer WHERE message = :message;

-- name: remove-words
-- takes: message MessageNumber
DELETE FROM word WHERE rowid = :message;

-- name: remove-detail
DELETE FROM detail WHERE message = :message;

-- name: remove-message
DELETE FROM message WHERE id = :id;

-- Updates

-- name: stamps
SELECT path, stamp FROM folder;

-- name: set-stamp
UPDATE folder SET stamp = :stamp WHERE id = :id;

-- name: remove-empty-folders
DELETE FROM folder WHERE stamp IN ('- -', '') AND id NOT IN (SELECT folder FROM place);

-- name: places-in
SELECT id FROM place WHERE folder = :folder;

-- name: name-at
SELECT name FROM place WHERE id = :id;

-- What commands show

-- name: summary
-- gives: thread Hash
SELECT m.hash, m.conversation, m.date, m.flags, d.message_id, d.subject, d.files,
  (SELECT hash FROM message WHERE conversation = m.conversation ORDER BY date, id LIMIT 1) AS thread
FROM message m JOIN detail d ON d.message = m.id WHERE m.id = :id;

-- name: people
SELECT y.role, q.address, q.name, q.mine FROM party y JOIN person q ON q.id = y.person WHERE y.message = :message ORDER BY y.role, y.place;

-- The hashes on either side of a message's own
-- name: neighbours
SELECT (SELECT max(hash) FROM message WHERE hash < :hash) AS before, (SELECT min(hash) FROM message WHERE hash > :hash) AS after;

-- name: messages-between
SELECT id, hash FROM message WHERE hash BETWEEN :low AND :high ORDER BY date DESC LIMIT 1000;

-- name: messages-with
SELECT id FROM message WHERE hash = :hash ORDER BY date DESC;

-- name: conversation-of
SELECT conversation FROM message WHERE id = :id;

-- name: conversation-members
SELECT id, flags FROM message WHERE conversation = :conversation ORDER BY date, id;

-- name: folders
-- row: mailbox
SELECT id, path, kind FROM folder ORDER BY path;

-- Searches

-- name: count-matches
SELECT count(*) FROM (SELECT 1 FROM word WHERE word MATCH :expression LIMIT 50000);

-- name: count-messages-of
SELECT count(DISTINCT message) FROM party WHERE person = :person;
