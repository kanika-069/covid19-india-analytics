# COVID-19 India: Pandemic Analytics and Alert Dashboard

**Live dashboard:** https://himanshusingh412.github.io/covid19-india-analytics/

**Project 15 - Healthcare / Public Health** | B.Tech CSE (2nd year), ABES Engineering College
**Student:** Kanika Singh | Roll No. 2500320100606 | CSE 21

Real public COVID-19 data for every Indian state and union territory, from the first case (30 January 2020)
to 12 August 2021, is downloaded, cleaned with documented rules, stored in an Oracle star schema, analysed
with SQL, checked every week by a PL/SQL alert package, and shown in Power BI and a public web dashboard.
Every headline number is reconciled: the state totals equal the published national figure on all 533 dates,
and the PL/SQL output equals an independent Python implementation on all 2,844 state-weeks.

## Results (30-Jan-2020 to 12-Aug-2021)

| Measure | Value |
|---|---|
| Confirmed cases / deaths | 32,076,986 / 429,702 |
| Case fatality rate / recovery rate | 1.34% / 97.43% |
| Tests reported by states / overall positivity | 527,317,783 / 6.08% |
| Highest single day | 414,280 cases on 6-May-2021 |
| Highest 7-day average | 392,331 a day on 8-May-2021 (wave 1 peak: 93,277) |
| Wave 2 (from 12-Feb-2021) vs wave 1 | 21.2 million vs 10.9 million cases in about half the time |
| Most affected state | Maharashtra: 6,369,002 cases, 31.27% of all deaths |
| Vaccine doses by 11-Aug-2021 | 519,145,473 (30.31% of people one dose, 8.64% two) |
| Busiest vaccination day | 8,873,071 doses on 21-Jun-2021 |
| Weekly risk (PL/SQL) | 441 HIGH, 507 MODERATE, 1,439 LOW, 457 no test data, 267 surges |

Insights: [reports/eda_insights.md](reports/eda_insights.md) | Notebook: [notebooks/COVID19_India_Analysis.ipynb](notebooks/COVID19_India_Analysis.ipynb)

![Daily cases](reports/charts/01_india_daily_cases.png)
![Weekly risk heatmap](reports/charts/05_weekly_risk_heatmap.png)

## Reports and dashboards

| What | Link |
|---|---|
| 8-page project report (HCL format) | [docs/pdf/HCL_Project_Report_COVID19.pdf](docs/pdf/HCL_Project_Report_COVID19.pdf) |
| Complete submission (36 pages: report, data-quality log, all SQL results, tests, code) | [docs/pdf/Project_Submission_Complete.pdf](docs/pdf/Project_Submission_Complete.pdf) |
| Power BI report (2 pages) as PDF | [powerbi/COVID19_India_PowerBI_Dashboard.pdf](powerbi/COVID19_India_PowerBI_Dashboard.pdf) |
| Live web dashboard (public, clickable) | https://himanshusingh412.github.io/covid19-india-analytics/ |

The Power BI report **COVID-19 India Dashboard (Kanika Singh)** was built in Power BI Service on the semantic model
`COVID19_India_Model`, loaded from `powerbi/COVID19_India_PowerBI.xlsx`: 7 relationships and 19 DAX measures
(`powerbi/model_script.tmdl`), checked with a DAX query against the Oracle results. It lives in a private college
workspace where publish-to-web is disabled, so the public view is the screenshots, the PDF and the web dashboard.

![Power BI Overview](powerbi/screenshots/01_Overview.png)
![Power BI Alerts and Vaccination](powerbi/screenshots/02_Alerts_and_Vaccination.png)

## Data sources

| Source | What | Period |
|---|---|---|
| covid19india.org API archive (GitHub `covid19india/api`) | State-wise daily cumulative confirmed, recovered, deceased, other, tested | 30-Jan-2020 to 12-Aug-2021 |
| covid19india.org API archive | CoWIN state-wise vaccination (doses, first/second, gender, vaccine) | 16-Jan-2021 to 11-Aug-2021 |
| covid19india.org API archive (`v4/min/data.min.json`) | State population (MoHFW projection for 2021) | 2021 |
| Our World in Data (WHO COVID-19 data) | Weekly cases and deaths for India, USA, Brazil, UK, Russia, World | weeks ending 2-Feb-2020 to 8-Aug-2021 |

