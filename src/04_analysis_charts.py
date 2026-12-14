"""04_analysis_charts.py - KPIs, 8 charts and written insights from the clean tables.

Outputs reports/kpis.json, reports/charts/01..08_*.png, reports/eda_insights.md
"""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.colors import ListedColormap
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
C, REP = ROOT / "data" / "clean", ROOT / "reports"
CH = REP / "charts"
BLUE, ORANGE, GREY, DARK = "#257de0", "#f47230", "#9aa3ad", "#1b64be"
RISK = {"LOW": "#0aac23", "MODERATE": "#fbb315", "HIGH": "#dc3c3d", "NO_TEST_DATA": "#e3e7ee"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#eceff3", "grid.linewidth": 0.8, "axes.axisbelow": True,
                     "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlelocation": "left"})


def lakh_crore(n):
    n = float(n)
    if abs(n) >= 1e7:
        return f"{n / 1e7:.2f} crore"
    if abs(n) >= 1e5:
        return f"{n / 1e5:.2f} lakh"
    return f"{n:,.0f}"


def load():
    f = pd.read_csv(C / "fact_covid_daily.csv")
    s = pd.read_csv(C / "dim_state.csv")
    d = pd.read_csv(C / "dim_date.csv", parse_dates=["full_date"])
    v = pd.read_csv(C / "fact_vaccination.csv")
    w = pd.read_csv(C / "fact_world_weekly.csv")
    st = pd.read_csv(REP / "state_week_status.csv")
    return f, s, d, v, w, st


