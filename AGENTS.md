# postie

`postie` keeps an index of the mail in maildirs and searches it. It is written
in Cinch. Read [ARCHITECTURE.md](ARCHITECTURE.md) for how it works, and
[CINCH.md](CINCH.md) before writing any Cinch.

- A maildir is only ever read. The program never sends, moves or marks mail,
  holds no password and opens no connection.
- Nothing from real mail goes into the repository or a commit message: no names,
  addresses, subjects or message ids. Tests make up their own messages. Anything
  derived from real mail stays in `.work`.
- Don't open the source code of mu or neomutt. This project is under the MIT
  licence and theirs is the GPL.
- Run project commands with `mise exec --` or `mise run`: `check`, `lint`,
  `test`, and `build` for the optimised program. Before a commit that changes
  Cinch code, run `test:memory` too. `tools/module.sh check|test MODULE` covers
  one module in seconds.
- `postie help` is all that agents know of the program. If a command or a search
  word changes, change src/commands/help.cinch with it, and keep it short.
- Set `TMPDIR` to a folder inside `.work`, and run builds and long tests under
  `nice`.
- SQL goes in src/index/schema.sql and statements.sql, unless it depends on what
  somebody asks. `mise run sql` checks it and writes sql.json, which belongs in
  the same commit.
- Put C in native/ only for what Cinch can't reach.
- Commit small steps with `scope: description` subjects, only when the checks
  pass.
- To release, raise `version` in src/version.cinch, tag that commit with it, as
  in `v0.1.0`, and push the one tag. CI tests and publishes the programs.
