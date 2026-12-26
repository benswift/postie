#!/bin/sh
# Build a program:
#
#   tools/build.sh postie            optimised, as .work/postie
#   tools/build.sh --quick postie    in a few seconds, for trying things out
#   tools/build.sh postie FILE       somewhere else
#
# The compiler normally links its standard library as a finished object. The optimised
# build compiles the library with the program instead, which lets LLVM inline it and
# makes the program about half as fast again.
set -eu
cd "$(dirname "$0")/.."

level=3
if [ "$1" = --quick ]; then
    level=0
    shift
else
    export CINCH_BASE_ARTIFACT=0
fi
program=$1
output=${2:-.work/$program}

# The compiler writes beside its entry file and beside its output, so each build gets its
# own folder of links.
root=.work/build/$(printf '%s' "$level.$output" | tr '/' '-')
rm -rf "$root"
mkdir -p "$root"
for entry in src/* .work/cinch-sqlite/src/*; do
    ln -s "../../../$entry" "$root/"
done
# shellcheck disable=SC2046
sh tools/cinch.sh build "$root/$program.cinch" --opt-level "$level" $(sh tools/natives.sh) -o "$root/program"
mv "$root/program" "$output"
rm -rf "$root"
