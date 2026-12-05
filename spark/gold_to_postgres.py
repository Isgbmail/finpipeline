import os

from spark_session import create_spark_session

spark = (
    create_spark_session("gold_to_postgres")
)
spark.sparkContext.setLogLevel("WARN")

gold = spark.read.parquet("s3a://gold/price_bars_1m/")
print(f"Bougies gold lues : {gold.count()}")

url = f"jdbc:postgresql://{os.environ['POSTGRES_HOST']}:5432/{os.environ['POSTGRES_DB']}"

(
    gold.write.format("jdbc")
    .option("url", url)
    .option("dbtable", "gold.price_bars_1m")
    .option("user", os.environ["POSTGRES_USER"])
    .option("password", os.environ["POSTGRES_PASSWORD"])
    .option("driver", "org.postgresql.Driver")
    .option("truncate", "true")
    .mode("overwrite")
    .save()
)
print("Écriture dans gold.price_bars_1m terminée")
spark.stop()