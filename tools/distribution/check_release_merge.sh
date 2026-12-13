#!/usr/bin/env bash
# The first parent preserves release history; the second retains reviewed dev.
set -euo pipefail

if [[ $# != 3 ]]; then
    echo "Usage: check_release_merge.sh CANDIDATE PREVIOUS_MAIN REVIEWED_DEV" >&2
    exit 2
fi
git_real() { git --no-replace-objects "$@"; }
candidate=$(git_real rev-parse --verify --end-of-options "$1^{commit}")
previous=$(git_real rev-parse --verify --end-of-options "$2^{commit}")
reviewed=$(git_real rev-parse --verify --end-of-options "$3^{commit}")

# Read the actual commit headers rather than a potentially shallow graph.
parents=$(git_real cat-file commit "$candidate" |
    awk 'full == 0 && /^parent / {print $2} /^$/ {full = 1}')
expected=$(printf '%s\n%s\n' "$previous" "$reviewed")
if [[ "$previous" == "$reviewed" || "$parents" != "$expected" ]]; then
    printf '%s\n' 'Release candidate must merge the old main (first parent) and the reviewed dev commit (second parent).' >&2
    printf 'Candidate: %s\nExpected parents:\n%s\nFound parents:\n%s\n' \
        "$candidate" "$expected" "${parents:-<none>}" >&2
    exit 1
fi
printf 'Verified release merge %s\n' "$candidate"
