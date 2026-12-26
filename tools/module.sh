#!/bin/sh
# Check or test some modules on their own, without building a whole program:
#
#   tools/module.sh check index/store mail/flag
#   tools/module.sh test tests/flag
#
# The compiler looks for modules beside its entry file, so this gives it an entry
# file among links to everything in src and to cinch-sqlite's modules. A test module
# exports `cases`. What it built stays in .work/module only if something fails.
set -eu
cd "$(dirname "$0")/.."

action=$1
shift
root=.work/module/$action.$(printf '%s ' "$@" | cksum | cut -d ' ' -f 1)
rm -rf "$root"
mkdir -p "$root"
for entry in src/* .work/cinch-sqlite/src/*; do
    ln -s "../../../$entry" "$root/"
done

case "$action" in
    check)
        for module in "$@"; do
            printf 'import %s as %s\n' "$module" "$(basename "$module")-module"
        done >"$root/entry.cinch"
        printf '\nmain: Int\nmain = 0\n' >>"$root/entry.cinch"
        sh tools/cinch.sh check "$root/entry.cinch"
        ;;
    test)
        {
            printf 'import data/list (concat)\nimport tests/runner\n'
            for module in "$@"; do
                printf 'import %s as %s\n' "$module" "$(basename "$module")-tests"
            done
            printf '\nmain: [IO] Int\nmain = do\n'
            names=
            for module in "$@"; do
                name=$(basename "$module")
                printf '  %s <- %s-tests/cases\n' "$name-cases" "$name"
                names="$names${names:+, }$name-cases"
            done
            printf '  run-cases (concat [%s])\n' "$names"
        } >"$root/entry.cinch"
        # shellcheck disable=SC2046
        sh tools/cinch.sh build "$root/entry.cinch" $(sh tools/natives.sh) -o "$root/program"
        "$root/program"
        ;;
    *)
        echo "usage: tools/module.sh check|test MODULE..." >&2
        exit 2
        ;;
esac
rm -rf "$root"
