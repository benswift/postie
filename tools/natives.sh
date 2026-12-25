#!/bin/sh
# Compile the C adapters and print the linker arguments that every program needs.
set -eu
cd "$(dirname "$0")/.."

for source in native/*.c; do
    [ -e "$source" ] || continue
    object=.work/$(basename "$source" .c).o
    if [ ! -f "$object" ] || [ "$source" -nt "$object" ]; then
        clang -O2 -Wall -Wextra -Werror -I .work/include -c "$source" -o "$object.$$"
        mv "$object.$$" "$object"
    fi
    printf -- '--native-object %s ' "$object"
done
# iconv is part of the C library on Linux and a library of its own on macOS.
if [ "$(uname -s)" = Darwin ]; then
    printf -- '--native-object %s/usr/lib/libiconv.tbd ' "$(xcrun --show-sdk-path)"
fi
printf -- '--native-object .work/sqlite3.o\n'
