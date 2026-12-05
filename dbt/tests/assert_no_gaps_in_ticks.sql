{{ config(severity='warn') }}

with ordered as (

    select
        symbol,
        ts_ingestion,
        lag(ts_ingestion) over (partition by symbol order by ts_ingestion) as prev_ts
    from {{ ref('stg_prices') }}

)

select
    symbol,
    prev_ts,
    ts_ingestion,
    extract(epoch from (ts_ingestion - prev_ts))::int as gap_seconds
from ordered
where ts_ingestion - prev_ts > make_interval(secs => {{ var('max_gap_seconds', 60) }})