with source as (

    select * from {{ source('raw', 'prices_raw') }}

),

ranked as (

    select
        *,
        row_number() over (
            partition by symbol, ts_ingestion
            order by loaded_at, s3_key
        ) as rn
    from source

)

select
    symbol,
    price::numeric(18, 4) as price,
    currency,
    source,
    ts_ingestion,
    s3_key,
    loaded_at
from ranked
where rn = 1
