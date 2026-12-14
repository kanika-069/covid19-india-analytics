-- 01_pkg_covid_alert.sql - PKG_COVID_ALERT: weekly test-positivity risk and case-surge alerts per state.
--
-- Week        Monday to Sunday, complete weeks inside 30-Jan-2020 <= date < 13-Aug-2021 only.
-- Cases       confirmed_cum(Sunday) - confirmed_cum(previous Sunday)
-- Tests       tested_cum(Sunday)    - tested_cum(previous Sunday)      (NULL if either is unknown)
-- Positivity  GREATEST(cases,0) / tests * 100, rounded to 4 decimals    (NULL if tests unknown or <= 0)
-- Risk        LOW <= 5% | MODERATE > 5% and <= 10% | HIGH > 10% | NO_TEST_DATA
-- Surge       cases >= 1.5 x previous week's cases AND cases >= 500
-- Errors      -20001 unknown state, -20002 week does not start on Monday, -20003 week not complete in the window

CREATE OR REPLACE PACKAGE pkg_covid_alert AS
  c_window_start     CONSTANT DATE   := DATE '2020-01-30';
  c_window_end_excl  CONSTANT DATE   := DATE '2021-08-13';
  c_surge_ratio      CONSTANT NUMBER := 1.5;
  c_surge_min_cases  CONSTANT NUMBER := 500;

  e_unknown_state    EXCEPTION;  PRAGMA EXCEPTION_INIT(e_unknown_state,   -20001);
  e_not_monday       EXCEPTION;  PRAGMA EXCEPTION_INIT(e_not_monday,      -20002);
  e_incomplete_week  EXCEPTION;  PRAGMA EXCEPTION_INIT(e_incomplete_week, -20003);

  FUNCTION cum_at       (p_state VARCHAR2, p_date DATE, p_metric VARCHAR2) RETURN NUMBER;
  FUNCTION weekly_cases (p_state VARCHAR2, p_week_start DATE) RETURN NUMBER;
  FUNCTION weekly_tests (p_state VARCHAR2, p_week_start DATE) RETURN NUMBER;
  FUNCTION positivity   (p_state VARCHAR2, p_week_start DATE) RETURN NUMBER;
  FUNCTION risk_level   (p_positivity NUMBER) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION is_surge     (p_cases NUMBER, p_prev_cases NUMBER) RETURN VARCHAR2 DETERMINISTIC;
  FUNCTION week_ok      (p_week_start DATE) RETURN BOOLEAN;

  PROCEDURE check_state_week (p_state VARCHAR2, p_week_start DATE);
  PROCEDURE check_all;
END pkg_covid_alert;
/

