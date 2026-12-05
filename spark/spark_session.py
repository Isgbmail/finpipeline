import os

from pyspark.sql import SparkSession


def create_spark_session(app_name: str) -> SparkSession:
    required = ("S3_ENDPOINT", "S3_USER", "S3_PASSWORD")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"Missing required object-store settings: {', '.join(missing)}")

    return (
        SparkSession.builder.appName(app_name)
        .config("spark.hadoop.fs.s3a.endpoint", f"http://{os.environ['S3_ENDPOINT']}")
        .config("spark.hadoop.fs.s3a.access.key", os.environ["S3_USER"])
        .config("spark.hadoop.fs.s3a.secret.key", os.environ["S3_PASSWORD"])
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
        .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
        .getOrCreate()
    )
