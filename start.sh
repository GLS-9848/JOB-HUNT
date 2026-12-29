#!/bin/sh
# Creates the secrets on first run, then builds and starts JOB HUNT.
set -e
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  if docker volume inspect job-hunt_db >/dev/null 2>&1; then
    echo "A JOB HUNT database already exists, but its .env file is missing. Restore .env and run this again."; exit 1
  fi
  hex() { od -An -tx1 -N24 /dev/urandom | tr -d ' \n'; }
  umask 077
  sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(hex)/" -e "s/^OWNER_PASSWORD=.*/OWNER_PASSWORD=$(hex)/" -e "s/^APP_PASSWORD=.*/APP_PASSWORD=$(hex)/" \
      -e "s/^ENCRYPTION_KEY=.*/ENCRYPTION_KEY=$(head -c 32 /dev/urandom | base64 | tr '+/' '-_')/" .env.example > .env
fi
docker compose up -d --build --wait api worker
echo "JOB HUNT is running at $(sed -n 's/^APP_URL=//p' .env)"
