# Cinch field notes

These cover the compiler revision in tools/cinch-revision, built from its Rust
seed. Try a small program before relying on any of this with another revision.

## Where to look

- `.work/cinch/design/coding-style.md` is upstream's style guide. Where our code
  differs from it, change our code.
- `.work/cinch/packages/stdlib` is the library. Search it before writing a
  helper:
  `grep -rnE '^[a-z0-9!-]+:' .work/cinch/packages/stdlib/text/scan.cinch` lists
  a module's functions with their types.
- `.work/cinch/reference` is the language reference. Chapters 3, 6, 7, 9, 10 and
  15 matter most here. It marks what is planned but missing as "Coming soon".

## Style

- Parse input into a type once and pass that type on. Give a value with rules
  its own type, with a constructor that stays private to the module that checks
  the rules. The seed has no `newtype`.
- Name things for what they are and import modules qualified, as in
  `import index/store as store`. Don't put the type's name in a function's name.
- List every constructor of a closed type in a `case`. The compiler then names
  the places to change when someone adds one.
- Return a `Result` with the module's own error type from anything that changes
  something and can fail. Keep `[IO]` in thin outer functions and logic in pure
  ones.
- Give something that must be closed exactly once a linear type (`data %1`), as
  `Converter` in src/mail/charset.cinch does.
- Use `<-?` to leave a `do` block early on `None` or `Err`. It works for
  `Option`, `Result` and either of them under `[IO]`.
- Start a module with a comment that says what it holds, then the imports, then
  an explicit export list. Comments say what the reader can't see in the code.
- Build long strings and buffers with a builder (`data/string` `Builder`,
  `data/bytes-builder`), never with repeated `<>`.

## Syntax that surprises

- `data`, `proof`, `handle`, `handler`, `resume`, `return`, `signature`,
  `component`, `module`, `own`, `where`, `with`, `meta`, `spec`, `forget` and
  `of` are keywords. The error often names the next token: `let handle = …`
  gives "expected a local declaration, found Handle". A top-level function can't
  be called `snapshot`.
- `Name`, `Query`, `Secret`, `Code`, `Unit` and `Task` are taken. Exporting your
  own `Query` reports that it isn't in scope. A type of your own called `Option`
  hides the library's. A `type` alias doesn't: one called `Map` or `Table` still
  means the library's type, even where nothing imports that.
- In a `do` block, indent `else` further than its `if`, or it starts a new
  statement and gives "expected `else`, found Semicolon".
- A `let` in a `do` block must be pure. A type goes on a line of its own above
  the binding. Bind an effectful block with `name <- (do …)`.
- `let` and `where` are strict: what they bind is computed even if no branch
  uses it.
- `<-?` needs a pattern that always matches. It also has to know the type, so a
  local function can't use it on its argument: "cannot infer whether `<-?` binds
  `Result` or `Option`". Write a function with a signature.
- In a pure `do` block for an `Option` or `Result`, every bind is `<-?` and the
  last line is itself an `Option` or `Result`. A plain `<-` there gives a
  confusing type mismatch.
- `where` can't start at the same column as the alternatives of a `case`:
  "expected a pattern, found Where". Indent the alternatives further. It can't
  follow a `do` block either. Write a function beside it.
- Change some fields of a record with `{ ..base, field = value }`.
- `(..)` is valid in an export list only. An import list names each constructor
  and can't be empty.
- `import one` brings the names of `one` in with and without the prefix `one/`,
  and `import one as one` only with it. Two imports of the first kind that share
  a name are an error, even if you only write `one/name`. A definition of your
  own hides an imported name without a warning.
- Two definitions of one name in a module are reported as an "unreachable
  clause".
- Build a record inside a constructor with its type name, as in
  `Err (Error { code = 1 })`. A lambda that returns a record update needs the
  name too: "anonymous record needs an expected record type". A record update as
  an argument needs brackets: `Ok ({ ..x, a = b })`.
- String escapes are `\n`, `\r`, `\t`, `\\`, `\"`, `\'` and `\u{…}`.
- Character literals work in expressions and not in patterns. String literals
  work in both, so `case pack [letter] of "a" -> …` is a way out.
- A local function in a `let` takes variables and wildcards only: "expected `;`
  or `}` in the local block, found Equals". Take a pair apart in a lambda,
  `\(one, other) -> …`, or in a `let` of its own.
- `f True { ..x, a = b }` is read as an update of `True`. Write
  `f True ({ ..x, a = b })`.
