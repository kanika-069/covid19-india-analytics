"""00_create_oracle_user.py - one-time: create the COVID_APP schema in the local Oracle Free database.

Reads ORACLE_HOST/PORT/SERVICE, ORACLE_SYS_PASSWORD (the SYSTEM password of the container) and
ORACLE_USER/ORACLE_PASSWORD (the new schema) from .env. Nothing is printed except the outcome.
"""
import os
from pathlib import Path
import oracledb
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
dsn = f"{os.environ['ORACLE_HOST']}:{os.environ['ORACLE_PORT']}/{os.environ['ORACLE_SERVICE']}"
user, pwd = os.environ["ORACLE_USER"].upper(), os.environ["ORACLE_PASSWORD"]
with oracledb.connect(user="system", password=os.environ["ORACLE_SYS_PASSWORD"], dsn=dsn) as con:
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM dba_users WHERE username = :u", u=user)
    if cur.fetchone()[0] == 0:
        cur.execute(f'CREATE USER {user} IDENTIFIED BY "{pwd}" DEFAULT TABLESPACE users QUOTA UNLIMITED ON users')
        print(f"Created user {user}")
    else:
        cur.execute(f'ALTER USER {user} IDENTIFIED BY "{pwd}"')
        print(f"User {user} already existed; password reset from .env")
    cur.execute(f"GRANT CREATE SESSION, CREATE TABLE, CREATE VIEW, CREATE PROCEDURE, CREATE TRIGGER, CREATE SEQUENCE TO {user}")
print("Grants done")
