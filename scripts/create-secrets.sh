#!/usr/bin/env bash
#
# create-secrets.sh - Create secrets/db_password.txt with a random password (only if it is missing).
#
# The folder is mode 700 so other users on this machine can't open it. The
# file itself is 644 because Docker mounts it into the containers as-is, and
# the app (uid 10001) and PostgreSQL (uid 70) must be able to read it.
#
# Usage: ./scripts/create-secrets.sh      (or: make secrets)

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
mkdir -p secrets
chmod 700 secrets

if [[ -s secrets/db_password.txt ]]; then
  echo "secrets/db_password.txt already exists, keeping it"
  exit 0
fi

password=$(head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9')
printf '%s' "${password:0:32}" > secrets/db_password.txt
chmod 644 secrets/db_password.txt
echo "Created secrets/db_password.txt (32 random characters, not committed to git)"
