-- queries.sql - business questions. Each query starts with a "-- Qnn: title" line;
-- src/03_load_oracle.py runs them one by one and saves reports/sql_results/Qnn_*.csv

-- Q01: National totals on 12-Aug-2021 (sum of states incl. Unassigned)
SELECT confirmed_cum AS confirmed, recovered_cum AS recovered, deceased_cum AS deaths, active_cum AS active,
       ROUND(deceased_cum / confirmed_cum * 100, 2) AS cfr_pct,
       ROUND(recovered_cum / confirmed_cum * 100, 2) AS recovery_pct
  FROM v_india_daily WHERE date_key = (SELECT MAX(date_key) FROM v_india_daily);

-- Q02: Top 10 states by confirmed cases
SELECT state_name, confirmed_cum, deceased_cum, cfr_pct
  FROM v_state_latest ORDER BY confirmed_cum DESC, state_name FETCH FIRST 10 ROWS ONLY;

-- Q03: Top 10 states by cases per million people
SELECT state_name, population, confirmed_cum, cases_per_million
  FROM v_state_latest ORDER BY cases_per_million DESC, state_name FETCH FIRST 10 ROWS ONLY;

-- Q04: Case fatality rate by state (states with at least 100,000 cases)
SELECT state_name, confirmed_cum, deceased_cum, cfr_pct, deaths_per_million
  FROM v_state_latest WHERE confirmed_cum >= 100000 ORDER BY cfr_pct DESC, state_name;

-- Q05: National new cases and deaths by month
SELECT d.year_month, SUM(f.new_confirmed) AS new_cases, SUM(f.new_deceased) AS new_deaths
  FROM fact_covid_daily f JOIN dim_date d ON d.date_key = f.date_key
 GROUP BY d.year_month ORDER BY d.year_month;

-- Q06: Single-day peak and 7-day-average peak (national)
SELECT 'Highest single day' AS measure, full_date, new_confirmed AS value FROM v_india_daily
 WHERE new_confirmed = (SELECT MAX(new_confirmed) FROM v_india_daily)
UNION ALL
SELECT 'Highest 7-day average', full_date, cases_7d_avg FROM v_india_daily
 WHERE cases_7d_avg = (SELECT MAX(cases_7d_avg) FROM v_india_daily)
UNION ALL
SELECT 'Most deaths in one day', full_date, new_deceased FROM v_india_daily
 WHERE new_deceased = (SELECT MAX(new_deceased) FROM v_india_daily);

-- Q07: Wave comparison
SELECT wave, first_day, last_day, cases, deaths, cfr_pct, peak_7d_avg, peak_date
  FROM v_wave_summary ORDER BY first_day;

-- Q08: Overall test positivity and tests per million by state
SELECT state_name, tested_cum, tests_per_million, positivity_pct
  FROM v_state_latest WHERE tested_cum IS NOT NULL ORDER BY positivity_pct DESC, state_name;

-- Q09: Region summary
SELECT region, COUNT(*) AS states, SUM(population) AS population, SUM(confirmed_cum) AS confirmed,
       SUM(deceased_cum) AS deaths,
       ROUND(SUM(confirmed_cum) / SUM(population) * 1e6, 1) AS cases_per_million,
       ROUND(SUM(deceased_cum) / SUM(confirmed_cum) * 100, 2) AS cfr_pct
  FROM v_state_latest GROUP BY region ORDER BY confirmed DESC;

-- Q10: Vaccination coverage by state on 11-Aug-2021 (last published day)
SELECT state_name, total_doses_cum, pct_pop_one_dose, pct_pop_two_doses, doses_per_100
  FROM v_vaccination_latest ORDER BY pct_pop_one_dose DESC, state_name;

-- Q11: Vaccine brand and gender split (all states, 11-Aug-2021)
SELECT SUM(total_doses_cum) AS total_doses, SUM(first_dose_cum) AS first_doses, SUM(second_dose_cum) AS second_doses,
       ROUND(SUM(covishield_cum) / SUM(total_doses_cum) * 100, 2) AS covishield_pct,
       ROUND(SUM(covaxin_cum)    / SUM(total_doses_cum) * 100, 2) AS covaxin_pct,
       ROUND(SUM(sputnik_cum)    / SUM(total_doses_cum) * 100, 2) AS sputnik_pct,
       ROUND(SUM(male_doses_cum)   / (SUM(male_doses_cum) + SUM(female_doses_cum) + SUM(transgender_doses_cum)) * 100, 2) AS male_pct,
       ROUND(SUM(female_doses_cum) / (SUM(male_doses_cum) + SUM(female_doses_cum) + SUM(transgender_doses_cum)) * 100, 2) AS female_pct
  FROM fact_vaccination WHERE date_key = (SELECT MAX(date_key) FROM fact_vaccination);

