from pyspark.sql import functions as F

from spark_session import create_spark_session

spark = (
    create_spark_session("silver_prices")
)
spark.sparkContext.setLogLevel("WARN")

# 1. Lecture du lac brut
raw = spark.read.option("recursiveFileLookup", "true").json("s3a://raw/")
print(f"Lignes brutes : {raw.count()}")
raw.printSchema()
raw.show(3, truncate=False)

# 2. Nettoyage : types, valeurs valides, doublons
silver = (
    raw.select(
        F.col("symbol").cast("string"),
        F.to_timestamp("ts_ingestion").alias("ts"),
        F.round(F.col("price").cast("double"), 4).alias("price"),
        F.col("currency").cast("string"),
        F.col("source").cast("string"),
    )
    .where(F.col("symbol").isNotNull() & F.col("ts").isNotNull())
    .where(F.col("price") > 0)
    .dropDuplicates(["symbol", "ts", "price"])
    .withColumn("trade_date", F.to_date("ts"))
)
print(f"Lignes silver : {silver.count()}")

# 3. Écriture Parquet partitionnée par date
(
    silver.write.mode("overwrite")
    .partitionBy("trade_date")
    .parquet("s3a://silver/prices/")
)

silver.orderBy("symbol", "ts").show(5, truncate=False)
spark.stop()