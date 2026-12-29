#!/bin/sh
# Compose starts PostgreSQL first. Generate credentials only for a new installation.
set -eu
dir=/run/town
if [ -s "$PGDATA/PG_VERSION" ]; then
  for key in postgres redis amqp encryption; do
    test -s "$dir/$key" || { echo "Existing database requires its original runtime-secrets volume." >&2; exit 1; }
  done
fi
for key in postgres redis amqp encryption; do
  test -s "$dir/$key" && continue
  tmp="$(mktemp "$dir/.$key.XXXXXX")"
  if [ "$key" = encryption ]; then
    head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '\n' > "$tmp"
    test "$(wc -c < "$tmp")" -eq 44
  else
    od -An -N24 -tx1 /dev/urandom | tr -d '[:space:]' > "$tmp"
    test "$(wc -c < "$tmp")" -eq 48
  fi
  chmod 0444 "$tmp"
  mv "$tmp" "$dir/$key"
done
exec docker-entrypoint.sh "$@"
