"""05_export_powerbi.py - model-ready tables for Power BI.

Writes powerbi/data/*.csv (for Power BI Desktop) and powerbi/COVID19_India_PowerBI.xlsx
(one sheet per table, each an Excel table) for Power BI Service / Power Query Online.
"""
from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

ROOT = Path(__file__).resolve().parents[1]
C, R, PB = ROOT / "data" / "clean", ROOT / "reports", ROOT / "powerbi"


def tables():
    d = pd.read_csv(C / "dim_date.csv")
    s = pd.read_csv(C / "dim_state.csv")
    f = pd.read_csv(C / "fact_covid_daily.csv")
    f["active_cum"] = f.confirmed_cum - f.recovered_cum - f.deceased_cum - f.other_cum
    v = pd.read_csv(C / "fact_vaccination.csv")
    w = pd.read_csv(C / "fact_world_weekly.csv")
    st = pd.read_csv(R / "oracle_state_week_status.csv") if (R / "oracle_state_week_status.csv").exists() else pd.read_csv(R / "state_week_status.csv")
    st = st[["state_code", "week_start_key", "weekly_cases", "prev_week_cases", "weekly_tests", "positivity_pct", "risk_level", "surge_flag"]]
    return {"dim_date": d, "dim_state": s, "fact_covid_daily": f, "fact_vaccination": v,
            "fact_world_weekly": w, "state_week_status": st}


def main():
    (PB / "data").mkdir(parents=True, exist_ok=True)
    t = tables()
    wb = Workbook(); wb.remove(wb.active)
    for name, df in t.items():
        df.to_csv(PB / "data" / f"{name}.csv", index=False)
        ws = wb.create_sheet(name)
        ws.append(list(df.columns))
        for row in df.astype(object).where(pd.notna(df), None).itertuples(index=False):
            ws.append(list(row))
        ref = f"A1:{get_column_letter(df.shape[1])}{len(df) + 1}"
        tab = Table(displayName=f"t_{name}", ref=ref)
        tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(tab)
        print(f"  {name:20s} {len(df):>7,d} rows")
    wb.save(PB / "COVID19_India_PowerBI.xlsx")
    print("Wrote powerbi/data/*.csv and powerbi/COVID19_India_PowerBI.xlsx")


if __name__ == "__main__":
    main()
