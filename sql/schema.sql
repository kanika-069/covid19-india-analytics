-- schema.sql - star schema for COVID-19 India analytics (Oracle 23ai / 26ai Free)
-- Run as COVID_APP. Safe to re-run: drops its own objects first.

BEGIN
  FOR t IN (SELECT table_name FROM user_tables
            WHERE table_name IN ('COVID_ALERT','STATE_WEEK_STATUS','ALERT_RUN_LOG','FACT_COVID_DAILY',
                                 'FACT_VACCINATION','FACT_INDIA_REPORTED','FACT_WORLD','FACT_WORLD_WEEKLY','DIM_STATE','DIM_DATE')) LOOP
    EXECUTE IMMEDIATE 'DROP TABLE ' || t.table_name || ' CASCADE CONSTRAINTS PURGE';
  END LOOP;
END;
/

CREATE TABLE dim_date (
  date_key          NUMBER(8)     PRIMARY KEY,
  full_date         DATE          NOT NULL UNIQUE,
  year              NUMBER(4)     NOT NULL,
  quarter           NUMBER(1)     NOT NULL,
  month_num         NUMBER(2)     NOT NULL,
  month_name        VARCHAR2(10)  NOT NULL,
  month_short       VARCHAR2(3)   NOT NULL,
  year_month        VARCHAR2(7)   NOT NULL,
  year_month_label  VARCHAR2(8)   NOT NULL,
  week_start        DATE          NOT NULL,
  day_name          VARCHAR2(10)  NOT NULL,
  wave              VARCHAR2(10)  NOT NULL CHECK (wave IN ('Pre-wave','Wave 1','Wave 2'))
);

CREATE TABLE dim_state (
  state_code   VARCHAR2(2)   PRIMARY KEY,
  state_name   VARCHAR2(60)  NOT NULL UNIQUE,
  region       VARCHAR2(12)  NOT NULL,
  state_type   VARCHAR2(16)  NOT NULL CHECK (state_type IN ('State','Union Territory','Unassigned')),
  population   NUMBER(12)    CHECK (population > 0)          -- NULL only for 'State Unassigned'
);

CREATE TABLE fact_covid_daily (
  date_key         NUMBER(8)   NOT NULL REFERENCES dim_date,
  state_code       VARCHAR2(2) NOT NULL REFERENCES dim_state,
  confirmed_cum    NUMBER(10)  NOT NULL CHECK (confirmed_cum >= 0),
  recovered_cum    NUMBER(10)  NOT NULL CHECK (recovered_cum >= 0),
  deceased_cum     NUMBER(10)  NOT NULL CHECK (deceased_cum  >= 0),
  other_cum        NUMBER(10)  NOT NULL,                       -- source has -1 on 4 days (flagged)
  tested_cum       NUMBER(12)  CHECK (tested_cum >= 0),         -- NULL before a state's first test report
  new_confirmed    NUMBER(10)  NOT NULL,                       -- negative = later correction (flagged)
  new_recovered    NUMBER(10)  NOT NULL,
  new_deceased     NUMBER(10)  NOT NULL,
  new_other        NUMBER(10)  NOT NULL,
  new_tested       NUMBER(12),
  is_filled        CHAR(1)     DEFAULT 'N' NOT NULL CHECK (is_filled IN ('Y','N')),
  tested_filled    CHAR(1)     DEFAULT 'N' NOT NULL CHECK (tested_filled IN ('Y','N')),
  is_adjustment    CHAR(1)     DEFAULT 'N' NOT NULL CHECK (is_adjustment IN ('Y','N')),
  test_adjustment  CHAR(1)     DEFAULT 'N' NOT NULL CHECK (test_adjustment IN ('Y','N')),
  is_inconsistent  CHAR(1)     DEFAULT 'N' NOT NULL CHECK (is_inconsistent IN ('Y','N')),
  active_cum       NUMBER(10)  GENERATED ALWAYS AS (confirmed_cum - recovered_cum - deceased_cum - other_cum) VIRTUAL,
  CONSTRAINT pk_fact_covid PRIMARY KEY (state_code, date_key),
  CONSTRAINT ck_closed_le_confirmed CHECK (recovered_cum + deceased_cum <= confirmed_cum)
);
CREATE INDEX ix_fact_covid_date ON fact_covid_daily (date_key);

