#!/bin/sh
# Runs once, when the database is first created. The app signs in as jh_app, which owns nothing,
# so the row-level security policies always apply to it. Only migrations use jh_owner.
set -e
psql -v ON_ERROR_STOP=1 -v owner_pw="$OWNER_PASSWORD" -v app_pw="$APP_PASSWORD" -U "$POSTGRES_USER" -d postgres <<'SQL'
CREATE ROLE jh_owner LOGIN PASSWORD :'owner_pw';
CREATE ROLE jh_app LOGIN PASSWORD :'app_pw';
CREATE DATABASE jobhunt OWNER jh_owner;
REVOKE ALL ON DATABASE jobhunt FROM PUBLIC;
GRANT CONNECT ON DATABASE jobhunt TO jh_app;
SQL