- `data T = T String` begins a record. Give a type with one constructor a line
  that starts with `|`.
- There are no infix operators in backticks and no `compare`.
- Use `Cons x xs` for a list of refined or linear values. `x : xs` checks too
  early.
- `F32`, `I64` and the other fixed-width types have no `+`. Use
  `wrapping-add-i64` and its relatives. Comparison operators do work on them.
- `<>` needs `algebra/semigroup`. `string/concat-all` and `string/join` cover
  most uses.
- A local module named like a library root (`text`, `data`, `effect`, `store`,
  `net`, `image`, `stream`, `engine`, `meta`, `prim`, `crypto`) hides the
  library's modules. A folder with such a name doesn't.

## Types and evidence

- "type mismatch: expected X, got Y" has the types the wrong way round. X is the
  type of the code and Y is the type that its place needs.
- `deriving` covers `Eq`, `Show`, `ToJSON` and `FromJSON`. The library has no
  `Show` for lists, options, results, pairs or `Unit`. Import `shows` for those.
- `deriving (Eq)` fails for a type that contains a list of itself, because the
  compiler can't prove that comparing it ends. Tests compare what such values
  print.
- Export a record as `Type (..)`, or other modules can't build one or read its
  fields. An update needs the type's name in scope too, or the "record
  constructor is not visible".
- A record can hold a borrow if its region is a parameter with its kind, as in
  `data Session (r: Region) = { database: Ref r Index }`. Without the kind,
  "regions do not match" where a function that takes the borrow builds the
  record. Functions can take a `Session r` without a `forall`.
- `Ordering` has no `Eq`, and `Ord` can't be derived. `list/sort-by` is stable
  and takes a function like `order` in src/lists.cinch. `<>` combines orderings.
- `list/length` returns `Int`, `list/length-nat` returns `Nat`,
  `scan/string-index-of` returns `U64` and `string/compare` returns `I64`. Sort
  strings with `list/sort`.
- Subtraction on `Nat` needs a fact that the result isn't negative. An `if` or a
  guard supplies one. A guard on a record's field isn't remembered, so bind the
  field with `let` first, or use `nat/saturating-sub`.
- Indexing `Bytes` needs a bounds fact.
  `if 0 <= at && at < bytes/len-i64 text then bytes/get-u8-at text at else …`
  supplies it.
- `map`, `filter`, `any`, `traverse` (from `category/traversable`),
  `option/maybe` and the folds take pure functions. With an effectful one the
  compiler reports "effect rows do not match". Use `each` and its relatives from
  src/lists.cinch, a `case`, or a short recursive function.
- Where an `[IO]` function is expected, a pure lambda is accepted. A pure
  function by its name or with some of its arguments isn't.
- A function with effects that returns a function needs brackets:
  `A -> [IO] (B -> C)`. Without them, "effect rows do not match" or, at a call
  that comes first in the file, "multiplicity mismatch: %aff vs %many".
- `list/foldl` can't carry a linear value. Write a loop.
- A linear value can't be borrowed inside a lambda. Pass it to a named function
  as a `Ref`. A record can't hold borrows from different regions either.
- To drop a `Result` on purpose, use `ignore`.
- A callback that borrows its argument, such as `a -> Ref Row -> [IO] a`, needs
  `borrow` at the call: `combine so-far (borrow row)`. A function in a `let`
  can't be one, because its argument is taken for a plain `Row`. Use a lambda or
  a function with a signature.
- A value can't be consumed while something made from a borrow of it is live.
  Copy the machine word out first with `copyOut`.
- `Bytes` is mutable. A type that depends on its contents copies them on the way
  in and out.

## Termination

Functions have to end, and the compiler proves it. That matters here, because
mail comes from strangers and none of it should be able to hang the indexer.
Keep `#[diverges]` for loops that wait on something outside the program, such as
the next row. The checker accepts:

- recursion on part of an argument, directly or through `map`, `foldl`,
  `concat-map` and their relatives. It can't see that the remainder from `break`
  is shorter, so match on the list. Two functions can call each other, one for a
  tree and one for the list of its branches.
- an offset that counts up under a guard:
  `if at < bytes/len text then go text (at + 1) else …`. On `Nat` any step
  works. On `I64` only a step of one through `wrapping-add-i64` or
  `wrapping-sub-i64` does, because machine words can wrap.
- an offset from a function whose result type says how far it moved, as in
  `{ stop: Nat | at <= stop }`. src/cursor.cinch has those functions. The runs
  inside them are loops on machine words. The offset can also stand in a tuple
  or an `Option`, if a `case` takes that apart.
