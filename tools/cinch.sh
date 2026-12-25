#!/bin/sh
# Run the compiler with the setting that every build here needs. CINCH.md says why, under
# "Memory".
set -eu
exec cinch "$@" --no-specialise-arguments
