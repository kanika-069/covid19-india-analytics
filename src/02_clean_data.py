"""02_clean_data.py - turn the raw public COVID-19 files into clean, model-ready tables.

Inputs  data/raw/states.csv, state_wise.csv, cowin_vaccine_data_statewise.csv,
        state_population.csv, owid_selected.csv
Outputs data/clean/dim_state.csv, dim_date.csv, fact_covid_daily.csv, fact_vaccination.csv,
        fact_india_reported.csv, fact_world.csv, rejected_rows.csv
        reports/data_quality_log.csv  (one line per rule: issue, action, rows touched)

Rules (documented in docs/ and the report):
  R01 national 'India' rows separated from state rows (kept as the reported national reference)
  R02 state names mapped to official two-letter codes; unknown names rejected
  R03 duplicate (date, state) rows rejected
  R04 rows outside the study window 30-Jan-2020 <= date < 13-Aug-2021 rejected (half-open window)
  R05 missing state-days completed: 0 before a state's first report, previous cumulative carried forward after it
  R06 cumulative counts that go down (later corrections) kept as negative daily values, flagged as adjustments
  R07 missing test counts stay NULL before a state's first test report; after it the last value is carried forward
  R08 test counts that go down flagged as adjustments; such weeks get no positivity value
  R09 'State Unassigned' kept as a pseudo-state so that state totals reconcile with the national figure
  R10 vaccination dates parsed explicitly as DD/MM/YYYY
  R11 national 'India' vaccination rows separated
  R12 vaccination rows outside the window rejected
  R13 blank vaccination reports completed by carrying the cumulative forward
  R14 Sputnik V blank before its roll-out set to 0
  R15 vaccination cumulative decreases flagged as adjustments
  R16 world comparison (WHO weekly totals via OWID): Sunday week-ending rows of 6 locations, complete weeks only
  R17 source rows whose 'other' count is negative or larger than the open cases: kept, flagged
  R18 one-day dips in cumulative vaccination counts (typos restored the next day) replaced by the previous value
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, CLEAN, REP = ROOT / "data" / "raw", ROOT / "data" / "clean", ROOT / "reports"
START, END_EXCL = pd.Timestamp("2020-01-30"), pd.Timestamp("2021-08-13")   # half-open window

REGION = {
    "North": ["CH", "DL", "HR", "HP", "JK", "LA", "PB", "RJ", "UT", "UP"],
    "Central": ["MP", "CT"],
    "East": ["BR", "JH", "OR", "WB", "AN"],
    "North-East": ["AR", "AS", "MN", "ML", "MZ", "NL", "SK", "TR"],
    "West": ["GA", "GJ", "MH", "DN"],
    "South": ["AP", "KA", "KL", "TN", "TG", "PY", "LD"],
    "Unassigned": ["UN"],
}
UTS = {"AN", "CH", "DN", "DL", "JK", "LA", "LD", "PY"}

log, rejected = [], []


def rule(rid, issue, action, rows):
    log.append({"rule": rid, "issue": issue, "action": action, "rows": int(rows)})


def reject(df, reason, source):
    for _, r in df.iterrows():
        rejected.append({"source": source, "reason": reason, "row": r.to_json(date_format="iso")})


def dims():
    sw = pd.read_csv(RAW / "state_wise.csv")
    pop = pd.read_csv(RAW / "state_population.csv")
    codes = sw[sw.State_code != "TT"][["State", "State_code"]].rename(columns={"State": "state_name", "State_code": "state_code"})
    reg = {c: r for r, cs in REGION.items() for c in cs}
    codes["region"] = codes.state_code.map(reg)
    codes["state_type"] = np.where(codes.state_code == "UN", "Unassigned", np.where(codes.state_code.isin(UTS), "Union Territory", "State"))
    codes = codes.merge(pop, on="state_code", how="left")
    codes["population"] = codes.population.where(codes.state_code != "UN").astype("Int64")
    assert codes.region.notna().all(), "every state needs a region"
    national_pop = int(pop.loc[pop.state_code == "TT", "population"].iloc[0])
    return codes.sort_values("state_code").reset_index(drop=True), national_pop


def date_dim(wave_split):
    d = pd.DataFrame({"full_date": pd.date_range(START, END_EXCL - pd.Timedelta(days=1))})
    d["date_key"] = d.full_date.dt.strftime("%Y%m%d").astype(int)
    d["year"] = d.full_date.dt.year
    d["quarter"] = d.full_date.dt.quarter
    d["month_num"] = d.full_date.dt.month
    d["month_name"] = d.full_date.dt.strftime("%B")
    d["month_short"] = d.full_date.dt.strftime("%b")
    d["year_month"] = d.full_date.dt.strftime("%Y-%m")
    d["year_month_label"] = d.full_date.dt.strftime("%b %Y")
    d["week_start"] = (d.full_date - pd.to_timedelta(d.full_date.dt.day_of_week, unit="D"))
    d["day_name"] = d.full_date.dt.strftime("%A")
    d["wave"] = np.where(d.full_date < pd.Timestamp("2020-03-01"), "Pre-wave",
                         np.where(d.full_date < wave_split, "Wave 1", "Wave 2"))
    return d


def clean_states(states_dim):
    s = pd.read_csv(RAW / "states.csv")
    n_raw = len(s)
    s["Date"] = pd.to_datetime(s["Date"], format="%Y-%m-%d", errors="coerce")
    nat = s[s.State == "India"].copy()
    s = s[s.State != "India"]
    rule("R01", "National 'India' rows mixed with state rows", "Moved to fact_india_reported", len(nat))
    name2code = dict(zip(states_dim.state_name, states_dim.state_code))
    s["state_code"] = s.State.map(name2code)
    bad = s[s.state_code.isna()]
    reject(bad, "unknown state name", "states.csv"); s = s[s.state_code.notna()]
    rule("R02", "State names not in the official list", "Rejected", len(bad))
    dup = s[s.duplicated(["Date", "state_code"], keep="first")]
    reject(dup, "duplicate state-date", "states.csv"); s = s.drop_duplicates(["Date", "state_code"], keep="first")
    rule("R03", "Duplicate (date, state) rows", "Kept first, rejected the rest", len(dup))
    out = s[(s.Date < START) | (s.Date >= END_EXCL) | s.Date.isna()]
    reject(out, "outside study window", "states.csv"); s = s[~s.index.isin(out.index)]
    rule("R04", "Dates outside 30-Jan-2020 <= date < 13-Aug-2021", "Rejected", len(out))

    # complete grid: every state x every date
    dates = pd.date_range(START, END_EXCL - pd.Timedelta(days=1))
    grid = pd.MultiIndex.from_product([states_dim.state_code, dates], names=["state_code", "Date"]).to_frame(index=False)
    g = grid.merge(s, on=["state_code", "Date"], how="left").sort_values(["state_code", "Date"])
    g["is_filled"] = np.where(g.Confirmed.isna(), "Y", "N")
    cols = ["Confirmed", "Recovered", "Deceased", "Other"]
    first = g[g.is_filled == "N"].groupby("state_code").Date.min()
    g["before_first"] = g.Date < g.state_code.map(first)
    # 'State Unassigned' disappears once its cases are allotted to states: 0 after its last report
    last_un = g[(g.state_code == "UN") & (g.is_filled == "N")].Date.max()
    g["un_after_last"] = (g.state_code == "UN") & (g.Date > last_un)
    for c in cols:
        g[c] = g.groupby("state_code")[c].ffill()
        g.loc[g.before_first | g.un_after_last, c] = 0
        g[c] = g[c].fillna(0)
    rule("R05", "State-days with no report (gaps and days before first case)",
         "Completed: 0 before first report, previous cumulative carried forward after it", (g.is_filled == "Y").sum())
    # tests
    g["tested_reported"] = g.Tested.notna()
    g["Tested"] = g.groupby("state_code").Tested.ffill()
    g["tested_filled"] = np.where(g.Tested.notna() & ~g.tested_reported, "Y", "N")
    rule("R07", "Missing test counts", "NULL before a state's first test figure; last value carried forward after it",
         int((~g.tested_reported).sum()))
    # daily values
    for c, new in [("Confirmed", "new_confirmed"), ("Recovered", "new_recovered"), ("Deceased", "new_deceased"),
                   ("Other", "new_other"), ("Tested", "new_tested")]:
        prev = g.groupby("state_code")[c].shift(1)
        g[new] = g[c] - prev.fillna(0 if c != "Tested" else np.nan)
    adj = (g[["new_confirmed", "new_recovered", "new_deceased", "new_other"]] < 0).any(axis=1)
    g["is_adjustment"] = np.where(adj, "Y", "N")
    for c in ["new_confirmed", "new_recovered", "new_deceased", "new_other"]:
        rule("R06", f"Cumulative went down ({c.replace('new_', '')})", "Kept as a negative daily value, flagged is_adjustment = Y",
             (g[c] < 0).sum())
    g["test_adjustment"] = np.where(g.new_tested < 0, "Y", "N")
    rule("R08", "Cumulative tests went down", "Flagged test_adjustment = Y; that week gets no positivity", (g.new_tested < 0).sum())
    un = g[(g.state_code == "UN") & (g.Confirmed != 0)]
    rule("R09", "'State Unassigned' cases (not yet allotted to a state)",
         "Kept as pseudo-state UN so totals reconcile; 0 after its last report (cases allotted to states)", len(un))

    bad_other = (g.Other < 0) | (g.Confirmed - g.Recovered - g.Deceased - g.Other < 0)
    g["is_inconsistent"] = np.where(bad_other, "Y", "N")
    rule("R17", "Source 'other' count negative or larger than the open cases (HP Mar-2020, KL Jun-2020)",
         "Kept as reported (they reconcile with the national total), flagged is_inconsistent = Y", bad_other.sum())

    g["date_key"] = g.Date.dt.strftime("%Y%m%d").astype(int)
    fact = pd.DataFrame({
        "date_key": g.date_key, "state_code": g.state_code,
        "confirmed_cum": g.Confirmed.astype("int64"), "recovered_cum": g.Recovered.astype("int64"),
        "deceased_cum": g.Deceased.astype("int64"), "other_cum": g.Other.astype("int64"),
        "tested_cum": g.Tested.astype("Int64"),
        "new_confirmed": g.new_confirmed.astype("int64"), "new_recovered": g.new_recovered.astype("int64"),
        "new_deceased": g.new_deceased.astype("int64"), "new_other": g.new_other.astype("int64"),
        "new_tested": g.new_tested.astype("Int64"),
        "is_filled": g.is_filled, "tested_filled": g.tested_filled,
        "is_adjustment": g.is_adjustment, "test_adjustment": g.test_adjustment,
        "is_inconsistent": g.is_inconsistent,
    })
    nat["date_key"] = nat.Date.dt.strftime("%Y%m%d").astype(int)
    nat = nat[(nat.Date >= START) & (nat.Date < END_EXCL)]
    nat_out = nat.rename(columns={"Confirmed": "confirmed_cum", "Recovered": "recovered_cum", "Deceased": "deceased_cum",
                                  "Other": "other_cum", "Tested": "tested_cum_icmr"})[
        ["date_key", "confirmed_cum", "recovered_cum", "deceased_cum", "other_cum", "tested_cum_icmr"]]
    nat_out["tested_cum_icmr"] = nat_out.tested_cum_icmr.astype("Int64")
    return fact, nat_out, n_raw


def clean_vaccination(states_dim):
    v = pd.read_csv(RAW / "cowin_vaccine_data_statewise.csv")
    v["date"] = pd.to_datetime(v["Updated On"], format="%d/%m/%Y", errors="coerce")
    rule("R10", "Vaccination dates written DD/MM/YYYY", "Parsed with an explicit format", v.date.notna().sum())
    nat = v[v.State == "India"]; v = v[v.State != "India"]
    rule("R11", "National 'India' vaccination rows", "Separated (state rows are summed instead)", len(nat))
    name2code = dict(zip(states_dim.state_name, states_dim.state_code))
    v["state_code"] = v.State.map(name2code)
    bad = v[v.state_code.isna()]; reject(bad, "unknown state name", "cowin"); v = v[v.state_code.notna()]
    out = v[(v.date < START) | (v.date >= END_EXCL)]
    reject(out, "outside study window", "cowin"); v = v[~v.index.isin(out.index)]
    rule("R12", "Vaccination rows after 12-Aug-2021", "Rejected (outside window)", len(out))
    m = {"Total Doses Administered": "total_doses_cum", "First Dose Administered": "first_dose_cum",
         "Second Dose Administered": "second_dose_cum", "Male (Doses Administered)": "male_doses_cum",
         "Female (Doses Administered)": "female_doses_cum", "Transgender (Doses Administered)": "transgender_doses_cum",
         "Covaxin (Doses Administered)": "covaxin_cum", "CoviShield (Doses Administered)": "covishield_cum",
         "Sputnik V (Doses Administered)": "sputnik_cum", "Sites": "sites"}
    v = v.rename(columns=m)[["date", "state_code"] + list(m.values())].sort_values(["state_code", "date"])
    last_report = v[v.total_doses_cum.notna()].date.max()          # 11-Aug-2021: nothing was published after it
    tail = v[v.date > last_report]
    reject(tail, "no vaccination figure published for any state on this date", "cowin")
    v = v[v.date <= last_report].copy()
    rule("R12", "Blank vaccination rows after the last published day (12-Aug-2021)", "Rejected; vaccination series ends 11-Aug-2021", len(tail))
    blank = v.total_doses_cum.isna()
    v["is_filled"] = np.where(blank, "Y", "N")
    sp = v.sputnik_cum.isna() & ~blank
    for c in m.values():
        v[c] = v.groupby("state_code")[c].ffill()
    rule("R13", "Blank vaccination reports", "Cumulative carried forward, flagged is_filled = Y", blank.sum())
    v["sputnik_cum"] = v.sputnik_cum.fillna(0)
    rule("R14", "Sputnik V blank before roll-out", "Set to 0", sp.sum())
    v = v.fillna(0)
    # one-day dips: a cumulative value lower than the day before that is fully restored the next day is a typo
    v["is_corrected"] = "N"
    dose_cols = [c for c in m.values() if c != "sites"]
    for _ in range(3):                                   # repeat in case two dips touch
        g = v.groupby("state_code").total_doses_cum
        prev, nxt = g.shift(1), g.shift(-1)
        dip = (v.total_doses_cum < prev) & (nxt >= prev)
        if not dip.any():
            break
        for c in dose_cols:
            v.loc[dip, c] = v.groupby("state_code")[c].shift(1)[dip]
        v.loc[dip, "is_corrected"] = "Y"
    rule("R18", "One-day dips in cumulative doses (value falls, then is fully restored the next day; e.g. J&K 10-Aug-2021 -6.59 million)",
         "Replaced by the previous day's cumulative, flagged is_corrected = Y", (v.is_corrected == "Y").sum())
    v["new_doses"] = v.groupby("state_code").total_doses_cum.diff().fillna(v.total_doses_cum)
    v["is_adjustment"] = np.where(v.new_doses < 0, "Y", "N")
    rule("R15", "Vaccination cumulative went down", "Kept as negative daily value, flagged", (v.new_doses < 0).sum())
    v["date_key"] = v.date.dt.strftime("%Y%m%d").astype(int)
    cols = ["date_key", "state_code"] + list(m.values()) + ["new_doses", "is_filled", "is_adjustment", "is_corrected"]
    for c in list(m.values()) + ["new_doses"]:
        v[c] = v[c].astype("int64")
    natv = nat[(nat.date >= START) & (nat.date < END_EXCL)]
    return v[cols], natv


def clean_world():
    """OWID now carries WHO figures as weekly totals posted on Sundays (the other days are 0)."""
    w = pd.read_csv(RAW / "owid_selected.csv", parse_dates=["date"])
    w = w[(w.date >= START) & (w.date < END_EXCL)].copy()
    sundays = w.date.dt.day_of_week == 6
    last_sunday = w.date[sundays].max()                       # 8-Aug-2021: last complete week in the window
    off = w[~sundays | (w.date > last_sunday)]
    w = w[sundays & (w.date <= last_sunday)].copy()
    blanks = w[["new_cases", "new_deaths"]].isna().any(axis=1).sum()
    w[["new_cases", "new_deaths", "total_cases", "total_deaths"]] = w[["new_cases", "new_deaths", "total_cases", "total_deaths"]].fillna(0)
    rule("R16", "World data (WHO via OWID) is weekly: totals posted on Sundays, 0 on other days",
         f"Kept the {w.date.nunique()} Sunday week-ending rows x 6 locations; dropped the in-between zero rows", len(off))
    w["week_end_key"] = w.date.dt.strftime("%Y%m%d").astype(int)
    out = w[["week_end_key", "location", "new_cases", "new_deaths", "total_cases", "total_deaths"]].rename(
        columns={"location": "country", "new_cases": "weekly_cases", "new_deaths": "weekly_deaths"})
    for c in ["weekly_cases", "weekly_deaths", "total_cases", "total_deaths"]:
        out[c] = out[c].astype("int64")
    return out


def main():
    CLEAN.mkdir(parents=True, exist_ok=True); REP.mkdir(exist_ok=True)
    states_dim, national_pop = dims()
    fact, nat, n_raw = clean_states(states_dim)
    # wave split = lowest national 7-day average between the two peaks (Sep-2020 and May-2021)
    daily = fact.groupby("date_key").new_confirmed.sum()
    daily.index = pd.to_datetime(daily.index.astype(str))
    avg7 = daily.rolling(7).mean()
    between = avg7["2020-10-01":"2021-04-01"]
    wave_split = between.idxmin() + pd.Timedelta(days=1)
    dd = date_dim(wave_split)
    vac, natv = clean_vaccination(states_dim)
    world = clean_world()
    # reconciliation: states (incl. Unassigned) vs reported national figure, every date
    tot = fact.groupby("date_key")[["confirmed_cum", "recovered_cum", "deceased_cum"]].sum()
    chk = tot.join(nat.set_index("date_key")[["confirmed_cum", "recovered_cum", "deceased_cum"]].add_suffix("_nat"), how="inner")
    match = (chk.confirmed_cum == chk.confirmed_cum_nat) & (chk.recovered_cum == chk.recovered_cum_nat) & (chk.deceased_cum == chk.deceased_cum_nat)
    rec = pd.DataFrame({"dates_compared": [len(chk)], "dates_matching": [int(match.sum())],
                        "last_date_match": [bool(match.iloc[-1])], "wave_split": [wave_split.date().isoformat()],
                        "national_population": [national_pop]})
    rec.to_csv(REP / "reconciliation.csv", index=False)

    states_dim.to_csv(CLEAN / "dim_state.csv", index=False)
    dd.assign(full_date=dd.full_date.dt.date, week_start=dd.week_start.dt.date).to_csv(CLEAN / "dim_date.csv", index=False)
    fact.to_csv(CLEAN / "fact_covid_daily.csv", index=False)
    vac.to_csv(CLEAN / "fact_vaccination.csv", index=False)
    nat.to_csv(CLEAN / "fact_india_reported.csv", index=False)
    world.to_csv(CLEAN / "fact_world_weekly.csv", index=False)
    pd.DataFrame(rejected, columns=["source", "reason", "row"]).to_csv(CLEAN / "rejected_rows.csv", index=False)
    pd.DataFrame(log).to_csv(REP / "data_quality_log.csv", index=False)
    print(f"states.csv raw rows {n_raw:,} -> state-day fact rows {len(fact):,} "
          f"({len(states_dim)} states/UTs incl. Unassigned x {fact.date_key.nunique()} days)")
    print(f"vaccination rows {len(vac):,}; world rows {len(world):,}; rejected {len(rejected)}")
    print(f"wave split {wave_split.date()}; reconciliation {int(match.sum())}/{len(chk)} dates match the national row")
    print(pd.DataFrame(log).to_string(index=False))


if __name__ == "__main__":
    main()
