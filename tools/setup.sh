#!/bin/sh
# Fetch and build everything the project needs under .work, without root: the pinned
# Cinch compiler, SQLite, cinch-sqlite, and on Linux Clang 21.
set -eu

mkdir -p .work

# Get one commit of a repository: checkout FOLDER URL COMMIT
checkout() {
    if [ ! -d "$1/.git" ]; then
        git init -q "$1"
    fi
    if [ "$(git -C "$1" rev-parse -q --verify HEAD || true)" != "$3" ]; then
        git -C "$1" fetch -q --depth=1 "$2" "$3"
        git -C "$1" checkout -q --detach FETCH_HEAD
    fi
}

llvm=.work/llvm/usr/lib/llvm-21/bin
if [ "$(uname -s)" = Linux ] && [ ! -x /usr/lib/llvm-21/bin/clang ] && [ ! -x "$llvm/clang" ]; then
    rm -rf .work/llvm
    mkdir -p .work/llvm/debs
    (cd .work/llvm/debs && apt-get download clang-21 libclang-cpp21 libclang-common-21-dev libllvm21)
    for package in .work/llvm/debs/*.deb; do
        dpkg-deb -x "$package" .work/llvm
    done
    rm -r .work/llvm/debs
fi

# SQLite's own amalgamation, so that both systems run the same version. The check of the
# statements needs the column metadata.
sqlite="sqlite-amalgamation-3550000"
if [ ! -f ".work/$sqlite/sqlite3.c" ]; then
    curl -fsSL -o .work/sqlite.zip "https://sqlite.org/2026/$sqlite.zip"
    printf '%s  .work/sqlite.zip\n' "$(cat tools/sqlite-sha256)" | shasum -a 256 -c -
    (cd .work && unzip -qo sqlite.zip && rm sqlite.zip)
fi
mkdir -p .work/include
ln -sf "../$sqlite/sqlite3.h" .work/include/sqlite3.h
if [ ! -f .work/sqlite3.o ] || [ tools/setup.sh -nt .work/sqlite3.o ]; then
    clang -O2 -DSQLITE_ENABLE_FTS5 -DSQLITE_DQS=0 -DSQLITE_OMIT_LOAD_EXTENSION \
        -DSQLITE_DEFAULT_MEMSTATUS=0 -DSQLITE_THREADSAFE=2 -DSQLITE_ENABLE_COLUMN_METADATA \
        -c ".work/$sqlite/sqlite3.c" -o .work/sqlite3.o
fi

revision=$(cat tools/cinch-revision)
checkout .work/cinch https://github.com/iand675/cinch.git "$revision"

seed=.work/cinch/seed
stamp=$seed/target/release/postie-stamp
runtime=$seed/runtime/target/release/libcinchruntime.a
wanted="$revision $(rustc --version)"
if [ "$(cat "$stamp" 2>/dev/null || true)" = "$wanted" ]; then
    # The compiler rebuilds its runtime when a source file is newer, and a
    # restored cache is older than a fresh checkout.
    if [ -f "$runtime" ]; then
        touch "$runtime"
    fi
else
    # The seed's own Cargo configuration allows one job. CARGO_BUILD_JOBS limits
    # the build on a shared machine.
    cargo build --release --locked -j "${CARGO_BUILD_JOBS:-$(getconf _NPROCESSORS_ONLN)}" \
        --manifest-path "$seed/Cargo.toml" --bin cinch
    printf '%s\n' "$wanted" >"$stamp"
fi

# The library, and its tool that checks the SQL
library=$(cat tools/cinch-sqlite-revision)
checkout .work/cinch-sqlite https://github.com/benswift/cinch-sqlite.git "$library"
tool=$PWD/.work/cinch-sqlite/cinch-sqlite
if [ "$(cat "$tool-stamp" 2>/dev/null || true)" != "$library $wanted" ]; then
    SQLITE=$PWD/.work/sqlite3.o sh .work/cinch-sqlite/tools/module.sh build checker/main.cinch "$tool"
    printf '%s\n' "$library $wanted" >"$tool-stamp"
fi