-- Q12: India vs other countries (WHO weekly totals, weeks ending 2-Feb-2020 to 8-Aug-2021)
SELECT country, SUM(weekly_cases) AS cases, SUM(weekly_deaths) AS deaths,
       ROUND(SUM(weekly_deaths) / NULLIF(SUM(weekly_cases), 0) * 100, 2) AS deaths_per_100_cases,
       MAX(weekly_cases) AS worst_week_cases
  FROM fact_world_weekly GROUP BY country ORDER BY cases DESC;

-- Q13: Data-quality flags kept in the fact table
SELECT SUM(CASE WHEN is_filled = 'Y' THEN 1 ELSE 0 END)        AS filled_state_days,
       SUM(CASE WHEN is_adjustment = 'Y' THEN 1 ELSE 0 END)    AS adjustment_days,
       SUM(CASE WHEN test_adjustment = 'Y' THEN 1 ELSE 0 END)  AS test_adjustment_days,
       SUM(CASE WHEN is_inconsistent = 'Y' THEN 1 ELSE 0 END)  AS inconsistent_source_rows,
       SUM(CASE WHEN tested_cum IS NULL THEN 1 ELSE 0 END)     AS state_days_without_tests
  FROM fact_covid_daily;

-- Q14: Reconciliation - dates where the state total differs from the published national figure (expect 0)
SELECT COUNT(*) AS dates_compared,
       SUM(CASE WHEN i.confirmed_cum = r.confirmed_cum AND i.recovered_cum = r.recovered_cum
                 AND i.deceased_cum = r.deceased_cum THEN 0 ELSE 1 END) AS dates_different
  FROM v_india_daily i JOIN fact_india_reported r ON r.date_key = i.date_key;

-- Q15: Alert summary by state (PL/SQL output): weeks HIGH, weeks MODERATE, surges
SELECT s.state_name,
       SUM(CASE WHEN w.risk_level = 'HIGH' THEN 1 ELSE 0 END)     AS high_weeks,
       SUM(CASE WHEN w.risk_level = 'MODERATE' THEN 1 ELSE 0 END) AS moderate_weeks,
       SUM(CASE WHEN w.surge_flag = 'Y' THEN 1 ELSE 0 END)        AS surge_weeks,
       MAX(w.positivity_pct) AS max_weekly_positivity
  FROM state_week_status w JOIN dim_state s ON s.state_code = w.state_code
 GROUP BY s.state_name ORDER BY high_weeks DESC, surge_weeks DESC, s.state_name FETCH FIRST 10 ROWS ONLY;

-- Q16: States at HIGH risk in the most recent complete week (week of 2-Aug-2021)
SELECT s.state_name, w.weekly_cases, w.weekly_tests, w.positivity_pct, w.risk_level, w.surge_flag
  FROM state_week_status w JOIN dim_state s ON s.state_code = w.state_code
 WHERE w.week_start_key = (SELECT MAX(week_start_key) FROM state_week_status)
   AND w.risk_level IN ('HIGH', 'MODERATE')
 ORDER BY w.positivity_pct DESC, s.state_name;

-- Q17: National weekly positivity (all states with test data) and how many states were HIGH each month
SELECT d.year_month, COUNT(DISTINCT CASE WHEN w.risk_level = 'HIGH' THEN w.state_code END) AS states_high_in_month,
       SUM(w.weekly_cases) AS cases, SUM(w.weekly_tests) AS tests,
       ROUND(SUM(CASE WHEN w.weekly_tests > 0 THEN GREATEST(w.weekly_cases, 0) END)
             / NULLIF(SUM(CASE WHEN w.weekly_tests > 0 THEN w.weekly_tests END), 0) * 100, 2) AS positivity_pct
  FROM state_week_status w JOIN dim_date d ON d.date_key = w.week_start_key
 GROUP BY d.year_month ORDER BY d.year_month;

-- Q18: Busiest vaccination day (all states)
SELECT d.full_date, SUM(v.new_doses) AS doses
  FROM fact_vaccination v JOIN dim_date d ON d.date_key = v.date_key
 GROUP BY d.full_date ORDER BY doses DESC, d.full_date FETCH FIRST 5 ROWS ONLY;
