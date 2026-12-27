create table if not exists pipelines(name text primary key, spec text);
create table if not exists notebooks(name text primary key, spec text);
create table if not exists runs(id integer primary key autoincrement, pipeline text,
  trigger text, status text, started real, ended real, log text);
create table if not exists resource_groups(
  name text primary key,
  location text not null default 'local',
  description text not null default '',
  tags text not null default '{}',
  created_at real not null,
  locked integer not null default 0
);
create table if not exists resources(
  id integer primary key autoincrement,
  rg text not null,
  kind text not null,
  name text not null,
  created_at real not null,
  foreign key(rg) references resource_groups(name) on delete cascade,
  unique(kind, name)
);
create index if not exists idx_resources_rg on resources(rg);

create table if not exists cosmos_databases(name text primary key, created_at real not null);
create table if not exists cosmos_containers(
  db text not null, name text not null, partition_key text not null default '/id',
  created_at real not null, primary key(db, name),
  foreign key(db) references cosmos_databases(name) on delete cascade
);
create table if not exists cosmos_items(
  id text not null, db text not null, container text not null, pk text not null,
  doc text not null, created_at real not null, primary key(db, container, id),
  foreign key(db, container) references cosmos_containers(db, name) on delete cascade
);

create table if not exists mongo_databases(name text primary key, created_at real not null);
create table if not exists mongo_collections(
  db text not null, name text not null, created_at real not null, primary key(db, name),
  foreign key(db) references mongo_databases(name) on delete cascade
);
create table if not exists mongo_documents(
  id text not null, db text not null, collection text not null, doc text not null,
  created_at real not null, primary key(db, collection, id),
  foreign key(db, collection) references mongo_collections(db, name) on delete cascade
);

create table if not exists lakehouses(
  name text primary key, description text not null default '', location text not null default 'local',
  created_at real not null
);
create table if not exists lakehouse_tables(
  lakehouse text not null, name text not null, source_file text not null default '',
  created_at real not null, primary key(lakehouse, name),
  foreign key(lakehouse) references lakehouses(name) on delete cascade
);
create table if not exists lakehouse_shortcuts(
  lakehouse text not null, name text not null, target text not null, created_at real not null,
  primary key(lakehouse, name), foreign key(lakehouse) references lakehouses(name) on delete cascade
);

create table if not exists eventhub_namespaces(name text primary key, created_at real not null);
create table if not exists eventhubs(
  ns text not null, name text not null, partition_count integer not null default 2,
  created_at real not null, primary key(ns, name),
  foreign key(ns) references eventhub_namespaces(name) on delete cascade
);
create table if not exists eventhub_consumer_groups(
  ns text not null, eventhub text not null, name text not null, created_at real not null,
  primary key(ns, eventhub, name),
  foreign key(ns, eventhub) references eventhubs(ns, name) on delete cascade
);
create table if not exists eventhub_events(
  id text not null primary key, ns text not null, eventhub text not null, partition_id integer not null,
  body text not null, properties text not null default '{}', offset text not null,
  enqueued_at real not null, sequence_number integer not null, partition_key text,
  foreign key(ns, eventhub) references eventhubs(ns, name) on delete cascade
);
create index if not exists idx_eventhub_events_hub on eventhub_events(ns, eventhub, partition_id, sequence_number);
