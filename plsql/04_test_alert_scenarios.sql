-- 04_test_alert_scenarios.sql - boundary and trigger scenarios; each prints PASS or FAIL, then everything is rolled back.
SET SERVEROUTPUT ON
DECLARE
  n_pass NUMBER := 0; n_fail NUMBER := 0;
  v_level VARCHAR2(12); v_n NUMBER; v_cases NUMBER;
  PROCEDURE ok (p_name VARCHAR2, p_cond BOOLEAN) IS
  BEGIN
    IF p_cond THEN n_pass := n_pass + 1; DBMS_OUTPUT.PUT_LINE('PASS  ' || p_name);
    ELSE n_fail := n_fail + 1; DBMS_OUTPUT.PUT_LINE('FAIL  ' || p_name); END IF;
  END;
  FUNCTION raises (p_sql VARCHAR2, p_code NUMBER) RETURN BOOLEAN IS
  BEGIN
    EXECUTE IMMEDIATE p_sql; RETURN FALSE;
  EXCEPTION WHEN OTHERS THEN RETURN SQLCODE = p_code;
  END;
BEGIN
  SAVEPOINT before_tests;
  -- 1-5 positivity boundaries (WHO 5% line, 10% line)
  ok('risk 5.0000% is LOW',         pkg_covid_alert.risk_level(5)       = 'LOW');
  ok('risk 5.0001% is MODERATE',    pkg_covid_alert.risk_level(5.0001)  = 'MODERATE');
  ok('risk 10.0000% is MODERATE',   pkg_covid_alert.risk_level(10)      = 'MODERATE');
  ok('risk 10.0001% is HIGH',       pkg_covid_alert.risk_level(10.0001) = 'HIGH');
  ok('no tests gives NO_TEST_DATA', pkg_covid_alert.risk_level(NULL)    = 'NO_TEST_DATA');
  -- 6-9 surge boundaries
  ok('750 after 500 is a surge (exactly 1.5x)', pkg_covid_alert.is_surge(750, 500) = 'Y');
  ok('749 after 500 is not a surge',            pkg_covid_alert.is_surge(749, 500) = 'N');
  ok('499 cases never a surge (minimum 500)',   pkg_covid_alert.is_surge(499, 100) = 'N');
  ok('first week (no previous week) no surge',  pkg_covid_alert.is_surge(9000, NULL) = 'N');
  -- 10-12 argument checks
  ok('unknown state raises -20001', raises('BEGIN pkg_covid_alert.check_state_week(''ZZ'', DATE ''2021-05-03''); END;', -20001));
  ok('Tuesday raises -20002',       raises('BEGIN pkg_covid_alert.check_state_week(''KL'', DATE ''2021-05-04''); END;', -20002));
  ok('week past window raises -20003', raises('BEGIN pkg_covid_alert.check_state_week(''KL'', DATE ''2021-08-09''); END;', -20003));
  -- 13-15 trigger validation
  ok('recovered+deceased > confirmed raises -20011',
     raises('UPDATE fact_covid_daily SET recovered_cum = confirmed_cum + 1 WHERE state_code = ''GA'' AND date_key = 20210510', -20011));
  ok('tests below confirmed raises -20012',
     raises('UPDATE fact_covid_daily SET tested_cum = confirmed_cum - 1 WHERE state_code = ''GA'' AND date_key = 20210510', -20012));
  ok('negative confirmed raises -20010',
     raises('UPDATE fact_covid_daily SET confirmed_cum = -1 WHERE state_code = ''GA'' AND date_key = 20210510', -20010));
  -- 16-18 a late correction re-checks the week automatically (trigger -> package)
  -- Delhi week of 4-Jan-2021 is LOW (3,328 cases, 515,836 tests). Add 62,000 cases from Sunday 10-Jan onwards:
  -- positivity becomes 12.66% (HIGH) and the week is a surge; the following week is unchanged.
  SELECT risk_level INTO v_level FROM state_week_status WHERE state_code = 'DL' AND week_start_key = 20210104;
  ok('Delhi week of 4-Jan-2021 starts LOW', v_level = 'LOW');
  UPDATE fact_covid_daily SET confirmed_cum = confirmed_cum + 62000
   WHERE state_code = 'DL' AND date_key >= 20210110;
  SELECT risk_level INTO v_level FROM state_week_status WHERE state_code = 'DL' AND week_start_key = 20210104;
  ok('correction re-checks the week (Delhi -> HIGH)', v_level = 'HIGH');
  SELECT COUNT(*) INTO v_n FROM covid_alert WHERE state_code = 'DL' AND week_start_key = 20210104 AND alert_type = 'SURGE';
  ok('correction raises a SURGE alert', v_n = 1);
  -- 19 undoing the correction removes the alert again
  UPDATE fact_covid_daily SET confirmed_cum = confirmed_cum - 62000
   WHERE state_code = 'DL' AND date_key >= 20210110;
  SELECT COUNT(*) INTO v_n FROM covid_alert WHERE state_code = 'DL' AND week_start_key = 20210104 AND alert_type = 'SURGE';
  ok('undoing the correction removes the SURGE alert', v_n = 0);
  -- 20 weekly cases use the half-open Sunday-to-Sunday difference
  SELECT (SELECT confirmed_cum FROM fact_covid_daily WHERE state_code='MH' AND date_key=20210509)
       - (SELECT confirmed_cum FROM fact_covid_daily WHERE state_code='MH' AND date_key=20210502) INTO v_cases FROM dual;
  ok('weekly cases = Sunday minus previous Sunday (MH)', pkg_covid_alert.weekly_cases('MH', DATE '2021-05-03') = v_cases);
  -- 21 a week with unknown tests has no positivity
  ok('no test data in Feb-2020 (Kerala)', pkg_covid_alert.positivity('KL', DATE '2020-02-03') IS NULL);
  ROLLBACK TO before_tests;
  DBMS_OUTPUT.PUT_LINE('PL/SQL scenario tests: ' || n_pass || ' passed, ' || n_fail || ' failed');
END;
/
