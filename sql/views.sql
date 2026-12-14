-- views.sql - reusable views on the star schema (run as COVID_APP after schema.sql and the data load)

-- national daily series built from the state rows (incl. 'State Unassigned'), with 7-day averages
CREATE OR REPLACE VIEW v_india_daily AS
SELECT d.date_key, d.full_date, d.wave,
       SUM(f.confirmed_cum)  AS confirmed_cum,
       SUM(f.recovered_cum)  AS recovered_cum,
       SUM(f.deceased_cum)   AS deceased_cum,
       SUM(f.active_cum)     AS active_cum,
       SUM(f.new_confirmed)  AS new_confirmed,
       SUM(f.new_deceased)   AS new_deceased,
       ROUND(AVG(SUM(f.new_confirmed)) OVER (ORDER BY d.date_key ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS cases_7d_avg,
       ROUND(AVG(SUM(f.new_deceased))  OVER (ORDER BY d.date_key ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS deaths_7d_avg
  FROM fact_covid_daily f JOIN dim_date d ON d.date_key = f.date_key
 GROUP BY d.date_key, d.full_date, d.wave;

-- each state on the last day of the window (12-Aug-2021), with rates
CREATE OR REPLACE VIEW v_state_latest AS
SELECT s.state_code, s.state_name, s.region, s.state_type, s.population,
       f.confirmed_cum, f.recovered_cum, f.deceased_cum, f.active_cum, f.tested_cum,
       ROUND(f.confirmed_cum / NULLIF(s.population, 0) * 1e6, 1)  AS cases_per_million,
       ROUND(f.deceased_cum  / NULLIF(s.population, 0) * 1e6, 1)  AS deaths_per_million,
       ROUND(f.tested_cum    / NULLIF(s.population, 0) * 1e6, 1)  AS tests_per_million,
       ROUND(f.deceased_cum  / NULLIF(f.confirmed_cum, 0) * 100, 2) AS cfr_pct,
       ROUND(f.recovered_cum / NULLIF(f.confirmed_cum, 0) * 100, 2) AS recovery_pct,
       ROUND(f.confirmed_cum / NULLIF(f.tested_cum, 0) * 100, 2)    AS positivity_pct
  FROM fact_covid_daily f JOIN dim_state s ON s.state_code = f.state_code
 WHERE f.date_key = (SELECT MAX(date_key) FROM fact_covid_daily)
   AND s.state_code <> 'UN';

-- state x month (half-open month: first day <= date < first day of next month, via dim_date.year_month)
CREATE OR REPLACE VIEW v_state_month AS
SELECT f.state_code, d.year_month,
       SUM(f.new_confirmed) AS new_cases,
       SUM(f.new_deceased)  AS new_deaths,
       SUM(f.new_tested)    AS new_tests,
       ROUND(GREATEST(SUM(f.new_confirmed), 0) / NULLIF(SUM(f.new_tested), 0) * 100, 2) AS positivity_pct
  FROM fact_covid_daily f JOIN dim_date d ON d.date_key = f.date_key
 GROUP BY f.state_code, d.year_month;

-- vaccination per state on the last day of the window
CREATE OR REPLACE VIEW v_vaccination_latest AS
SELECT s.state_code, s.state_name, s.region, s.population,
       v.total_doses_cum, v.first_dose_cum, v.second_dose_cum,
       ROUND(v.first_dose_cum  / NULLIF(s.population, 0) * 100, 2) AS pct_pop_one_dose,
       ROUND(v.second_dose_cum / NULLIF(s.population, 0) * 100, 2) AS pct_pop_two_doses,
       ROUND(v.total_doses_cum / NULLIF(s.population, 0) * 100, 2) AS doses_per_100
  FROM fact_vaccination v JOIN dim_state s ON s.state_code = v.state_code
 WHERE v.date_key = (SELECT MAX(date_key) FROM fact_vaccination);

-- one line per wave
CREATE OR REPLACE VIEW v_wave_summary AS
SELECT i.wave,
       MIN(i.full_date) AS first_day, MAX(i.full_date) AS last_day,
       SUM(i.new_confirmed) AS cases, SUM(i.new_deceased) AS deaths,
       ROUND(SUM(i.new_deceased) / NULLIF(SUM(i.new_confirmed), 0) * 100, 2) AS cfr_pct,
       MAX(i.cases_7d_avg) AS peak_7d_avg,
       MAX(i.full_date) KEEP (DENSE_RANK LAST ORDER BY i.cases_7d_avg) AS peak_date
  FROM v_india_daily i
 GROUP BY i.wave;
