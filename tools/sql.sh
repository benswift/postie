#!/bin/sh
# Check the tables and statements of the index with SQLite, and write src/index/sql.json,
# which tells the compiler their types. With --check, only say whether that's up to date.
set -eu
cd "$(dirname "$0")/../src/index"

exec ../../.work/cinch-sqlite/cinch-sqlite sql.json --schema schema.sql --statements statements.sql "$@"