CREATE TABLE fact_vaccination (
  date_key               NUMBER(8)   NOT NULL REFERENCES dim_date,
  state_code             VARCHAR2(2) NOT NULL REFERENCES dim_state,
  total_doses_cum        NUMBER(12)  NOT NULL CHECK (total_doses_cum >= 0),
  first_dose_cum         NUMBER(12)  NOT NULL CHECK (first_dose_cum  >= 0),
  second_dose_cum        NUMBER(12)  NOT NULL CHECK (second_dose_cum >= 0),
  male_doses_cum         NUMBER(12)  NOT NULL,
  female_doses_cum       NUMBER(12)  NOT NULL,
  transgender_doses_cum  NUMBER(12)  NOT NULL,
  covaxin_cum            NUMBER(12)  NOT NULL,
  covishield_cum         NUMBER(12)  NOT NULL,
  sputnik_cum            NUMBER(12)  NOT NULL,
  sites                  NUMBER(8)   NOT NULL,
  new_doses              NUMBER(12)  NOT NULL,
  is_filled              CHAR(1)     DEFAULT 'N' NOT NULL CHECK (is_filled IN ('Y','N')),
  is_adjustment          CHAR(1)     DEFAULT 'N' NOT NULL CHECK (is_adjustment IN ('Y','N')),
  is_corrected           CHAR(1)     DEFAULT 'N' NOT NULL CHECK (is_corrected IN ('Y','N')),   -- one-day dip replaced
  CONSTRAINT pk_fact_vacc PRIMARY KEY (state_code, date_key)
);

CREATE TABLE fact_india_reported (               -- the national row exactly as published (for reconciliation)
  date_key         NUMBER(8)  PRIMARY KEY REFERENCES dim_date,
  confirmed_cum    NUMBER(10) NOT NULL,
  recovered_cum    NUMBER(10) NOT NULL,
  deceased_cum     NUMBER(10) NOT NULL,
  other_cum        NUMBER(10) NOT NULL,
  tested_cum_icmr  NUMBER(12)
);

CREATE TABLE fact_world_weekly (                 -- WHO weekly totals via Our World in Data (week ends on Sunday)
  week_end_key   NUMBER(8)    NOT NULL REFERENCES dim_date,
  country        VARCHAR2(40) NOT NULL,
  weekly_cases   NUMBER(10)   NOT NULL CHECK (weekly_cases  >= 0),
  weekly_deaths  NUMBER(10)   NOT NULL CHECK (weekly_deaths >= 0),
  total_cases    NUMBER(12)   NOT NULL,
  total_deaths   NUMBER(10)   NOT NULL,
  CONSTRAINT pk_fact_world PRIMARY KEY (country, week_end_key)
);

-- written by PL/SQL (PKG_COVID_ALERT)
CREATE TABLE state_week_status (
  state_code       VARCHAR2(2)  NOT NULL REFERENCES dim_state,
  week_start_key   NUMBER(8)    NOT NULL REFERENCES dim_date,
  weekly_cases     NUMBER(10)   NOT NULL,
  prev_week_cases  NUMBER(10),
  weekly_tests     NUMBER(12),
  positivity_pct   NUMBER(9,4),
  risk_level       VARCHAR2(12) NOT NULL CHECK (risk_level IN ('LOW','MODERATE','HIGH','NO_TEST_DATA')),
  surge_flag       CHAR(1)      NOT NULL CHECK (surge_flag IN ('Y','N')),
  checked_at       TIMESTAMP    DEFAULT SYSTIMESTAMP NOT NULL,
  CONSTRAINT pk_state_week PRIMARY KEY (state_code, week_start_key)
);

CREATE TABLE covid_alert (
  alert_id        NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  state_code      VARCHAR2(2)  NOT NULL REFERENCES dim_state,
  week_start_key  NUMBER(8)    NOT NULL REFERENCES dim_date,
  alert_type      VARCHAR2(10) NOT NULL CHECK (alert_type IN ('POSITIVITY','SURGE')),
  alert_level     VARCHAR2(10) NOT NULL CHECK (alert_level IN ('MODERATE','HIGH','SURGE')),
  metric_value    NUMBER(9,4),
  alert_message   VARCHAR2(200),
  created_at      TIMESTAMP DEFAULT SYSTIMESTAMP NOT NULL,
  CONSTRAINT uq_alert UNIQUE (state_code, week_start_key, alert_type)
);

CREATE TABLE alert_run_log (
  run_id         NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at     TIMESTAMP NOT NULL,
  finished_at    TIMESTAMP,
  state_weeks    NUMBER,
  alerts         NUMBER,
  note           VARCHAR2(200)
);