`src/01_download_data.py` downloads them and records the URL, size and SHA-256 of each file in
`data/raw/SOURCES.csv`. Reported counts understate true infections and deaths; the project analyses what was reported.

## Cleaning rules (full log: `reports/data_quality_log.csv`)

| Rule | Issue in the real data | Action | Rows |
|---|---|---|---|
| R01 | National 'India' rows mixed with state rows | Kept separately for reconciliation | 533 |
| R05 | State-days with no report | 0 before first report, cumulative carried forward after | 2,575 |
| R06 | Cumulative counts that go down (later corrections) | Kept as negative daily values, flagged | 166 |
| R07 | Missing test counts | NULL (never 0) before first test report, carried forward after | 3,314 |
| R08 | Test counts that go down | Flagged; that week gets no positivity | 23 |
| R09 | 'State Unassigned' cases | Kept as pseudo-state so totals reconcile; 0 after its last report | 61 |
| R10/R11 | Vaccination dates in DD/MM/YYYY; national rows | Explicit parsing; national rows separated | 7,845 / 212 |
| R12 | Vaccination rows after the last published day | Rejected (saved with reason) | 145 |
| R14 | Sputnik V blank before roll-out | Set to 0 | 4,501 |
| R16 | WHO world data is weekly (0 on six days of seven) | Kept the Sunday week-ending totals only | 2,886 dropped |
| R17 | 'Other' count negative or larger than open cases (HP Mar-2020, KL Jun-2020) | Kept as reported, flagged | 17 |
| R18 | One-day dips in cumulative doses (e.g. J&K 10-Aug-2021: -6.59 million, restored next day) | Replaced by previous day, flagged | 25 |

## PL/SQL weekly alerts (`plsql/`)

`PKG_COVID_ALERT` checks every state for every complete Monday-to-Sunday week:

| Rule | Result |
|---|---|
| test positivity <= 5% (WHO guidance) | LOW |
| more than 5% up to 10% | MODERATE alert |
| more than 10% | HIGH alert |
| no usable test figure for the week | NO_TEST_DATA |
| cases >= 1.5 x previous week and >= 500 | SURGE alert |

A compound trigger on `FACT_COVID_DAILY` validates every change (-20010 to -20012) and re-checks the affected
weeks automatically, so a late correction raises or removes alerts by itself. `plsql/04_test_alert_scenarios.sql`
runs 21 boundary and trigger scenarios (all pass) and rolls back.

## Run it

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
# .env holds ORACLE_HOST, ORACLE_PORT, ORACLE_SERVICE, ORACLE_SYS_PASSWORD, ORACLE_USER, ORACLE_PASSWORD (never committed)
.venv/bin/python src/00_create_oracle_user.py      # once
./run_pipeline.sh                                   # download, clean, Oracle, PL/SQL, charts, Power BI files, tests, notebook
```

Oracle: Oracle Database 23ai/26ai Free in Docker (`gvenzl/oracle-free`), SQLcl for scripts, python-oracledb for loading.
The full pipeline takes about 20 seconds; `tests/run_tests.py` runs 34 checks (all pass).

## Project structure

```
src/01_download_data.py        download public sources, record SHA-256
src/02_clean_data.py           18 cleaning rules -> data/clean/*.csv, reports/data_quality_log.csv
src/alert_engine.py            Python mirror of the PL/SQL alert rules
src/03_load_oracle.py          schema, bulk load, views, package, trigger, CHECK_ALL, 18 queries, PL/SQL tests
src/04_analysis_charts.py      KPIs, 8 charts, insights
src/05_export_powerbi.py       Power BI tables (CSV + Excel workbook)
src/06_build_notebook.py       executed analysis notebook
sql/schema.sql views.sql queries.sql
plsql/01_pkg_covid_alert.sql 02_trg_fact_covid_daily.sql 03_run_alert_check.sql 04_test_alert_scenarios.sql
tests/run_tests.py             34 automated checks -> reports/test_results.csv
powerbi/                       COVID19_India_PowerBI.xlsx, data/*.csv, dashboard screenshots and PDF
docs/                          report PDFs and the live web dashboard (index.html)
```
