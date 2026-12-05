select *
from {{ ref('stg_prices') }}
where price <= 0