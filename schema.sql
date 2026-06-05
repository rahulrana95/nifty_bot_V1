-- SQL Schema for Nifty Options Trading Bot
-- Run this in your Supabase SQL Editor to set up the database.

-- Table for historical Nifty 50 and India VIX data
CREATE TABLE IF NOT EXISTS nifty_data (
    date DATE PRIMARY KEY,
    open NUMERIC(10, 2) NOT NULL,
    high NUMERIC(10, 2) NOT NULL,
    low NUMERIC(10, 2) NOT NULL,
    close NUMERIC(10, 2) NOT NULL,
    vix NUMERIC(5, 2) NOT NULL
);

-- Table to log all trades and their performance
CREATE TABLE IF NOT EXISTS trade_logs (
    id SERIAL PRIMARY KEY,
    entry_date DATE NOT NULL,
    entry_price NUMERIC(10, 2) NOT NULL,
    strike_call NUMERIC(10, 2) NOT NULL,
    strike_put NUMERIC(10, 2) NOT NULL,
    trigger_high NUMERIC(10, 2) NOT NULL,
    trigger_low NUMERIC(10, 2) NOT NULL,
    position_size NUMERIC(3, 1) NOT NULL, -- 1.0 (Full), 0.5 (Half), 0.0 (No Trade)
    status VARCHAR(20) DEFAULT 'ACTIVE', -- 'ACTIVE', 'CLOSED_EXPIRY', 'CLOSED_STOPLOSS', 'SKIPPED'
    exit_date DATE,
    exit_price NUMERIC(10, 2),
    pnl_pct NUMERIC(5, 3), -- profit/loss as % of index value
    pred_proba NUMERIC(5, 4) -- model's predicted probability of breach
);

-- Index for date queries
CREATE INDEX IF NOT EXISTS idx_nifty_data_date ON nifty_data(date);
CREATE INDEX IF NOT EXISTS idx_trade_logs_entry ON trade_logs(entry_date);
