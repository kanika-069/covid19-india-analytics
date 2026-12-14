-- 03_run_alert_check.sql - full re-check of every state-week, then a summary
BEGIN pkg_covid_alert.check_all; END;
/
SELECT risk_level, COUNT(*) AS state_weeks FROM state_week_status GROUP BY risk_level ORDER BY risk_level;
SELECT alert_type, alert_level, COUNT(*) AS alerts FROM covid_alert GROUP BY alert_type, alert_level ORDER BY 1, 2;
SELECT run_id, state_weeks, alerts, finished_at - started_at AS duration FROM alert_run_log ORDER BY run_id DESC FETCH FIRST 1 ROWS ONLY;
