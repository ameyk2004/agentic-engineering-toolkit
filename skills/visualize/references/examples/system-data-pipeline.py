"""CONCEPTUAL data pipeline: clickstream analytics, ingest → stream + batch → lakehouse → BI.

A pipeline is one long chain — left-to-right it becomes a 3000 px strip. Fold
it into a U with grid cells (at=(col, row)): ingest runs along the top, the
stream and batch jobs drop into the lakehouse, and the query side comes back
along the bottom. Everything after the collector is asynchronous (dashed).
Data-platform icons come from the data: library (icon="data:Trino").

    python3 ../../scripts/viz.py system-data-pipeline.py   # build + lint + PNG (in cwd)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
from system import System  # noqa: E402

s = System("Clickstream analytics pipeline (conceptual)", level=3, numbered=True)

s.node("sdk", "Web / mobile SDK", kind="client", icon="it:Device", tech="JS · iOS · Android",
       note="batches 20 events / 10 s", at=(0, 0))
s.node("col", "Collector", kind="service", icon="it:Settings", tech="Go · 6 pods",
       note="schema check, server ts", at=(1, 0))
s.node("raw", "clicks.raw", kind="topic", tech="Kafka · 24 partitions", note="key session_id · 7 d", at=(2, 0))
s.node("flink", "Sessionizer", kind="worker", tech="Flink · exactly-once", note="30 min session gap",
       at=(3, 0))
s.node("dlq", "clicks.invalid", kind="topic", tech="Kafka", tone="err", at=(1, 1))
s.node("spark", "Nightly rollup", kind="job", tech="Spark · 02:00 UTC", note="late events, backfill",
       at=(2, 1))
s.node("tables", "events · sessions", kind="warehouse", icon="data:Iceberg", tech="Iceberg on S3",
       note="Parquet, partitioned by day", at=(3, 1))
s.node("trino", "Trino", kind="service", icon="data:Trino", tech="SQL engine", at=(2, 2))
s.node("bi", "Dashboards", kind="webapp", icon="data:Superset", tech="Superset", at=(1, 2))

s.edge("sdk", "col", "POST /v1/events")
s.edge("col", "raw", "produce acks=all", async_=True)
s.edge("col", "dlq", "schema reject", async_=True, tone="err", step=False)
s.edge("raw", "flink", "consume", async_=True)
s.edge("flink", "tables", "commit every 1 min", async_=True)
s.edge("raw", "spark", "read offset range", async_=True)
s.edge("spark", "tables", "MERGE daily_agg", async_=True)
s.edge("tables", "trino", "scan, partition-pruned")
s.edge("trino", "bi", "SQL result rows")

print("\n".join(s.check()) or "check: clean")
s.render().save(sys.argv[1] if len(sys.argv) > 1 else "system-data-pipeline.excalidraw")
