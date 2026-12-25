// Compiled SQL statements, kept with their connection so that each is compiled once.
//
// SQLite can list the statements of a connection, but that includes those that its
// full-text module made for itself, so the ones made here are kept in a list of their own.
#include "sqlite3.h"
#include <string.h>

enum { MOST = 128 };

static sqlite3_stmt *kept[MOST];
static int count;

// Finds a statement that isn't in use, or compiles it. The result is one of SQLite's.
int postie_prepare(sqlite3 *database, const char *sql, sqlite3_stmt **statement) {
    for (int i = 0; i < count; i++) {
        if (sqlite3_db_handle(kept[i]) == database && !sqlite3_stmt_busy(kept[i]) && strcmp(sqlite3_sql(kept[i]), sql) == 0) {
            *statement = kept[i];
            return SQLITE_OK;
        }
    }
    int code = sqlite3_prepare_v3(database, sql, -1, SQLITE_PREPARE_PERSISTENT, statement, NULL);
    if (code == SQLITE_OK && *statement != NULL && count < MOST) kept[count++] = *statement;
    return code;
}

// Gives a statement back.
void postie_release(sqlite3_stmt *statement) {
    for (int i = 0; i < count; i++) {
        if (kept[i] == statement) {
            sqlite3_reset(statement);
            sqlite3_clear_bindings(statement);
            return;
        }
    }
    sqlite3_finalize(statement);
}

int postie_close(sqlite3 *database) {
    int left = 0;
    for (int i = 0; i < count; i++) {
        if (sqlite3_db_handle(kept[i]) == database) sqlite3_finalize(kept[i]);
        else kept[left++] = kept[i];
    }
    count = left;
    return sqlite3_close(database);
}
