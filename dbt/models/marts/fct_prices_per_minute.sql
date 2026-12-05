with per_minute as (

    select
        symbol,
        date_trunc('minute', ts_ingestion) as minute_ts,
        count(*)                           as n_ticks,
        avg(price)::numeric(18, 4)         as avg_price,
        min(price)                         as min_price,
        max(price)                         as max_price,
        (array_agg(price order by ts_ingestion asc))[1]  as open_price,
        (array_agg(price order by ts_ingestion desc))[1] as close_price
    from {{ ref('stg_prices') }}
    group by symbol, date_trunc('minute', ts_ingestion)

),

with_prev as (

    select
        *,
        lag(close_price) over w as prev_close,
        lag(minute_ts)   over w as prev_minute_ts
    from per_minute
    window w as (partition by symbol order by minute_ts)

)

select
    symbol,
    minute_ts,
    n_ticks,
    avg_price,
    min_price,
    max_price,
    open_price,
    close_price,
    (extract(epoch from (minute_ts - prev_minute_ts)) / 60)::int as minutes_since_prev,
    case
        when minute_ts - prev_minute_ts = interval '1 minute'
        then close_price - prev_close
    end as change_vs_prev_minute,
    case
        when minute_ts - prev_minute_ts = interval '1 minute'
        then round(100 * (close_price - prev_close) / nullif(prev_close, 0), 4)
    end as pct_change_vs_prev_minute
from with_prev