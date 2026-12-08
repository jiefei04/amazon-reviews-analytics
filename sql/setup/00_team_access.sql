-- =====================================================================
-- 00_team_access.sql
-- Run once by the account owner (ACCOUNTADMIN), after notebooks 01 to 04.
-- Creates the shared warehouse and the read-only team role used by the
-- analysis notebook (05), the APP layer and the APP_SVC service user.
-- We first set this up in Snowsight. This file records the same setup so
-- the project can be rebuilt from the repo.
-- =====================================================================
USE ROLE ACCOUNTADMIN;

-- 1. Small shared warehouse that suspends itself after one idle minute
CREATE WAREHOUSE IF NOT EXISTS TEAM_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE;

-- 2. Credit cap for the shared warehouse (set the quota to your budget)
CREATE RESOURCE MONITOR IF NOT EXISTS team_limit
  WITH CREDIT_QUOTA = 5
  TRIGGERS ON 90 PERCENT DO NOTIFY
           ON 100 PERCENT DO SUSPEND;
ALTER WAREHOUSE TEAM_WH SET RESOURCE_MONITOR = team_limit;

-- 3. Read-only team role
CREATE ROLE IF NOT EXISTS TEAM_READER;
GRANT USAGE ON WAREHOUSE TEAM_WH TO ROLE TEAM_READER;
GRANT USAGE ON DATABASE AMAZON_REVIEWS TO ROLE TEAM_READER;

-- 4. Read access to Silver and Gold, including tables created later
GRANT USAGE ON SCHEMA AMAZON_REVIEWS.SILVER TO ROLE TEAM_READER;
GRANT SELECT ON ALL TABLES    IN SCHEMA AMAZON_REVIEWS.SILVER TO ROLE TEAM_READER;
GRANT SELECT ON ALL VIEWS     IN SCHEMA AMAZON_REVIEWS.SILVER TO ROLE TEAM_READER;
GRANT SELECT ON FUTURE TABLES IN SCHEMA AMAZON_REVIEWS.SILVER TO ROLE TEAM_READER;
GRANT SELECT ON FUTURE VIEWS  IN SCHEMA AMAZON_REVIEWS.SILVER TO ROLE TEAM_READER;

GRANT USAGE ON SCHEMA AMAZON_REVIEWS.GOLD TO ROLE TEAM_READER;
GRANT SELECT ON ALL TABLES    IN SCHEMA AMAZON_REVIEWS.GOLD TO ROLE TEAM_READER;
GRANT SELECT ON ALL VIEWS     IN SCHEMA AMAZON_REVIEWS.GOLD TO ROLE TEAM_READER;
GRANT SELECT ON FUTURE TABLES IN SCHEMA AMAZON_REVIEWS.GOLD TO ROLE TEAM_READER;
GRANT SELECT ON FUTURE VIEWS  IN SCHEMA AMAZON_REVIEWS.GOLD TO ROLE TEAM_READER;

-- 5. Give the role to each teammate (one line per Snowflake user)
GRANT ROLE TEAM_READER TO USER <TEAMMATE_USER>;

-- Next: sql/app/00_admin_setup.sql adds the APP schema and the service user.
