# LocalAzure

A local-only mini Azure control plane. Everything runs on this machine — no cloud account, no network services, no build step.

    pip install -r requirements.txt
    python run.py      # http://127.0.0.1:8000

Open <http://127.0.0.1:8000> — the dashboard is the first screen.

## What's included

- **Dashboard** — service overview, totals, recent runs, and global search across every service. Press `/` to focus search.
- **Resource Groups** — logical containers for all resources. Create/edit/delete, tags, location, locks, resource assignment, move between groups, bulk discover, cascade delete, JSON template export.
- **Blob Storage** — upload/download/delete files under `data/blob`, optionally straight into a resource group.
- **Data Factory** — pipelines with `copy`, `sql` and `notebook` activities; every run is logged and shown in Monitor.
- **Databricks** — notebooks with SQL and Python cells executed against the local DuckDB lake.
- **SQL Lake** — a DuckDB query console with table browsing.
- **Cosmos DB for NoSQL** — databases, containers and JSON items with partition keys and a Cosmos SQL query console (`SELECT … FROM c [WHERE …] [ORDER BY …] [LIMIT n]`, plus `COUNT(*)` and `VALUE`). Reports simulated RU charge.
- **MongoDB** — databases, collections and document CRUD with filters (`$gt`, `$in`, `$regex`, `$and`, `$or`, …), update operators (`$set`, `$inc`, `$push`, `$unset`, …) and aggregation stages (`$match`, `$group`, `$sort`, `$project`, `$limit`, `$skip`, `$count`).
- **Monitor** — last 30 pipeline runs with status, duration and logs.
- **Scheduler** — add `everySeconds` to a pipeline spec to run it periodically.

Every resource (blob, pipeline, notebook, table, Cosmos container, Mongo collection) belongs to at most one resource group. Assigning from either side stays in sync; deleting a resource removes its group membership. Cosmos/Mongo documents are included in global search.

The two document databases are local simulators backed by SQLite JSON — no Docker, daemon or cloud connection required.

## First run

Seeding creates `raw/sales.csv`, the `enrich` notebook, the `daily_sales` pipeline, a Cosmos DB `shop` with container `orders` (partition key `/region`), a MongoDB `catalog` with collection `products`, and a default resource group `localazure-core`. Run `daily_sales` in Data Factory to create `sales_raw` and `sales_by_region`, then use **Auto-assign all unassigned resources** in a group to pull them in.

## Main endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/overview` | Dashboard counts, services, recent runs |
| GET | `/api/search?q=…` | Global search across all services, documents and run logs |
| GET | `/api/catalog` | All resources with their group |
| GET/POST | `/api/rg` | List / create resource groups |
| GET/PUT/DELETE | `/api/rg/{name}` | Detail / update / delete (`?cascade=true` deletes contents) |
| POST | `/api/rg/{name}/lock` | Lock or unlock a group |
| GET | `/api/rg/{name}/template` | Export group as JSON template |
| POST/DELETE | `/api/rg/{name}/resources` | Assign / unassign a resource |
| POST | `/api/rg/{name}/discover` | Assign all unassigned resources |
| GET/POST/DELETE | `/api/blob` | List / upload (`?path=…&rg=…`) / delete |
| GET/POST/PUT/DELETE | `/api/pipelines` | Pipelines, run, save, delete |
| GET/POST/PUT/DELETE | `/api/notebooks` | Notebooks, run, save, delete |
| POST | `/api/sql` | Run a DuckDB query |
| GET | `/api/tables`, `/api/runs` | Tables and run history |
| GET/POST/DELETE | `/api/cosmos/databases[/{db}]` | Cosmos databases |
| GET/POST/DELETE | `/api/cosmos/{db}/containers[/{container}]` | Cosmos containers |
| GET/POST | `/api/cosmos/{db}/{container}/items[/{id}]` | List/upsert/get/delete items |
| POST | `/api/cosmos/{db}/{container}/query` | Cosmos SQL query |
| GET/POST/DELETE | `/api/mongo/databases[/{db}]` | MongoDB databases |
| GET/POST/DELETE | `/api/mongo/{db}/collections[/{collection}]` | MongoDB collections |
| POST | `/api/mongo/{db}/{coll}/{op}` | `find`, `insert`, `update`, `delete`, `count`, `aggregate` |

## Layout

    frontend/   index.html, style.css, app.js (vanilla JS, no build step)
    backend/    main.py, routes/ (HTTP), services/ (storage, pipelines, notebooks, resources, cosmos_engine, mongo_engine, scheduler)
    db/         schema.sql, database.py (SQLite metadata + DuckDB lake), seed.py
    data/       blobs, meta.db, lake.duckdb (created at runtime)

Hash routes make any view linkable, e.g. `/#rg/localazure-core`, `/#cosmos/shop/orders` or `/#mongo/catalog/products`.