CREATE OR REPLACE PACKAGE BODY pkg_covid_alert AS

  PROCEDURE assert_state (p_state VARCHAR2) IS
    n NUMBER;
  BEGIN
    SELECT COUNT(*) INTO n FROM dim_state WHERE state_code = p_state AND state_code <> 'UN';
    IF n = 0 THEN
      RAISE_APPLICATION_ERROR(-20001, 'Unknown or unassigned state code: ' || p_state);
    END IF;
  END;

  FUNCTION week_ok (p_week_start DATE) RETURN BOOLEAN IS
  BEGIN
    RETURN p_week_start = TRUNC(p_week_start, 'IW')
       AND p_week_start - 1 >= c_window_start
       AND p_week_start + 7 <= c_window_end_excl;
  END;

  PROCEDURE assert_week (p_week_start DATE) IS
  BEGIN
    IF p_week_start <> TRUNC(p_week_start, 'IW') THEN
      RAISE_APPLICATION_ERROR(-20002, 'Week must start on a Monday: ' || TO_CHAR(p_week_start, 'YYYY-MM-DD'));
    END IF;
    IF NOT week_ok(p_week_start) THEN
      RAISE_APPLICATION_ERROR(-20003, 'Week is not complete inside the study window: ' || TO_CHAR(p_week_start, 'YYYY-MM-DD'));
    END IF;
  END;

  FUNCTION cum_at (p_state VARCHAR2, p_date DATE, p_metric VARCHAR2) RETURN NUMBER IS
    v NUMBER;
  BEGIN
    SELECT CASE p_metric WHEN 'CONFIRMED' THEN f.confirmed_cum WHEN 'TESTED' THEN f.tested_cum END
      INTO v
      FROM fact_covid_daily f
     WHERE f.state_code = p_state
       AND f.date_key = TO_NUMBER(TO_CHAR(p_date, 'YYYYMMDD'));
    RETURN v;
  EXCEPTION
    WHEN NO_DATA_FOUND THEN RETURN NULL;
  END;

  FUNCTION weekly_cases (p_state VARCHAR2, p_week_start DATE) RETURN NUMBER IS
  BEGIN
    RETURN cum_at(p_state, p_week_start + 6, 'CONFIRMED') - cum_at(p_state, p_week_start - 1, 'CONFIRMED');
  END;

  FUNCTION weekly_tests (p_state VARCHAR2, p_week_start DATE) RETURN NUMBER IS
  BEGIN
    RETURN cum_at(p_state, p_week_start + 6, 'TESTED') - cum_at(p_state, p_week_start - 1, 'TESTED');  -- NULL propagates
  END;

  FUNCTION positivity (p_state VARCHAR2, p_week_start DATE) RETURN NUMBER IS
    t NUMBER := weekly_tests(p_state, p_week_start);
  BEGIN
    IF t IS NULL OR t <= 0 THEN
      RETURN NULL;
    END IF;
    RETURN ROUND(GREATEST(weekly_cases(p_state, p_week_start), 0) / t * 100, 4);
  END;

  FUNCTION risk_level (p_positivity NUMBER) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    RETURN CASE
             WHEN p_positivity IS NULL THEN 'NO_TEST_DATA'
             WHEN p_positivity > 10    THEN 'HIGH'
             WHEN p_positivity > 5     THEN 'MODERATE'
             ELSE 'LOW'
           END;
  END;

  FUNCTION is_surge (p_cases NUMBER, p_prev_cases NUMBER) RETURN VARCHAR2 DETERMINISTIC IS
  BEGIN
    IF p_cases IS NULL OR p_prev_cases IS NULL OR p_cases < c_surge_min_cases THEN
      RETURN 'N';
    END IF;
    RETURN CASE WHEN p_cases >= c_surge_ratio * GREATEST(p_prev_cases, 0) THEN 'Y' ELSE 'N' END;
  END;

  PROCEDURE check_state_week (p_state VARCHAR2, p_week_start DATE) IS
    v_wk      NUMBER(8) := TO_NUMBER(TO_CHAR(p_week_start, 'YYYYMMDD'));
    v_cases   NUMBER;
    v_prev    NUMBER;
    v_tests   NUMBER;
    v_pos     NUMBER;
    v_risk    VARCHAR2(12);
    v_surge   CHAR(1);
    v_name    dim_state.state_name%TYPE;
  BEGIN
    assert_state(p_state);
    assert_week(p_week_start);
    v_cases := weekly_cases(p_state, p_week_start);
    IF week_ok(p_week_start - 7) THEN
      v_prev := weekly_cases(p_state, p_week_start - 7);
    END IF;
    v_tests := weekly_tests(p_state, p_week_start);
    v_pos   := positivity(p_state, p_week_start);
    v_risk  := risk_level(v_pos);
    v_surge := is_surge(v_cases, v_prev);

    MERGE INTO state_week_status s
    USING (SELECT p_state st, v_wk wk FROM dual) x
       ON (s.state_code = x.st AND s.week_start_key = x.wk)
     WHEN MATCHED THEN UPDATE SET weekly_cases = v_cases, prev_week_cases = v_prev, weekly_tests = v_tests,
                                  positivity_pct = v_pos, risk_level = v_risk, surge_flag = v_surge,
                                  checked_at = SYSTIMESTAMP
     WHEN NOT MATCHED THEN INSERT (state_code, week_start_key, weekly_cases, prev_week_cases, weekly_tests,
                                   positivity_pct, risk_level, surge_flag)
                           VALUES (p_state, v_wk, v_cases, v_prev, v_tests, v_pos, v_risk, v_surge);

    -- alerts are rebuilt for this state-week, so a corrected figure also lowers or removes an alert
    DELETE FROM covid_alert WHERE state_code = p_state AND week_start_key = v_wk;
    SELECT state_name INTO v_name FROM dim_state WHERE state_code = p_state;
    IF v_risk IN ('MODERATE', 'HIGH') THEN
      INSERT INTO covid_alert (state_code, week_start_key, alert_type, alert_level, metric_value, alert_message)
      VALUES (p_state, v_wk, 'POSITIVITY', v_risk, v_pos,
              v_name || ': test positivity ' || TO_CHAR(v_pos, 'FM990.00') || '% in week of ' ||
              TO_CHAR(p_week_start, 'DD-Mon-YYYY') || ' (' || v_risk || ')');
    END IF;
    IF v_surge = 'Y' THEN
      INSERT INTO covid_alert (state_code, week_start_key, alert_type, alert_level, metric_value, alert_message)
      VALUES (p_state, v_wk, 'SURGE', 'SURGE',
              CASE WHEN v_prev > 0 THEN ROUND(v_cases / v_prev, 4) END,
              v_name || ': ' || v_cases || ' cases, up from ' || v_prev || ' the week before');
    END IF;
  END check_state_week;

  PROCEDURE check_all IS
    v_run   NUMBER;
    v_week  DATE;
    v_n     NUMBER := 0;
    v_first DATE := TRUNC(c_window_start, 'IW') + 7;   -- first Monday after the window opens (3-Feb-2020)
  BEGIN
    INSERT INTO alert_run_log (started_at, note) VALUES (SYSTIMESTAMP, 'CHECK_ALL')
    RETURNING run_id INTO v_run;
    FOR s IN (SELECT state_code FROM dim_state WHERE state_code <> 'UN' ORDER BY state_code) LOOP
      v_week := v_first;
      WHILE v_week + 7 <= c_window_end_excl LOOP
        check_state_week(s.state_code, v_week);
        v_n := v_n + 1;
        v_week := v_week + 7;
      END LOOP;
    END LOOP;
    UPDATE alert_run_log
       SET finished_at = SYSTIMESTAMP, state_weeks = v_n, alerts = (SELECT COUNT(*) FROM covid_alert)
     WHERE run_id = v_run;
    COMMIT;
  END check_all;

END pkg_covid_alert;
/
SHOW ERRORS PACKAGE BODY pkg_covid_alert
