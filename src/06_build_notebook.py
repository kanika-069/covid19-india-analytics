"""06_build_notebook.py - build and execute notebooks/COVID19_India_Analysis.ipynb from the clean data."""
from pathlib import Path
import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

ROOT = Path(__file__).resolve().parents[1]
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
    md("# COVID-19 India: Pandemic Analytics and Alert Dashboard\n**Kanika Singh** | Roll No. 2500320100606 | CSE 21 | ABES Engineering College | Project 15 (Healthcare)\n\n"
       "Real public data: covid19india.org archive (state-wise cases, recoveries, deaths, tests; CoWIN vaccination) and WHO weekly "
       "figures via Our World in Data. Study window 30-Jan-2020 to 12-Aug-2021."),
    code("import json, pandas as pd\nfrom pathlib import Path\nfrom IPython.display import Image, display, Markdown\n"
         "ROOT = Path('..'); C = ROOT/'data'/'clean'; R = ROOT/'reports'\n"
         "f = pd.read_csv(C/'fact_covid_daily.csv'); s = pd.read_csv(C/'dim_state.csv'); v = pd.read_csv(C/'fact_vaccination.csv')\n"
         "k = json.loads((R/'kpis.json').read_text())\nf.shape, s.shape, v.shape"),
    md("## 1. Data quality\nEvery rule, what it fixed and how many rows it touched (from `src/02_clean_data.py`)."),
    code("pd.read_csv(R/'data_quality_log.csv')"),
    code("pd.read_csv(R/'reconciliation.csv')"),
    md("## 2. Headline KPIs"),
    code("pd.Series({x: k[x] for x in ['confirmed','recovered','deaths','active','cfr_pct','recovery_pct','overall_positivity_pct',"
         "'peak_day','peak_day_cases','peak_7d_avg','doses_total','pct_pop_one_dose','pct_pop_two_doses']}).to_frame('value')"),
    md("## 3. National trend and waves"),
    code("display(Image(R/'charts'/'01_india_daily_cases.png')); display(Image(R/'charts'/'02_india_daily_deaths.png'))"),
    code("pd.read_csv(sorted((R/'sql_results').glob('Q07_*.csv'))[0])"),
    md("## 4. States"),
    code("display(Image(R/'charts'/'03_cases_per_million_by_state.png')); display(Image(R/'charts'/'04_cfr_by_state.png'))"),
    code("pd.read_csv(sorted((R/'sql_results').glob('Q09_*.csv'))[0])"),
    md("## 5. Weekly risk alerts (PL/SQL `PKG_COVID_ALERT`)\nLOW <= 5% positivity, MODERATE > 5% to 10%, HIGH > 10%; SURGE = cases at least 1.5x the previous week and at least 500."),
    code("display(Image(R/'charts'/'05_weekly_risk_heatmap.png'))\npd.read_csv(sorted((R/'sql_results').glob('Q15_*.csv'))[0])"),
    md("## 6. Vaccination"),
    code("display(Image(R/'charts'/'06_vaccination_progress.png')); display(Image(R/'charts'/'07_vaccination_coverage_by_state.png'))"),
    code("pd.read_csv(sorted((R/'sql_results').glob('Q11_*.csv'))[0])"),
    md("## 7. India and the world"),
    code("display(Image(R/'charts'/'08_india_vs_world.png'))\npd.read_csv(sorted((R/'sql_results').glob('Q12_*.csv'))[0])"),
    md("## 8. Insights"),
    code("display(Markdown((R/'eda_insights.md').read_text()))"),
    md("## 9. Tests"),
    code("t = pd.read_csv(R/'test_results.csv'); t.groupby(['group','result']).size().unstack(fill_value=0)"),
]
nb = nbf.v4.new_notebook(); nb.cells = cells
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
out = ROOT / "notebooks" / "COVID19_India_Analysis.ipynb"
out.parent.mkdir(exist_ok=True)
ExecutePreprocessor(timeout=300, kernel_name="python3").preprocess(nb, {"metadata": {"path": str(out.parent)}})
nbf.write(nb, out)
print("Wrote", out.relative_to(ROOT))
