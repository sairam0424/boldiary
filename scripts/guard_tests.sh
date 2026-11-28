#!/bin/sh
# Fails when an existing test or fixture was modified or deleted. New files are fine.
set -eu
changed=$(git diff --diff-filter=MD --name-only HEAD -- tests fixtures)
if [ -n "$changed" ]; then
  echo "existing tests or fixtures changed:"
  echo "$changed"
  exit 1
fi
