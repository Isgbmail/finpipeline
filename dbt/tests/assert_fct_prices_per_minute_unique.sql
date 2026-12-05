select symbol, minute_ts, count(*) as n
from {{ ref('fct_prices_per_minute') }}
group by symbol, minute_ts
having count(*) > 1