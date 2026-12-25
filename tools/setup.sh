#!/bin/sh
# Fetch and build everything the project needs under .work, without root: the
# pinned Cinch compiler, SQLite, and on Linux Clang 21.
set -eu

mkdir -p .work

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

# SQLite's own amalgamation, so that both systems run the same version.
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
        -DSQLITE_DEFAULT_MEMSTATUS=0 -DSQLITE_THREADSAFE=2 \
        -c ".work/$sqlite/sqlite3.c" -o .work/sqlite3.o
fi

revision=$(cat tools/cinch-revision)
if [ ! -d .work/cinch/.git ]; then
    git init -q .work/cinch
fi
if [ "$(git -C .work/cinch rev-parse -q --verify HEAD || true)" != "$revision" ]; then
    git -C .work/cinch fetch -q --depth=1 https://github.com/iand675/cinch.git "$revision"
    git -C .work/cinch checkout -q --detach FETCH_HEAD
fi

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