- `#[decreases(measure)]` for anything else.

```cinch
words: Bytes -> Nat -> List String -> List String
words text at found =
  if at < bytes/len text then
      let end = cursor/run is-letter text (at + 1)
      in words text end (cursor/text text at end : found)
    else list/reverse found
```

The seed only sees the progress if the result of such a call has a `let` of its
own, and if each argument is a name or a number. A lambda, a character, a field,
a call and a name with a prefix all hide it, so bind those first too. Stage 3
mixes up two results whose types have the same name for them, so the functions
in src/cursor.cinch each have their own.

Put a search in the branch that needs it. In a `let` in front of the `if`, it
goes through the rest of the message each time, because `let` is strict.

A comparison of two `Nat`s costs about 50 instructions, because the instance
method isn't inlined, and an addition about half that. In a loop that takes one
byte at a time, use `I64` offsets that step by one.

## Tasks

`spawn` and the functions in `effect/concurrent` run on several cores, but only
take code that is proved to end. `list/sort-by`, `string-split-on`,
`string-strip`, `string` keys in a `hash-map`, `sha256/sum`,
`bytes/find-byte-from` and `fs/read` are all marked `#[diverges]` in the
library, so nothing that parses mail can run in a task.

## Memory

`cinch check` can't find these faults of the compiler, and a program can seem to
work in spite of them. With `CINCH_RC_DEBUG=1`, a program that uses freed memory
ends with status 71.

- A type whose constructors all lack fields is a bare number at run time. The
  program can use that number as a pointer and crash with SIGSEGV when one
  `case` matches on a value that another `case` chose, and a branch of that
  other `case` isn't simply a constructor but an `if`, a call or a third `case`.
  Choose such a value in a function of its own with `#[inline(never)]`. `Bool`
  is safe, and so is a type where any constructor has a field.
- A function that a record holds can end up as something else. One of the
  optimiser's passes changes how such functions are stored, and misses a lambda
  that captures the record, only takes it apart and calls the function. The
  program then reads a wrong address or gives a wrong answer. The memory tests
  don't find this. `--no-specialise-arguments`, which tools/cinch.sh always
  passes, turns the pass off. That makes searches 5 to 20 per cent slower.
- An optimised build with the library's finished object can free a top-level
  constant too early. `bytes/match-range` does it when the constant reaches it
  as an argument. Building with `CINCH_BASE_ARTIFACT=0`, as tools/build.sh does,
  avoids it.
- With `CINCH_BASE_ARTIFACT=0`, a program can crash with SIGSEGV when it updates
  a record that was made of constants alone, as in a loop that starts from
  `Stats { low = 0, high = 0 }`. Make that record in a function with
  `#[inline(never)]` that takes one of the fields, like `nothing` in
  src/mail/quote.cinch. A quick build doesn't show this, because it links the
  finished library.
- With `CINCH_BASE_ARTIFACT=0`, `cinch build` can stop with "ownership verifier
  rejected …, which is not alive here". Passing on a constructor written in
  place set it off, as in `pressed == Typed '?'`. Give the constant a name.

## Speed

`valgrind --tool=callgrind` works on an optimised program, and names the Cinch
functions. In text that is read one byte at a time, these made the difference:

- A search that a `let` binds runs for each byte, even if one byte in a thousand
  needs its result. Put it in the branch that uses it.
- A constant without arguments is computed again at each use. Write a short
  table out as comparisons. Lay a long one out as text, because a string literal
  is static. src/index/words.cinch reads 130 kB in place with
  `string/get-u8-at`.
- LLVM inlines a function that has one caller, however long it is. Put
  `#[inline(never)]` on the rare branch of a loop, or every step pays for it.
- `option/from` isn't inlined, so its `Option` goes on the heap. Use a `case`
  where that runs for every word.
- In `store-le64-at slots (slot-for slots last n) (key n)`, the seed makes a
  closure call for each argument if `key` stands further down in the file. Give
  the offset a name in a `let` first.
- `find-nibble-set-from` in `data/bytes/search` looks at sixteen bytes at once
  for any of a set of bytes. Its two tables can be written as `U128` literals.
  `beyond-ascii` in src/cursor.cinch is an example.
- Functions that take a `Bytes` and return part of it copy that part. Pass the
  whole and two offsets.

## Library

