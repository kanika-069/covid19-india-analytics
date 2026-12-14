-- 02_trg_fact_covid_daily.sql - compound trigger on FACT_COVID_DAILY
--  * validates every new or changed row (friendly errors instead of raw constraint names)
--      -20010 negative cumulative confirmed / recovered / deceased
--      -20011 recovered + deceased larger than confirmed
--      -20012 cumulative tests lower than cumulative confirmed cases
--  * collects every state-week touched (old and new values, and the week after, whose growth depends on it)
--  * re-checks those weeks once per statement through PKG_COVID_ALERT, so corrections move alerts automatically
CREATE OR REPLACE TRIGGER trg_fact_covid_daily
FOR INSERT OR UPDATE OR DELETE ON fact_covid_daily
COMPOUND TRIGGER

  TYPE t_keys IS TABLE OF BOOLEAN INDEX BY VARCHAR2(20);
  g_keys t_keys;

  PROCEDURE remember (p_state VARCHAR2, p_date_key NUMBER) IS
    d DATE := TO_DATE(TO_CHAR(p_date_key), 'YYYYMMDD');
    w DATE := TRUNC(d, 'IW');
  BEGIN
    IF p_state IS NULL OR p_state = 'UN' THEN RETURN; END IF;
    g_keys(p_state || '|' || TO_CHAR(w, 'YYYYMMDD')) := TRUE;
    g_keys(p_state || '|' || TO_CHAR(w + 7, 'YYYYMMDD')) := TRUE;   -- next week's surge test uses this week
  END;

  BEFORE EACH ROW IS
  BEGIN
    IF INSERTING OR UPDATING THEN
      IF :NEW.confirmed_cum < 0 OR :NEW.recovered_cum < 0 OR :NEW.deceased_cum < 0 THEN
        RAISE_APPLICATION_ERROR(-20010, 'Negative cumulative count for ' || :NEW.state_code || ' on ' || :NEW.date_key);
      END IF;
      IF :NEW.recovered_cum + :NEW.deceased_cum > :NEW.confirmed_cum THEN
        RAISE_APPLICATION_ERROR(-20011, 'Recovered + deceased exceed confirmed for ' || :NEW.state_code || ' on ' || :NEW.date_key);
      END IF;
      IF :NEW.tested_cum IS NOT NULL AND :NEW.tested_cum < :NEW.confirmed_cum THEN
        RAISE_APPLICATION_ERROR(-20012, 'Tests lower than confirmed cases for ' || :NEW.state_code || ' on ' || :NEW.date_key);
      END IF;
    END IF;
  END BEFORE EACH ROW;

  AFTER EACH ROW IS
  BEGIN
    IF INSERTING OR UPDATING THEN remember(:NEW.state_code, :NEW.date_key); END IF;
    IF UPDATING OR DELETING THEN remember(:OLD.state_code, :OLD.date_key); END IF;
  END AFTER EACH ROW;

  AFTER STATEMENT IS
    k VARCHAR2(20);
    w DATE;
  BEGIN
    k := g_keys.FIRST;
    WHILE k IS NOT NULL LOOP
      w := TO_DATE(SUBSTR(k, INSTR(k, '|') + 1), 'YYYYMMDD');
      IF pkg_covid_alert.week_ok(w) THEN
        pkg_covid_alert.check_state_week(SUBSTR(k, 1, INSTR(k, '|') - 1), w);
      END IF;
      k := g_keys.NEXT(k);
    END LOOP;
    g_keys.DELETE;
  END AFTER STATEMENT;

END trg_fact_covid_daily;
/
SHOW ERRORS TRIGGER trg_fact_covid_daily
