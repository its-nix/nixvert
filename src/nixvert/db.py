import os
import re
from contextlib import contextmanager
from importlib.resources import files

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


class Database:
    def __init__(self, dsn=None, schema=None):
        self.dsn = dsn or os.environ["NIXVERT_DATABASE_URL"]
        self.schema = schema or os.environ.get("NIXVERT_DB_SCHEMA", "public")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", self.schema):
            raise ValueError("invalid database schema")

    @contextmanager
    def transaction(self):
        with psycopg.connect(self.dsn, row_factory=dict_row) as conn:
            conn.execute(
                sql.SQL("SET search_path TO {}, pg_catalog").format(sql.Identifier(self.schema))
            )
            yield conn

    def migrate(self):
        with self.transaction() as conn:
            conn.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self.schema))
            )
            conn.execute(files("nixvert").joinpath("schema.sql").read_text())

    def one(self, query, params=()):
        with self.transaction() as conn:
            return conn.execute(query, params or None).fetchone()

    def all(self, query, params=()):
        with self.transaction() as conn:
            return conn.execute(query, params or None).fetchall()