- `list/sum` takes the zero first and needs `Add`, which `I64` lacks.
  `path/join a b` joins even if `b` is absolute, and `max`, `min`, `drop-while`,
  `take-while`, `option/and-then`, `string/split-on` and `bytes/is-empty` don't
  exist. `list/span` and `option/maybe None` do for two of them.
- `string/slice text from to` takes the place where the slice ends, not its
  length.
- `data/list` does have `find-map`, `filter-map`, `partition`, `span`, `break`,
  `split-at`, `indexed`, `map-accum`, `intersperse`, `count`, `delete-at` and
  `foldl-monadic`, which stops at the first error.
- `scan/string-split-on` drops every empty piece at the end. `split` in
  src/strings.cinch keeps them.
- Places in a `Vector` and the sizes of vectors and maps are `U64`, and so are
  the counts that `scan/string-take` and `scan/string-drop` take.
  `string/byte-length` is a `Nat`.
- `Nat` is a number of any size, not a machine word, and has no operations on
  bits.
- `process/run` gives the standard output only, and takes the input as a
  `String`.
- `decode-bytes` in `text/base64/encoding` takes line breaks, but leaves its
  fast loop at each. Take them out first, as src/mail/transfer.cinch does.
- `string/to-bytes` and `string/from-bytes` copy. Convert a text once and pass
  the bytes along.
- Convert between number types with `nat/checked-from-i64`, or with
  `nat/from-i64` and `nat/to-i64` where a guard proves that the value fits.
- `data/map` is unbalanced, so sorted keys turn it into a list. Use
  `data/hash-map`, or `data/set`, which is balanced. For whether a hash is one
  of many, use src/index/among.cinch.
- `string-contains` and the other searches in `text/scan` take the needle first.
  Those in `data/bytes/view` take it second.
- `effect/fs` `list` sorts by insertion and copies byte by byte, so it can't
  cope with a folder of 200,000 files.
- `effect/time/zone` doesn't read `TZ`.
- `effect/test` runs pure cases in one process and reports the first failed
  check of each. A crash ends the run.

## macOS

CI builds and tests the program on arm64 macOS with Apple's Clang 21 and mise,
and without Homebrew. Set `CARGO_BUILD_JOBS` to limit the compiler build on a
shared machine.

- `iconv` is in libiconv, not the C library. tools/natives.sh links the SDK's
  `libiconv.tbd` with `--native-object`.
- `struct stat` calls the change time `st_ctimespec` where Linux has `st_ctim`,
  so a C adapter needs `#ifdef __APPLE__`.

## Calling C

- A foreign import has to declare an effect, even for a pure calculation. Type a
  C `int` result as `I32`.
- Pass a buffer with `bytes-data` and keep it alive with `with-alive` from
  `foreign/managed` until the call returns.
- Pass a C function to another function in a lambda, `\name -> unlink-raw name`.
  Stage 3 can't build a program that passes `unlink-raw` itself.
- A pure function can call C only from a `prim` with an `unsafe llvm` body. List
  each C function it calls as `uses (name: type), (name: type)`. Make the result
  depend on every call, so that none is dropped as unused. If the calls change
  something that nobody else has, give the `prim` the effect `[Mut r]`, call it
  in `run-mut`, and pass that thing on in a linear type, as `Converter` in
  src/mail/charset.cinch does.
- Importing `memcpy` clashes with the compiler's own declaration and fails at
  link time. `memmove` works.
- C can call Cinch only by the name in a `foreign export ccall`, which comes
  after the function. C code in native/ is simpler.
- Don't import a variadic C function such as `open`. On arm64 macOS its
  arguments are passed another way.
- `prim/sys` has different functions on Linux and macOS, so import from the C
  library instead.
- SQLite is linked straight from its object file. Only cinch-sqlite calls it.

## Building

- The compiler looks for modules beside its entry file.
  `tools/module.sh check index/store` and `tools/module.sh test tests/query` make
  an entry for one module, which takes a few seconds.
- `cinch check` finds type errors. Errors in foreign declarations and inline
  LLVM only show up in `cinch build`.
- The default build isn't optimised. Release builds use `--opt-level 3` and
  `CINCH_BASE_ARTIFACT=0`. Without the second, nothing from the library is
  inlined into our code, and indexing takes 1.3 times as long.
- An optimised program can fail where a quick build works, so run the tests with
  one before a release.
- If linking reports undefined `…@OO.app`, build with `CINCH_BASE_ARTIFACT=0`.
- The seed has no formatter or linter. Follow the layout of the code around you,
  with lines up to about 110 columns. `mise run lint` names the imports that
  nothing uses.
