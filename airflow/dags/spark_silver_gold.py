from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

SPARK_SUBMIT = (
    "/opt/spark/bin/spark-submit "
    "--master spark://spark-master:7077 "
    "--deploy-mode client "
    "--conf spark.driver.host=$(hostname -i) "
    "--conf spark.driver.bindAddress=0.0.0.0 "
    "--executor-memory 1g --total-executor-cores 2 "
)

with DAG(
    dag_id="spark_silver_gold",
    description="Spark : raw -> silver (nettoyage) puis silver -> gold (indicateurs)",
    start_date=datetime(2026, 10, 1),
    schedule="*/10 * * * *",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(seconds=60)},
    tags=["fin-pipeline", "spark"],
):
    silver = BashOperator(
        task_id="silver_prices",
        bash_command=SPARK_SUBMIT + "/opt/spark/jobs/silver_prices.py",
    )
    gold = BashOperator(
        task_id="gold_indicators",
        bash_command=SPARK_SUBMIT + "/opt/spark/jobs/gold_indicators.py",
    )
    publish = BashOperator(
        task_id="publish_gold_to_postgres",
        bash_command=SPARK_SUBMIT + "/opt/spark/jobs/gold_to_postgres.py",
    )

    silver >> gold >> publish