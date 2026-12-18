# Schema v1
SQLAlchemy creates the initial schema idempotently at boot for SQLite and PostgreSQL. SQL snapshots for both engines are included. They are for fresh databases, not destructive migration. There is no automatic versioned upgrade runner yet; introduce Alembic before the first incompatible schema change. Back up before upgrades.
