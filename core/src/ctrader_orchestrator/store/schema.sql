CREATE TABLE IF NOT EXISTS runs (
    job_id VARCHAR,
    strategy_id VARCHAR,
    build_id VARCHAR,
    params_id VARCHAR,
    scenario_id VARCHAR,
    engine_id VARCHAR,
    parser_id VARCHAR,
    status VARCHAR,
    started_at TIMESTAMP,
    ended_at TIMESTAMP,
    exit_code INTEGER,
    error VARCHAR,
    config_hash VARCHAR
);

CREATE TABLE IF NOT EXISTS daily_metrics (
    job_id VARCHAR,
    date DATE,
    net_pnl DOUBLE,
    gross_pnl DOUBLE,
    commissions DOUBLE,
    n_trades INTEGER,
    max_dd_intraday DOUBLE,
    context_json VARCHAR
);

CREATE TABLE IF NOT EXISTS trades (
    job_id VARCHAR,
    trade_id VARCHAR,
    open_time TIMESTAMP,
    close_time TIMESTAMP,
    direction VARCHAR,
    size DOUBLE,
    entry_price DOUBLE,
    exit_price DOUBLE,
    pnl DOUBLE,
    context_json VARCHAR
);

CREATE TABLE IF NOT EXISTS job_metrics (
    job_id VARCHAR,
    strategy_id VARCHAR,
    build_id VARCHAR,
    params_id VARCHAR,
    scenario_id VARCHAR,
    symbol VARCHAR,
    period VARCHAR,
    start VARCHAR,
    starting_capital DOUBLE,
    net_profit DOUBLE,
    roi DOUBLE,
    ending_equity DOUBLE,
    ending_balance DOUBLE,
    max_equity_drawdown_percent DOUBLE,
    max_equity_drawdown_absolute DOUBLE,
    total_trades INTEGER,
    profit_factor DOUBLE,
    swaps DOUBLE,
    commissions DOUBLE,
    updated_at TIMESTAMP
);


