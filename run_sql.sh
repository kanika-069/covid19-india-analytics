#!/bin/zsh
# run_sql.sh - runs a SQL file in Oracle as the schema user in .env, using SQLcl.
# Usage (from the project root):   ./run_sql.sh sql/schema.sql
# Reads the connection details from .env, so no password is typed or committed.
set -e
cd "$(dirname "$0")"
[[ -f "$1" ]] || { echo "Usage: ./run_sql.sh <file.sql>"; exit 1; }
set -a; source .env; set +a
export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home}"
SQLCL="$(command -v sqlcl || echo /opt/homebrew/bin/sqlcl)"
"$SQLCL" -S -L "${ORACLE_USER}/\"${ORACLE_PASSWORD}\"@//${ORACLE_HOST}:${ORACLE_PORT}/${ORACLE_SERVICE}" <<SQL
WHENEVER SQLERROR EXIT SQL.SQLCODE
SET SQLFORMAT ansiconsole
SET SERVEROUTPUT ON
@$1
EXIT
SQL
