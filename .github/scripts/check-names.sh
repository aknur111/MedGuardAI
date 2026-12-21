#!/usr/bin/env bash
# Checks that a pull request follows the team's naming rule (MED-24):
#  - the branch name contains a YouTrack task number, e.g. MED-26-frontend-skeleton;
#  - every commit subject of the pull request starts with it, e.g. "MED-26: Add ...".
# Merge commits ("Merge branch ...", "Merge pull request ...") are allowed.
# A pull request from dev or main (a release, dev into main) is not checked: its
# commits were checked in their own pull requests, and dev's history has older ones.
#
# Usage: check-names.sh <branch> <base-sha> <head-sha>
set -euo pipefail

branch="$1"
base="$2"
head="$3"
task='MED-[0-9]+'
failed=0

case "$branch" in
  dev | main)
    echo "ok   $branch is a long-lived branch; its commits were checked in their own pull requests"
    exit 0
    ;;
esac

if [[ "$branch" =~ $task ]]; then
  echo "ok   branch $branch"
else
  echo "FAIL branch '$branch' has no task number; name it like MED-26-short-description"
  failed=1
fi

while IFS=$'\t' read -r sha subject; do
  [[ -z "$sha" ]] && continue
  if [[ "$subject" =~ ^Merge\  ]]; then
    echo "ok   ${sha:0:7} (merge) $subject"
  elif [[ "$subject" =~ ^$task:\  ]]; then
    echo "ok   ${sha:0:7} $subject"
  else
    echo "FAIL ${sha:0:7} '$subject' does not start with 'MED-<number>: '"
    failed=1
  fi
done < <(git log --format='%H%x09%s' "$base..$head")

if [[ "$failed" -ne 0 ]]; then
  echo
  echo "Rename the branch or reword the commits (git rebase -i), then push again."
fi
exit "$failed"
