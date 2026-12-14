"""03_load_oracle.py - build the Oracle layer end to end.

1. sql/schema.sql             (tables, constraints, virtual column)        via ./run_sql.sh (SQLcl)
2. bulk-load data/clean/*.csv  (python-oracledb executemany, one commit per table)
3. sql/views.sql, plsql/01_pkg_covid_alert.sql, plsql/02_trg_fact_covid_daily.sql
4. plsql/03_run_alert_check.sql (PKG_COVID_ALERT.CHECK_ALL -> STATE_WEEK_STATUS, COVID_ALERT)
5. every query in sql/queries.sql -> reports/sql_results/Qnn_*.csv
6. STATE_WEEK_STATUS and COVID_ALERT exported for the Python-vs-Oracle test
7. plsql/04_test_alert_scenarios.sql -> reports/plsql_test_output.txt
"""
import os, re, subprocess, sys
from pathlib import Path
import oracledb
import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
CLEAN, OUT = ROOT / "data" / "clean", ROOT / "reports" / "sql_results"
load_dotenv(ROOT / ".env")
DSN = f"{os.environ['ORACLE_HOST']}:{os.environ['ORACLE_PORT']}/{os.environ['ORACLE_SERVICE']}"


def run_sql(path):
    r = subprocess.run([str(ROOT / "run_sql.sh"), path], cwd=ROOT, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or "Errors for" in out and "No errors" not in out:
        print(out); sys.exit(f"FAILED: {path}")
    return out


def connect():
    return oracledb.connect(user=os.environ["ORACLE_USER"], password=os.environ["ORACLE_PASSWORD"], dsn=DSN)


def load(con, table, df, date_cols=()):
    df = df.copy()
    for c in date_cols:
        df[c] = pd.to_datetime(df[c]).dt.to_pydatetime()
    df = df.astype(object).where(pd.notna(df), None)
    cols = list(df.columns)
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(':' + str(i + 1) for i in range(len(cols)))})"
    cur = con.cursor()
    cur.executemany(sql, [tuple(r) for r in df.itertuples(index=False)], batcherrors=False)
    con.commit()
    cur.execute(f"SELECT COUNT(*) FROM {table}")
    n = cur.fetchone()[0]
    assert n == len(df), f"{table}: loaded {n}, expected {len(df)}"
    print(f"  {table:22s} {n:>7,d} rows")


def main():
    print("1. schema"); run_sql("sql/schema.sql")
    print("2. load")
    with connect() as con:
        load(con, "dim_date", pd.read_csv(CLEAN / "dim_date.csv"), ("full_date", "week_start"))
        load(con, "dim_state", pd.read_csv(CLEAN / "dim_state.csv"))
        load(con, "fact_covid_daily", pd.read_csv(CLEAN / "fact_covid_daily.csv"))
        load(con, "fact_vaccination", pd.read_csv(CLEAN / "fact_vaccination.csv"))
        load(con, "fact_india_reported", pd.read_csv(CLEAN / "fact_india_reported.csv"))
        load(con, "fact_world_weekly", pd.read_csv(CLEAN / "fact_world_weekly.csv"))
    print("3. views, package, trigger")
    for p in ["sql/views.sql", "plsql/01_pkg_covid_alert.sql", "plsql/02_trg_fact_covid_daily.sql"]:
        run_sql(p)
    print("4. PKG_COVID_ALERT.CHECK_ALL"); print(run_sql("plsql/03_run_alert_check.sql"))
    print("5. queries")
    OUT.mkdir(parents=True, exist_ok=True)
    text = (ROOT / "sql" / "queries.sql").read_text()
    parts = re.split(r"^-- (Q\d\d): (.*)$", text, flags=re.M)
    with connect() as con:
        for i in range(1, len(parts), 3):
            qid, title, body = parts[i], parts[i + 1].strip(), parts[i + 2].strip().rstrip(";")
            cur = con.cursor(); cur.execute(body)
            cols = [d[0].lower() for d in cur.description]
            df = pd.DataFrame(cur.fetchall(), columns=cols)
            slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:50]
            df.to_csv(OUT / f"{qid}_{slug}.csv", index=False)
            print(f"  {qid} {len(df):>3} rows  {title}")
        for t in ["state_week_status", "covid_alert"]:
            cur = con.cursor(); cur.execute(f"SELECT * FROM {t}")
            cols = [d[0].lower() for d in cur.description]
            pd.DataFrame(cur.fetchall(), columns=cols).to_csv(ROOT / "reports" / f"oracle_{t}.csv", index=False)
    print("6. exported Oracle alert tables")
    out = run_sql("plsql/04_test_alert_scenarios.sql")
    (ROOT / "reports" / "plsql_test_output.txt").write_text(out + "\n")
    summary = [l for l in out.splitlines() if "PL/SQL scenario tests" in l]
    print("7.", summary[0] if summary else "PL/SQL scenario tests: no summary line found")


if __name__ == "__main__":
    main()
