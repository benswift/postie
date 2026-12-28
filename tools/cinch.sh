#!/bin/sh
# Run the compiler with the setting that every build here needs. CINCH.md says why, under
# "Memory".
# workaround: closure-with-old-layout
set -eu
exec cinch "$@" --no-specialise-arguments
