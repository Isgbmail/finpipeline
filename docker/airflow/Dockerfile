FROM apache/spark:3.5.3-python3 AS spark

FROM apache/airflow:3.3.1

USER root
COPY --from=spark /opt/spark /opt/spark
COPY --from=spark /opt/java/openjdk /opt/java/openjdk
RUN chown -R airflow:root /opt/spark /opt/java/openjdk
ENV SPARK_HOME=/opt/spark \
    JAVA_HOME=/opt/java/openjdk \
    PATH=/opt/spark/bin:/opt/java/openjdk/bin:$PATH

USER airflow
RUN pip install --no-cache-dir "psycopg[binary]" minio python-dotenv
