import os
import sys
from pathlib import Path
from urllib.parse import quote_plus

import great_expectations as gx
import great_expectations.expectations as gxe
import yaml
from dotenv import load_dotenv
from great_expectations.checkpoint import UpdateDataDocsAction

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

SYMBOLS = yaml.safe_load(
    (ROOT / "config" / "symbols.yml").read_text(encoding="utf-8")
)["symbols"]

CONNECTION_STRING = (
    "postgresql+psycopg2://"
    f"{quote_plus(os.environ['POSTGRES_USER'])}:"
    f"{quote_plus(os.environ['POSTGRES_PASSWORD'])}"
    f"@localhost:{os.getenv('POSTGRES_PORT', '5433')}/{os.environ['POSTGRES_DB']}"
)
os.environ["POSTGRES_CONNECTION_STRING"] = CONNECTION_STRING

DATASOURCE = "warehouse"
ASSET = "prices_raw"
BATCH_DEF = "whole_table"
SUITE = "raw_prices_suite"
VALIDATION = "raw_prices_validation"
CHECKPOINT = "raw_prices_checkpoint"

context = gx.get_context(mode="file", project_root_dir=str(ROOT / "quality"))

# Configuration recréée à chaque exécution : tout reste défini dans ce fichier.
for store, name in [
    (context.checkpoints, CHECKPOINT),
    (context.validation_definitions, VALIDATION),
    (context.suites, SUITE),
    (context.data_sources, DATASOURCE),
]:
    try:
        store.delete(name)
    except Exception:
        pass

data_source = context.data_sources.add_postgres(
    name=DATASOURCE, connection_string=CONNECTION_STRING
)
asset = data_source.add_table_asset(
    name=ASSET, table_name="prices_raw", schema_name="raw"
)
batch_definition = asset.add_batch_definition_whole_table(BATCH_DEF)

suite = context.suites.add(gx.ExpectationSuite(name=SUITE))
suite.add_expectation(gxe.ExpectTableRowCountToBeBetween(min_value=1))
for column in ("symbol", "price", "ts_ingestion"):
    suite.add_expectation(gxe.ExpectColumnValuesToNotBeNull(column=column))
suite.add_expectation(
    gxe.ExpectColumnValuesToBeInSet(column="symbol", value_set=SYMBOLS)
)
suite.add_expectation(
    gxe.ExpectColumnValuesToBeBetween(
        column="price", min_value=0, strict_min=True, max_value=100000
    )
)
suite.add_expectation(
    gxe.ExpectColumnValuesToBeInSet(column="currency", value_set=["USD"])
)

validation_definition = context.validation_definitions.add(
    gx.ValidationDefinition(name=VALIDATION, data=batch_definition, suite=suite)
)
checkpoint = context.checkpoints.add(
    gx.Checkpoint(
        name=CHECKPOINT,
        validation_definitions=[validation_definition],
        actions=[UpdateDataDocsAction(name="update_data_docs")],
    )
)

result = checkpoint.run()

for validation_result in result.run_results.values():
    for r in validation_result.results:
        cfg = r.expectation_config
        status = "OK  " if r.success else "FAIL"
        print(f"[{status}] {cfg.type} {cfg.kwargs.get('column', '')}")

docs = ROOT / "quality" / "gx" / "uncommitted" / "data_docs" / "local_site" / "index.html"
print(f"\nSuccès global : {result.success}")
print(f"Rapport : {docs}")
sys.exit(0 if result.success else 1)