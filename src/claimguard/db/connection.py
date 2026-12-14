"""Explicit PostgreSQL connection factory; no import-time connection."""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg import Connection
from psycopg.rows import dict_row


def database_url() -> str:
    value = os.getenv("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL is required; history failure must not silently approve claims")
    return value


@contextmanager
def transaction() -> Iterator[Connection]:
    with psycopg.connect(database_url(), row_factory=dict_row, autocommit=False) as connection:
        with connection.transaction():
            yield connection

