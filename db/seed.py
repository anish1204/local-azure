"""Demo data so the app is useful on first start."""
import json, shutil, time
from db.database import BLOB, M
from backend.services import cosmos_engine as ce, eventhub_engine as eh, lakehouse_engine as lh, mongo_engine as me, resources as rs

DEFAULT_GROUP = "localazure-core"
DEFAULT_LAKEHOUSE = "local-lakehouse"

COSMOS_ITEMS = [
    {"id": "o1", "region": "North", "customer": "Ava", "amount": 120, "status": "shipped"},
    {"id": "o2", "region": "South", "customer": "Ben", "amount": 75, "status": "pending"},
    {"id": "o3", "region": "North", "customer": "Cyd", "amount": 240, "status": "shipped"},
    {"id": "o4", "region": "West", "customer": "Dee", "amount": 55, "status": "pending"},
]

MONDOCS = [
    {"_id": "p1", "name": "Laptop", "category": "electronics", "price": 1200, "stock": 12, "tags": ["new", "pro"]},
    {"_id": "p2", "name": "Desk", "category": "furniture", "price": 320, "stock": 5, "tags": ["new"]},
    {"_id": "p3", "name": "Mouse", "category": "electronics", "price": 25, "stock": 40, "tags": ["sale"]},
    {"_id": "p4", "name": "Chair", "category": "furniture", "price": 180, "stock": 0, "tags": ["sale", "new"]},
]


def _seed_core():
    f = BLOB / "raw" / "sales.csv"
    f.parent.mkdir(exist_ok=True)
    f.write_text("order_id,region,qty,price\n1,South,3,20\n2,North,1,50\n3,South,2,20\n"
                 "4,West,5,10\n5,North,2,50\n6,West,1,10\n")
    nb = {"cells": [
        {"type": "sql", "code": "create or replace table sales_by_region as select region, sum(qty*price) revenue from sales_raw group by 1"},
        {"type": "python", "code": "print(df('select * from sales_by_region order by revenue desc').to_string(index=False))"}]}
    pl = {"activities": [
        {"name": "ingest", "type": "copy", "source": "raw/sales.csv", "sink": "table:sales_raw"},
        {"name": "archive", "type": "copy", "source": "raw/sales.csv", "sink": "curated/sales.csv"},
        {"name": "check", "type": "sql", "query": "select count(*) from sales_raw"},
        {"name": "transform", "type": "notebook", "notebook": "enrich"}]}
    M("insert into notebooks values(?,?)", ("enrich", json.dumps(nb)))
    M("insert into pipelines values(?,?)", ("daily_sales", json.dumps(pl)))


EH_EVENTS = [
    {"body": {"device": "sensor-1", "temp": 22.4, "unit": "C"}, "properties": {"source": "seed"}, "partitionKey": "sensor-1"},
    {"body": {"device": "sensor-2", "temp": 23.1, "unit": "C"}, "properties": {"source": "seed"}, "partitionKey": "sensor-2"},
    {"body": {"device": "sensor-1", "temp": 22.8, "unit": "C"}, "properties": {"source": "seed"}, "partitionKey": "sensor-1"},
]


def _ensure_doc_dbs():
    if not M("select 1 from cosmos_databases where name='shop'"):
        ce.create_database("shop")
        ce.create_container("shop", "orders", "/region")
        for item in COSMOS_ITEMS:
            ce.upsert_item("shop", "orders", item)
    if not M("select 1 from mongo_databases where name='catalog'"):
        me.create_database("catalog")
        me.create_collection("catalog", "products")
        me.insert("catalog", "products", MONDOCS)


def _ensure_eventhubs():
    if not M("select 1 from eventhub_namespaces where name='telemetry-ns'"):
        eh.create_namespace("telemetry-ns")
        eh.create_eventhub("telemetry-ns", "device-events", 2)
        eh.send_events("telemetry-ns", "device-events", EH_EVENTS)


def _ensure_lakehouse():
    if not M("select 1 from lakehouses where name=?", (DEFAULT_LAKEHOUSE,)):
        lh.create(DEFAULT_LAKEHOUSE, "Default lakehouse with Files, Tables and a SQL endpoint", "local")
    source = BLOB / "raw" / "sales.csv"
    if source.is_file():
        target = lh.fpath(DEFAULT_LAKEHOUSE, "raw/sales.csv")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    if not M("select 1 from lakehouse_tables where lakehouse=? and name=?", (DEFAULT_LAKEHOUSE, "sales_lake")):
        if lh.fpath(DEFAULT_LAKEHOUSE, "raw/sales.csv").is_file():
            lh.load_table(DEFAULT_LAKEHOUSE, "sales_lake", "raw/sales.csv")
    if not M("select 1 from lakehouse_shortcuts where lakehouse=? and name=?", (DEFAULT_LAKEHOUSE, "raw_blob")):
        lh.add_shortcut(DEFAULT_LAKEHOUSE, "raw_blob", "blob://raw/sales.csv")


def _ensure_group():
    if not M("select 1 from resource_groups where name=?", (DEFAULT_GROUP,)):
        M("insert into resource_groups(name,location,description,tags,created_at) values(?,?,?,?,?)",
          (DEFAULT_GROUP, "local", "Default group created during first-run seeding",
           json.dumps({"env": "local", "source": "seed"}), time.time()))
    for kind, name in (("blob", "raw/sales.csv"), ("blob", "curated/sales.csv"),
                       ("pipeline", "daily_sales"), ("notebook", "enrich"),
                       ("table", "sales_raw"), ("table", "sales_by_region"),
                        ("cosmos", "shop/orders"), ("mongo", "catalog/products"),
                        ("eventhub", "telemetry-ns/device-events"),
                        ("lakehouse", DEFAULT_LAKEHOUSE)):
        try:
            rs.assign(DEFAULT_GROUP, kind, name)
        except (ValueError, LookupError):
            pass


def seed():
    if not M("select 1 from pipelines"):
        _seed_core()
    _ensure_doc_dbs()
    _ensure_eventhubs()
    _ensure_lakehouse()
    _ensure_group()
