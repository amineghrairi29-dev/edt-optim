-- Separate database for the test suite (each test runs in a rolled-back transaction).
CREATE DATABASE edt_optim_test;
-- The end-to-end tests' own (frontend/e2e/helpers/create-db.py makes it on older volumes).
CREATE DATABASE edt_optim_e2e;