def main():
    CH.mkdir(parents=True, exist_ok=True)
    f, s, d, v, w, st = load()
    nat = f.groupby("date_key")[["new_confirmed", "new_deceased", "new_recovered", "confirmed_cum", "recovered_cum",
                                 "deceased_cum", "other_cum"]].sum().reset_index().merge(d[["date_key", "full_date", "wave"]], on="date_key")
    nat["avg7"] = nat.new_confirmed.rolling(7).mean()
    nat["deaths7"] = nat.new_deceased.rolling(7).mean()
    last = nat.iloc[-1]
    latest = f[f.date_key == f.date_key.max()].merge(s, on="state_code")
    latest = latest[latest.state_code != "UN"].copy()
    latest["cases_pm"] = latest.confirmed_cum / latest.population * 1e6
    latest["deaths_pm"] = latest.deceased_cum / latest.population * 1e6
    latest["cfr"] = latest.deceased_cum / latest.confirmed_cum * 100
    tested = latest.tested_cum.sum()
    vlast = v[v.date_key == v.date_key.max()].merge(s, on="state_code")
    vlast["pct_one"] = vlast.first_dose_cum / vlast.population * 100
    natpop = int(pd.read_csv(REP / "reconciliation.csv").national_population.iloc[0])
    waves = nat.groupby("wave").agg(cases=("new_confirmed", "sum"), deaths=("new_deceased", "sum"),
                                    peak=("avg7", "max"), first=("full_date", "min"), last=("full_date", "max"))
    peak_day = nat.loc[nat.new_confirmed.idxmax()]
    peak7 = nat.loc[nat.avg7.idxmax()]
    deaths_peak = nat.loc[nat.deaths7.idxmax()]
    ws = st[st.risk_level != "NO_TEST_DATA"]
    vd = v.groupby("date_key").new_doses.sum()
    kpis = {
        "window": "30-Jan-2020 to 12-Aug-2021 (vaccination 16-Jan-2021 to 11-Aug-2021)",
        "confirmed": int(last.confirmed_cum), "recovered": int(last.recovered_cum), "deaths": int(last.deceased_cum),
        "active": int(last.confirmed_cum - last.recovered_cum - last.deceased_cum - last.other_cum),
        "cfr_pct": round(last.deceased_cum / last.confirmed_cum * 100, 2),
        "recovery_pct": round(last.recovered_cum / last.confirmed_cum * 100, 2),
        "tests_state_sum": int(tested), "overall_positivity_pct": round(last.confirmed_cum / tested * 100, 2),
        "cases_per_million": round(last.confirmed_cum / natpop * 1e6, 1),
        "peak_day": str(peak_day.full_date.date()), "peak_day_cases": int(peak_day.new_confirmed),
        "peak_7d_date": str(peak7.full_date.date()), "peak_7d_avg": round(float(peak7.avg7), 1),
        "peak_deaths_7d_date": str(deaths_peak.full_date.date()), "peak_deaths_7d_avg": round(float(deaths_peak.deaths7), 1),
        "wave1_cases": int(waves.loc["Wave 1", "cases"]), "wave2_cases": int(waves.loc["Wave 2", "cases"]),
        "wave1_deaths": int(waves.loc["Wave 1", "deaths"]), "wave2_deaths": int(waves.loc["Wave 2", "deaths"]),
        "wave1_peak_7d": round(float(waves.loc["Wave 1", "peak"]), 1), "wave2_peak_7d": round(float(waves.loc["Wave 2", "peak"]), 1),
        "wave2_start": str(waves.loc["Wave 2", "first"].date()),
        "top_state_cases": latest.sort_values("confirmed_cum").iloc[-1].state_name,
        "top_state_cases_n": int(latest.confirmed_cum.max()),
        "top_state_deaths": latest.sort_values("deceased_cum").iloc[-1].state_name,
        "top_state_deaths_n": int(latest.deceased_cum.max()),
        "maharashtra_death_share_pct": round(latest.loc[latest.state_code == "MH", "deceased_cum"].iloc[0] / last.deceased_cum * 100, 2),
        "doses_total": int(vlast.total_doses_cum.sum()), "doses_first": int(vlast.first_dose_cum.sum()),
        "doses_second": int(vlast.second_dose_cum.sum()),
        "pct_pop_one_dose": round(vlast.first_dose_cum.sum() / natpop * 100, 2),
        "pct_pop_two_doses": round(vlast.second_dose_cum.sum() / natpop * 100, 2),
        "covishield_pct": round(vlast.covishield_cum.sum() / vlast.total_doses_cum.sum() * 100, 2),
        "female_dose_pct": round(vlast.female_doses_cum.sum() / (vlast.male_doses_cum.sum() + vlast.female_doses_cum.sum() + vlast.transgender_doses_cum.sum()) * 100, 2),
        "busiest_vaccination_day": str(pd.to_datetime(str(vd.idxmax())).date()), "busiest_vaccination_doses": int(vd.max()),
        "state_weeks": int(len(st)), "weeks_high": int((st.risk_level == "HIGH").sum()),
        "weeks_moderate": int((st.risk_level == "MODERATE").sum()), "weeks_low": int((st.risk_level == "LOW").sum()),
        "weeks_no_test_data": int((st.risk_level == "NO_TEST_DATA").sum()), "surge_weeks": int((st.surge_flag == "Y").sum()),
        "alerts": int(((st.risk_level.isin(["HIGH", "MODERATE"])).sum() + (st.surge_flag == "Y").sum())),
        "high_last_week_states": st[(st.week_start == st.week_start.max()) & (st.risk_level == "HIGH")].state_code.tolist(),
        "national_population_2021": natpop,
    }
    (REP / "kpis.json").write_text(json.dumps(kpis, indent=2))

    def wave_band(ax):
        ws2 = pd.Timestamp(kpis["wave2_start"])
        ax.axvspan(pd.Timestamp("2020-03-01"), ws2, color="#eef3fb", zorder=0)
        ax.axvspan(ws2, nat.full_date.max(), color="#fdf0e8", zorder=0)
        ax.text(pd.Timestamp("2020-03-05"), 0.97, "Wave 1", color=DARK, fontsize=9, transform=ax.get_xaxis_transform(), va="top")
        ax.text(ws2 + pd.Timedelta(days=4), 0.97, "Wave 2", color="#b4501b", fontsize=9, transform=ax.get_xaxis_transform(), va="top")
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))

    # 1 national daily cases
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.bar(nat.full_date, nat.new_confirmed.clip(lower=0), color="#c7dcf5", width=1, label="Daily new cases")
    ax.plot(nat.full_date, nat.avg7, color=BLUE, lw=2, label="7-day average")
    ax.yaxis.set_major_locator(plt.MultipleLocator(100000))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x / 1e5:.0f} lakh" if x else "0"))
    ax.set_title("India: daily new COVID-19 cases"); ax.set_ylabel("cases per day")
    wave_band(ax)
    ax.annotate(f"Peak {kpis['peak_day_cases']:,}\n{pd.Timestamp(kpis['peak_day']):%d %b %Y}", xy=(pd.Timestamp(kpis["peak_day"]), kpis["peak_day_cases"]),
                xytext=(-135, -45), textcoords="offset points", fontsize=9, arrowprops=dict(arrowstyle="-", color=GREY))
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, 0.88), frameon=False)
    fig.tight_layout(); fig.savefig(CH / "01_india_daily_cases.png", dpi=150); plt.close(fig)

    # 2 deaths
    fig, ax = plt.subplots(figsize=(10, 3.6))
    ax.plot(nat.full_date, nat.deaths7, color=ORANGE, lw=2)
    ax.set_title("India: daily deaths, 7-day average"); ax.set_ylabel("deaths per day")
    wave_band(ax)
    fig.tight_layout(); fig.savefig(CH / "02_india_daily_deaths.png", dpi=150); plt.close(fig)

    # 3 cases per million by state
    top = latest.sort_values("cases_pm", ascending=True).tail(15)
    fig, ax = plt.subplots(figsize=(8, 5.2))
    ax.barh(top.state_name, top.cases_pm, color=BLUE, height=0.65)
    for y, val in enumerate(top.cases_pm):
        ax.text(val, y, f" {val:,.0f}", va="center", fontsize=8.5)
    ax.set_title("Confirmed cases per million people (top 15)"); ax.grid(axis="y", visible=False)
    ax.set_xlim(0, top.cases_pm.max() * 1.15)
    fig.tight_layout(); fig.savefig(CH / "03_cases_per_million_by_state.png", dpi=150); plt.close(fig)

    # 4 CFR
    big = latest[latest.confirmed_cum >= 100000].sort_values("cfr", ascending=True)
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh(big.state_name, big.cfr, color=[ORANGE if c >= kpis["cfr_pct"] else "#f9c3a6" for c in big.cfr], height=0.65)
    ax.axvline(kpis["cfr_pct"], color=GREY, ls="--", lw=1)
    ax.text(kpis["cfr_pct"], len(big) - 0.3, f" India {kpis['cfr_pct']}%", fontsize=8.5, color="#555")
    for y, val in enumerate(big.cfr):
        ax.text(val, y, f" {val:.2f}%", va="center", fontsize=8)
    ax.set_title("Case fatality rate by state (states with 1 lakh+ cases)"); ax.grid(axis="y", visible=False)
    ax.set_xlim(0, big.cfr.max() * 1.18)
    fig.tight_layout(); fig.savefig(CH / "04_cfr_by_state.png", dpi=150); plt.close(fig)

    # 5 risk heatmap (PL/SQL weekly status, Python mirror)
    order = ["LOW", "MODERATE", "HIGH", "NO_TEST_DATA"]
    piv = st.assign(k=st.risk_level.map({k: i for i, k in enumerate(order)})).pivot(index="state_code", columns="week_start", values="k")
    names = s.set_index("state_code").state_name
    piv = piv.loc[piv.apply(lambda r: (r == 2).sum(), axis=1).sort_values(ascending=False).index]
    fig, ax = plt.subplots(figsize=(11, 7.6))
    cmap = ListedColormap([RISK[k] for k in order])
    ax.imshow(piv.values, aspect="auto", cmap=cmap, vmin=-0.5, vmax=3.5, interpolation="nearest")
    ax.set_yticks(range(len(piv))); ax.set_yticklabels([names[c] for c in piv.index], fontsize=7.5)
    cols = list(piv.columns); ticks = [i for i, c in enumerate(cols) if c.endswith(("-01", "-02", "-03", "-04", "-05", "-06", "-07")) and int(c[8:]) <= 7]
    ax.set_xticks(ticks); ax.set_xticklabels([pd.Timestamp(cols[i]).strftime("%b %y") for i in ticks], fontsize=8, rotation=0)
    ax.grid(False)
    for k in order:
        ax.bar(0, 0, color=RISK[k], label={"NO_TEST_DATA": "No test data"}.get(k, k.title()))
    ax.legend(ncol=4, loc="upper left", bbox_to_anchor=(0, 1.06), frameon=False, fontsize=8.5)
    ax.set_title("Weekly test-positivity risk by state (PL/SQL rule: >5% moderate, >10% high)", pad=26)
    fig.tight_layout(); fig.savefig(CH / "05_weekly_risk_heatmap.png", dpi=150); plt.close(fig)

    # 6 vaccination progress
    vn = v.groupby("date_key")[["first_dose_cum", "second_dose_cum"]].sum().reset_index()
    vn["date"] = pd.to_datetime(vn.date_key.astype(str))
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ax.plot(vn.date, vn.first_dose_cum / 1e7, color=BLUE, lw=2, label="At least one dose")
    ax.plot(vn.date, vn.second_dose_cum / 1e7, color=DARK, lw=2, ls="--", label="Two doses")
    ax.set_ylabel("people (crore)"); ax.set_title("Vaccination progress, all states")
    ax.text(vn.date.iloc[-1], vn.first_dose_cum.iloc[-1] / 1e7, f" {vn.first_dose_cum.iloc[-1] / 1e7:.1f} cr", va="center", fontsize=9, color=BLUE)
    ax.text(vn.date.iloc[-1], vn.second_dose_cum.iloc[-1] / 1e7, f" {vn.second_dose_cum.iloc[-1] / 1e7:.1f} cr", va="center", fontsize=9, color=DARK)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y")); ax.legend(frameon=False, loc="upper left")
    fig.tight_layout(); fig.savefig(CH / "06_vaccination_progress.png", dpi=150); plt.close(fig)

    # 7 vaccination coverage by state
    vc = vlast.sort_values("pct_one", ascending=True)
    fig, ax = plt.subplots(figsize=(8, 8))
    ax.barh(vc.state_name, vc.pct_one, color=BLUE, height=0.65)
    ax.axvline(kpis["pct_pop_one_dose"], color=GREY, ls="--", lw=1)
    ax.text(kpis["pct_pop_one_dose"], -1.2, f"India {kpis['pct_pop_one_dose']}%", fontsize=8.5, color="#555", ha="center")
    ax.set_title("Share of population with at least one dose (11-Aug-2021)"); ax.set_xlabel("% of population")
    ax.grid(axis="y", visible=False); ax.tick_params(axis="y", labelsize=7.5)
    fig.tight_layout(); fig.savefig(CH / "07_vaccination_coverage_by_state.png", dpi=150); plt.close(fig)

    # 8 India vs world, deaths per 100 cases and 7-day new cases (small multiples, one axis each)
    w["date"] = pd.to_datetime(w.week_end_key.astype(str))
    cs = ["India", "United States", "Brazil", "United Kingdom", "Russia"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [2.2, 1]})
    pal = {"India": BLUE, "United States": "#7a5af5", "Brazil": "#0aac23", "United Kingdom": ORANGE, "Russia": GREY}
    for c in cs:
        x = w[w.country == c].sort_values("date")
        axes[0].plot(x.date, x.weekly_cases / 7 / 1e3, color=pal[c], lw=2 if c == "India" else 1.3, label=c)
    axes[0].set_title("New cases per day, weekly average (thousands)"); axes[0].legend(frameon=False, fontsize=8)
    axes[0].xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    tot = w[w.country.isin(cs + ["World"])].groupby("country")[["weekly_cases", "weekly_deaths"]].sum()
    tot["dpc"] = tot.weekly_deaths / tot.weekly_cases * 100
    tot = tot.sort_values("dpc")
    axes[1].barh(tot.index, tot.dpc, color=[BLUE if c == "India" else "#c7dcf5" for c in tot.index], height=0.6)
    for y, val in enumerate(tot.dpc):
        axes[1].text(val, y, f" {val:.2f}", va="center", fontsize=8.5)
    axes[1].set_title("Deaths per 100 cases"); axes[1].grid(axis="y", visible=False); axes[1].set_xlim(0, tot.dpc.max() * 1.25)
    fig.tight_layout(); fig.savefig(CH / "08_india_vs_world.png", dpi=150); plt.close(fig)

    # insights
    q = st.copy(); q["month"] = q.week_start.str[:7]
    worst_month = q[q.risk_level == "HIGH"].groupby("month").state_code.nunique().idxmax()
    worst_n = q[q.risk_level == "HIGH"].groupby("month").state_code.nunique().max()
    hi = st[st.risk_level == "HIGH"].groupby("state_code").size().sort_values(ascending=False)
    lines = [
        "# EDA insights (generated by src/04_analysis_charts.py)", "",
        f"- **Scale.** {kpis['confirmed']:,} confirmed cases ({lakh_crore(kpis['confirmed'])}) and {kpis['deaths']:,} deaths by 12-Aug-2021; "
        f"case fatality rate {kpis['cfr_pct']}%, recovery rate {kpis['recovery_pct']}%.",
        f"- **Second wave dominated.** Wave 2 (from {kpis['wave2_start']}) brought {kpis['wave2_cases']:,} cases in six months, "
        f"{kpis['wave2_cases'] / kpis['wave1_cases']:.2f} times wave 1, and a 7-day peak of {kpis['peak_7d_avg']:,.0f} a day "
        f"({kpis['peak_7d_avg'] / kpis['wave1_peak_7d']:.1f} times the wave-1 peak). Single-day record: {kpis['peak_day_cases']:,} on {kpis['peak_day']}.",
        f"- **Deaths lagged cases.** The 7-day average of deaths peaked on {kpis['peak_deaths_7d_date']} ({kpis['peak_deaths_7d_avg']:,.0f} a day), "
        f"{(pd.Timestamp(kpis['peak_deaths_7d_date']) - pd.Timestamp(kpis['peak_7d_date'])).days} days after cases. The single worst day for deaths, "
        f"{nat.loc[nat.new_deceased.idxmax()].full_date:%d-%b-%Y} ({int(nat.new_deceased.max()):,}), came later still because Bihar added backlog deaths that day.",
        f"- **Maharashtra** had the most cases ({kpis['top_state_cases_n']:,}) and {kpis['maharashtra_death_share_pct']}% of all deaths. "
        f"Per million people, small UTs and Kerala/Goa lead: {', '.join(latest.sort_values('cases_pm', ascending=False).state_name.head(3))}.",
        f"- **Testing.** States reported {kpis['tests_state_sum']:,} tests; overall positivity {kpis['overall_positivity_pct']}%. "
        f"{kpis['weeks_high']} of {kpis['state_weeks']} state-weeks were HIGH (>10%), most in {worst_month} ({worst_n} states).",
        f"- **Still high at the end.** In the week of 2-Aug-2021 these were HIGH: {', '.join(names[c] for c in kpis['high_last_week_states'])}.",
        f"- **Most HIGH weeks:** {', '.join(f'{names[c]} ({n})' for c, n in hi.head(5).items())}.",
        f"- **Vaccination.** {kpis['doses_total']:,} doses by 11-Aug-2021; {kpis['pct_pop_one_dose']}% of people had at least one dose and "
        f"{kpis['pct_pop_two_doses']}% two. Covishield was {kpis['covishield_pct']}% of doses; women received {kpis['female_dose_pct']}%. "
        f"Busiest day: {kpis['busiest_vaccination_day']} ({kpis['busiest_vaccination_doses']:,} doses), the first day of the June 2021 policy.",
        f"- **India vs world.** Inside the window India reported fewer deaths per 100 cases than the world average (chart 8), "
        "but under-counting of both cases and deaths limits that comparison.",
        "", "All figures are reported counts from public sources; they understate true infections and deaths.",
    ]
    (REP / "eda_insights.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({k: kpis[k] for k in ["confirmed", "deaths", "cfr_pct", "peak_day", "peak_day_cases", "doses_total",
                                           "pct_pop_one_dose", "weeks_high", "surge_weeks"]}, indent=1))
    print("charts:", sorted(p.name for p in CH.glob("*.png")))


if __name__ == "__main__":
    main()
