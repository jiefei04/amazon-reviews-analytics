-- =====================================================================
-- 00_admin_setup.sql
-- Run once by the account owner (ACCOUNTADMIN).
-- Creates the APP serving schema, a builder role for the dashboard owner,
-- and a key-pair service user for Streamlit and the MCP server.
-- No passwords are created or stored anywhere.
-- =====================================================================
USE ROLE ACCOUNTADMIN;

-- 1. Serving schema (the "platinum" layer)
CREATE SCHEMA IF NOT EXISTS AMAZON_REVIEWS.APP
  COMMENT = 'Small serving tables for the Streamlit dashboard and MCP server';

-- 2. Builder role: can read everything TEAM_READER reads, can create in APP only
CREATE ROLE IF NOT EXISTS APP_BUILDER;
GRANT ROLE TEAM_READER TO ROLE APP_BUILDER;
GRANT USAGE ON SCHEMA AMAZON_REVIEWS.APP TO ROLE APP_BUILDER;
GRANT CREATE TABLE, CREATE VIEW, CREATE STAGE, CREATE FILE FORMAT
  ON SCHEMA AMAZON_REVIEWS.APP TO ROLE APP_BUILDER;
GRANT USAGE ON WAREHOUSE TEAM_WH TO ROLE APP_BUILDER;
GRANT ROLE APP_BUILDER TO USER JIEFEI;

-- 3. Everyone with TEAM_READER can read the serving tables
GRANT USAGE ON SCHEMA AMAZON_REVIEWS.APP TO ROLE TEAM_READER;
GRANT SELECT ON FUTURE TABLES IN SCHEMA AMAZON_REVIEWS.APP TO ROLE TEAM_READER;
GRANT SELECT ON FUTURE VIEWS  IN SCHEMA AMAZON_REVIEWS.APP TO ROLE TEAM_READER;

-- 4. Service user for the Streamlit dashboard and the MCP server.
--    Read-only through TEAM_READER. Key-pair auth only.
--    Paste the PUBLIC key generated with scripts/make_keypair.sh
--    (the text between the BEGIN/END lines, without line breaks).
CREATE USER IF NOT EXISTS APP_SVC
  TYPE = SERVICE
  DEFAULT_ROLE = TEAM_READER
  DEFAULT_WAREHOUSE = TEAM_WH
  DEFAULT_NAMESPACE = AMAZON_REVIEWS.APP
  RSA_PUBLIC_KEY = 'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAyzN0GZ5MKCdxSUOQnChNIXVIKSX4DnuvC6zxWaomUh8lLplXaAYroWqE6Yizwe6n7czZb94KNInAT1pyqqhhYIQSo+0If4n+10BUTSAqHON7yK9XyD3P4UX7cfD7EsSzOYLwlUwr3Rf2b+J7sHHXRegDSqSBhlgFOQ7SzwDU/6yxbHfZSNRDRpnECbJ6A9WKO+rYAgrqXLYwuqBCsrSQnlVRHX88zqOxxZdcMzd9a87e/WVyPbc+z+ZIKojqTdd02aIhAc4zpAIrpojIL9pF78BQzfIMIGYBVhrnccaH0NU9DtvaBEacocAv7e4xwN9EI7UjURrc/kmMvfzSMsq7TQIDAQAB'
  COMMENT = 'Read-only service user for dashboard and MCP';
GRANT ROLE TEAM_READER TO USER APP_SVC;
