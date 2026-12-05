from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

with DAG(
    dag_id="load_lake_to_warehouse",
    description="Charge les nouveaux fichiers JSONL du lac S3 vers le warehouse Postgres",
    start_date=datetime(2026, 10, 1),
    schedule="*/5 * * * *",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=30)},
    tags=["fin-pipeline"],
):
    BashOperator(
        task_id="load_to_postgres",
        bash_command="python /opt/airflow/ingestion/load_to_postgres.py",
        env={
            "POSTGRES_HOST": "postgres",
            "POSTGRES_PORT": "5432",
            "S3_ENDPOINT": "rustfs:9000",
        },
        append_env=True,
    )
