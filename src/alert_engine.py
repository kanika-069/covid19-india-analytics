"""alert_engine.py - Python mirror of the PL/SQL package PKG_COVID_ALERT.

For every state and every complete Monday-to-Sunday week inside the study window it computes
  weekly_cases     = confirmed_cum(Sunday) - confirmed_cum(previous Sunday)
  weekly_tests     = tested_cum(Sunday)    - tested_cum(previous Sunday)   (NULL if either is unknown)
  positivity_pct   = max(weekly_cases, 0) / weekly_tests * 100            (NULL if tests are unknown or <= 0)
  risk_level       LOW <= 5%  |  MODERATE > 5% and <= 10%  |  HIGH > 10%  |  NO_TEST_DATA
  surge_flag       Y when weekly_cases >= 1.5 x previous week's cases and weekly_cases >= 500
The 5% line is the WHO guidance for an epidemic under control (positivity below 5%).
Writes reports/state_week_status.csv and reports/covid_alerts.csv.
"""
from decimal import Decimal
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
WINDOW_START, WINDOW_END_EXCL = pd.Timestamp("2020-01-30"), pd.Timestamp("2021-08-13")
SURGE_RATIO, SURGE_MIN_CASES = Decimal("1.5"), 500


def risk_level(positivity):
    """Exact decimal comparison, the same as the PL/SQL function."""
    if positivity is None:
        return "NO_TEST_DATA"
    p = Decimal(str(positivity))
    if p > 10:
        return "HIGH"
    if p > 5:
        return "MODERATE"
    return "LOW"


def is_surge(cases, prev_cases):
    if cases is None or prev_cases is None or cases < SURGE_MIN_CASES:
        return False
    return Decimal(cases) >= SURGE_RATIO * Decimal(max(prev_cases, 0))


def weeks():
    first = WINDOW_START + pd.Timedelta(days=(7 - WINDOW_START.weekday()) % 7)   # first Monday inside the window
    out, w = [], first
    while w + pd.Timedelta(days=7) <= WINDOW_END_EXCL:
        out.append(w); w += pd.Timedelta(days=7)
    return out


def compute(fact: pd.DataFrame) -> pd.DataFrame:
    f = fact[fact.state_code != "UN"].copy()
    f["d"] = pd.to_datetime(f.date_key.astype(str))
    cum = f.set_index(["state_code", "d"])[["confirmed_cum", "tested_cum"]]
    rows = []
    for st in sorted(f.state_code.unique()):
        prev_cases = None
        for w in weeks():
            end, prev_end = w + pd.Timedelta(days=6), w - pd.Timedelta(days=1)
            c1 = cum.loc[(st, end)]
            c0 = cum.loc[(st, prev_end)] if prev_end >= WINDOW_START else None
            cases = int(c1.confirmed_cum - (c0.confirmed_cum if c0 is not None else 0))
            tests = None
            if c0 is not None and pd.notna(c1.tested_cum) and pd.notna(c0.tested_cum):
                tests = int(c1.tested_cum - c0.tested_cum)
            pos = None
            if tests is not None and tests > 0:
                pos = round(max(cases, 0) / tests * 100, 4)
            surge = is_surge(cases, prev_cases)
            rows.append({"state_code": st, "week_start": w.date().isoformat(), "week_start_key": int(w.strftime("%Y%m%d")),
                         "weekly_cases": cases, "prev_week_cases": prev_cases, "weekly_tests": tests,
                         "positivity_pct": pos, "risk_level": risk_level(pos), "surge_flag": "Y" if surge else "N"})
            prev_cases = cases
    return pd.DataFrame(rows)


def alerts(status: pd.DataFrame) -> pd.DataFrame:
    a = []
    for r in status.itertuples():
        if r.risk_level in ("MODERATE", "HIGH"):
            a.append({"state_code": r.state_code, "week_start_key": r.week_start_key, "alert_type": "POSITIVITY",
                      "alert_level": r.risk_level, "metric_value": r.positivity_pct})
        if r.surge_flag == "Y":
            ratio = None if not r.prev_week_cases else round(r.weekly_cases / r.prev_week_cases, 4)
            a.append({"state_code": r.state_code, "week_start_key": r.week_start_key, "alert_type": "SURGE",
                      "alert_level": "SURGE", "metric_value": ratio})
    return pd.DataFrame(a)


def main():
    fact = pd.read_csv(ROOT / "data" / "clean" / "fact_covid_daily.csv")
    st = compute(fact)
    al = alerts(st)
    (ROOT / "reports").mkdir(exist_ok=True)
    st.to_csv(ROOT / "reports" / "state_week_status.csv", index=False)
    al.to_csv(ROOT / "reports" / "covid_alerts.csv", index=False)
    print(f"{len(st):,} state-weeks ({st.state_code.nunique()} states x {st.week_start.nunique()} weeks)")
    print(st.risk_level.value_counts().to_string())
    print("surges:", (st.surge_flag == "Y").sum(), "| alerts:", len(al))


if __name__ == "__main__":
    main()
