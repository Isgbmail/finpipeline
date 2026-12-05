select symbol, ts_ingestion, count(*) as n
from {{ ref('stg_prices') }}
group by symbol, ts_ingestion
having count(*) > 1