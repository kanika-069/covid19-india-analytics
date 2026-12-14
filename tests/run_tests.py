"""run_tests.py - automated checks for the whole pipeline. Run: python tests/run_tests.py

Writes reports/test_results.csv (group, test, result, detail) and exits 1 if anything fails.
Oracle checks use the exports written by src/03_load_oracle.py; they are skipped (and reported as SKIP)
if the database step has not been run.
"""
import json, subprocess, sys
from decimal import Decimal
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import alert_engine as ae  # noqa: E402

C, R = ROOT / "data" / "clean", ROOT / "reports"
results = []


def check(group, name, cond, detail=""):
    results.append({"group": group, "test": name, "result": "PASS" if cond else "FAIL", "detail": str(detail)})


def skip(group, name, why):
    results.append({"group": group, "test": name, "result": "SKIP", "detail": why})


def main():
    raw = pd.read_csv(ROOT / "data" / "raw" / "states.csv")
    f = pd.read_csv(C / "fact_covid_daily.csv")
    s = pd.read_csv(C / "dim_state.csv")
    d = pd.read_csv(C / "dim_date.csv", parse_dates=["full_date"])
    v = pd.read_csv(C / "fact_vaccination.csv")
    w = pd.read_csv(C / "fact_world_weekly.csv")
    nat = pd.read_csv(C / "fact_india_reported.csv")
    rej = pd.read_csv(C / "rejected_rows.csv")
    st = pd.read_csv(R / "state_week_status.csv")
    k = json.loads((R / "kpis.json").read_text())
    G = "Data quality"
    check(G, "every raw state row is in the fact table (raw = reported rows)",
          (f.is_filled == "N").sum() == (raw.State != "India").sum(), f"{(f.is_filled == 'N').sum():,} reported rows")
    check(G, "complete grid: 37 states x 561 days, no duplicates",
          len(f) == 37 * 561 and not f.duplicated(["state_code", "date_key"]).any(), len(f))
    check(G, "all dates inside 30-Jan-2020 <= date < 13-Aug-2021",
          f.date_key.between(20200130, 20210812).all() and v.date_key.between(20200130, 20210812).all())
    check(G, "dim_date is 561 consecutive days", len(d) == 561 and d.full_date.diff().dropna().dt.days.eq(1).all())
    last = f.groupby("state_code").last()
    sums = f.groupby("state_code")[["new_confirmed", "new_recovered", "new_deceased"]].sum()
    check(G, "daily values add up to the final cumulative for every state (adjustments kept)",
          (sums.new_confirmed == last.confirmed_cum).all() and (sums.new_recovered == last.recovered_cum).all()
          and (sums.new_deceased == last.deceased_cum).all())
    after_first = f.sort_values(["state_code", "date_key"]).groupby("state_code").tested_cum.apply(
        lambda x: x.loc[x.first_valid_index():].isna().any() if x.first_valid_index() is not None else False)
    check(G, "tests are NULL only before a state's first test report", not after_first.any())
    check(G, "recovered + deceased never exceeds confirmed", (f.recovered_cum + f.deceased_cum <= f.confirmed_cum).all())
    check(G, "17 inconsistent source rows flagged, kept as reported", (f.is_inconsistent == "Y").sum() == 17)
    vs = v.sort_values(["state_code", "date_key"]); g = vs.groupby("state_code").total_doses_cum
    dips = ((vs.total_doses_cum < g.shift(1)) & (g.shift(-1) >= g.shift(1))).sum()
    check(G, "no one-day dips left in vaccination; 25 corrected and flagged", dips == 0 and (v.is_corrected == "Y").sum() == 25, dips)
    check(G, "vaccination ends 11-Aug-2021 (last published day)", v.date_key.max() == 20210811)
    check(G, "rejected rows saved with a reason", len(rej) == 145 and rej.reason.notna().all(), len(rej))
    check(G, "world data: 6 locations x 80 Sunday week-ends, last 8-Aug-2021",
          w.country.nunique() == 6 and len(w) == 480 and w.week_end_key.max() == 20210808
          and pd.to_datetime(w.week_end_key.astype(str)).dt.day_of_week.eq(6).all())
    pop = s.population.dropna().sum()
    check(G, "every state has a population; states sum within 1% of the national figure",
          s[s.state_code != "UN"].population.notna().all() and abs(pop / k["national_population_2021"] - 1) < 0.01,
          f"{pop:,.0f} vs {k['national_population_2021']:,}")

    G = "Reconciliation"
    tot = f.groupby("date_key")[["confirmed_cum", "recovered_cum", "deceased_cum"]].sum()
    j = tot.join(nat.set_index("date_key").add_suffix("_n"), how="inner")
    ok = ((j.confirmed_cum == j.confirmed_cum_n) & (j.recovered_cum == j.recovered_cum_n) & (j.deceased_cum == j.deceased_cum_n))
    check(G, "state totals equal the published national figure on all 533 dates", ok.all() and len(j) == 533, f"{ok.sum()}/{len(j)}")
    check(G, "KPI confirmed and deaths equal the national row on 12-Aug-2021",
          k["confirmed"] == nat.confirmed_cum.iloc[-1] and k["deaths"] == nat.deceased_cum.iloc[-1], k["confirmed"])
    daily = f.groupby("date_key").new_confirmed.sum()
    check(G, "peak day KPI is the maximum of the national daily series",
          k["peak_day_cases"] == daily.max() and k["peak_day"].replace("-", "") == str(daily.idxmax()), k["peak_day"])
    check(G, "total doses KPI equals the sum of states on the last day",
          k["doses_total"] == v[v.date_key == v.date_key.max()].total_doses_cum.sum(), k["doses_total"])
    avg7 = daily.copy(); avg7.index = pd.to_datetime(avg7.index.astype(str)); avg7 = avg7.rolling(7).mean()
    split = (avg7["2020-10-01":"2021-04-01"].idxmin() + pd.Timedelta(days=1)).date().isoformat()
    check(G, "wave 2 starts the day after the lowest 7-day average between the peaks", k["wave2_start"] == split, split)

    G = "Alert rules (Python mirror of PL/SQL)"
    check(G, "positivity boundaries: 5 LOW, 5.0001 MODERATE, 10 MODERATE, 10.0001 HIGH, none NO_TEST_DATA",
          [ae.risk_level(x) for x in [5, 5.0001, 10, 10.0001, None]] == ["LOW", "MODERATE", "MODERATE", "HIGH", "NO_TEST_DATA"])
    check(G, "surge boundaries: 750 after 500 yes, 749 no, 499 never, no previous week no",
          [ae.is_surge(750, 500), ae.is_surge(749, 500), ae.is_surge(499, 100), ae.is_surge(9000, None)] == [True, False, False, False])
    check(G, "36 states x 79 complete weeks = 2,844 state-weeks", len(st) == 2844 and st.week_start.nunique() == 79)
    fx = f.set_index(["state_code", "date_key"]).confirmed_cum
    wsum = st.groupby("state_code").weekly_cases.sum()
    exp = pd.Series({c: fx[(c, 20210808)] - fx[(c, 20200202)] for c in wsum.index})
    check(G, "weekly cases add up to Sunday 8-Aug-2021 minus Sunday 2-Feb-2020", (wsum == exp).all())
    p = st.dropna(subset=["positivity_pct"])
    check(G, "every status matches its positivity", (p.risk_level == p.positivity_pct.map(ae.risk_level)).all()
          and (st[st.positivity_pct.isna()].risk_level == "NO_TEST_DATA").all())

    G = "Oracle (PL/SQL vs Python)"
    o_st, o_al = R / "oracle_state_week_status.csv", R / "oracle_covid_alert.csv"
    if o_st.exists() and o_al.exists():
        o = pd.read_csv(o_st); a = pd.read_csv(o_al); pa = pd.read_csv(R / "covid_alerts.csv")
        m = st.merge(o, on=["state_code", "week_start_key"], suffixes=("_py", "_ora"))
        same = ((m.risk_level_py == m.risk_level_ora) & (m.surge_flag_py == m.surge_flag_ora)
                & (m.weekly_cases_py == m.weekly_cases_ora)
                & ((m.weekly_tests_py == m.weekly_tests_ora) | (m.weekly_tests_py.isna() & m.weekly_tests_ora.isna()))
                & (((m.positivity_pct_py - m.positivity_pct_ora).abs() <= 0.0001) | (m.positivity_pct_py.isna() & m.positivity_pct_ora.isna())))
        check(G, "STATE_WEEK_STATUS equals the Python mirror on every state-week", len(m) == 2844 and same.all(), f"{same.sum()}/{len(m)}")
        ka = set(zip(a.state_code, a.week_start_key, a.alert_type)); kp = set(zip(pa.state_code, pa.week_start_key, pa.alert_type))
        check(G, "COVID_ALERT has exactly the alerts the mirror expects", ka == kp, f"{len(ka)} alerts")
        q = {p.name[:3]: pd.read_csv(p) for p in (R / "sql_results").glob("Q*.csv")}
        check(G, "18 SQL result files written", len(q) == 18, len(q))
        check(G, "Q14 reconciliation in Oracle: 0 dates different", int(q["Q14"].dates_different.iloc[0]) == 0)
        check(G, "Q01 Oracle totals equal the KPIs", int(q["Q01"].confirmed.iloc[0]) == k["confirmed"] and int(q["Q01"].deaths.iloc[0]) == k["deaths"])
        q13 = q["Q13"].iloc[0]
        check(G, "Q13 flags in Oracle equal the clean file", int(q13.filled_state_days) == (f.is_filled == "Y").sum()
              and int(q13.inconsistent_source_rows) == 17)
        out = R / "plsql_test_output.txt"
        if out.exists():
            txt = out.read_text()
            check(G, "PL/SQL scenario script: 21 passed, 0 failed", "21 passed, 0 failed" in txt, txt.strip().splitlines()[-1] if txt.strip() else "")
        else:
            skip(G, "PL/SQL scenario script", "reports/plsql_test_output.txt not found")
    else:
        skip(G, "Oracle comparison", "run src/03_load_oracle.py first")

    G = "Files and scripts"
    check(G, "8 charts present", len(list((R / "charts").glob("0*.png"))) == 8)
    pkg = (ROOT / "plsql" / "01_pkg_covid_alert.sql").read_text(); trg = (ROOT / "plsql" / "02_trg_fact_covid_daily.sql").read_text()
    check(G, "package has CHECK_ALL and errors -20001..-20003; trigger is compound with -20010..-20012",
          "PROCEDURE check_all" in pkg and all(f"-2000{i}" in pkg for i in (1, 2, 3))
          and "COMPOUND TRIGGER" in trg and all(f"-2001{i}" in trg for i in (0, 1, 2)))
    xl = ROOT / "powerbi" / "COVID19_India_PowerBI.xlsx"
    if xl.exists():
        from openpyxl import load_workbook
        wb = load_workbook(xl, read_only=True)
        check(G, "Power BI workbook has the 6 model tables", sorted(wb.sheetnames) == sorted(
            ["dim_date", "dim_state", "fact_covid_daily", "fact_vaccination", "fact_world_weekly", "state_week_status"]), wb.sheetnames)
    try:
        tracked = subprocess.run(["git", "ls-files", ".env"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        check(G, ".env (database passwords) is not tracked by git", tracked == "")
    except FileNotFoundError:
        skip(G, ".env not tracked", "git not available")

    df = pd.DataFrame(results)
    df.to_csv(R / "test_results.csv", index=False)
    for grp, x in df.groupby("group", sort=False):
        print(f"{grp:38s} {(x.result == 'PASS').sum():>2} / {(x.result != 'SKIP').sum():>2}" + (f"  ({(x.result == 'SKIP').sum()} skipped)" if (x.result == "SKIP").any() else ""))
    fails = df[df.result == "FAIL"]
    for r in fails.itertuples():
        print("FAIL:", r.group, "-", r.test, "-", r.detail)
    print(f"TOTAL {(df.result == 'PASS').sum()} passed, {len(fails)} failed, {(df.result == 'SKIP').sum()} skipped")
    sys.exit(1 if len(fails) else 0)


if __name__ == "__main__":
    main()
