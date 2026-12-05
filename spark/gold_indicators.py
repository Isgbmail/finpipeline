from pyspark.sql import Window
from pyspark.sql import functions as F

from spark_session import create_spark_session

spark = create_spark_session("gold_indicators")
spark.conf.set("spark.sql.session.timeZone", "UTC")
spark.sparkContext.setLogLevel("WARN")

silver = spark.read.parquet("s3a://silver/prices/")
print(f"Lignes silver lues : {silver.count()}")

# 1. Bougies de 1 minute par action (OHLC)
bars = (
    silver.groupBy("symbol", F.window("ts", "1 minute").alias("w"))
    .agg(
        F.min_by("price", "ts").alias("open"),
        F.max("price").alias("high"),
        F.min("price").alias("low"),
        F.max_by("price", "ts").alias("close"),
        F.avg("price").alias("avg_price"),
        F.count("*").alias("n_ticks"),
    )
    .withColumn("bar_ts", F.col("w.start"))
    .drop("w")
)

# 2. Indicateurs sur fenêtre glissante, par action
w = Window.partitionBy("symbol").orderBy("bar_ts")
gold = (
    bars.withColumn("prev_close", F.lag("close").over(w))
    .withColumn("change_pct", (F.col("close") / F.col("prev_close") - 1) * 100)
    .withColumn("sma_5", F.avg("close").over(w.rowsBetween(-4, 0)))
    .withColumn("volatility_10", F.stddev("change_pct").over(w.rowsBetween(-9, 0)))
    .withColumn("trade_date", F.to_date("bar_ts"))
    .drop("prev_close")
)
print(f"Bougies gold : {gold.count()}")

# 3. Écriture Parquet partitionnée par date
(
    gold.write.mode("overwrite")
    .partitionBy("trade_date")
    .parquet("s3a://gold/price_bars_1m/")
)

gold.orderBy("symbol", "bar_ts").show(12, truncate=False)
spark.stop()