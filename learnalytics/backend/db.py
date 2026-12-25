"""Small helpers around psycopg: one connection (and one transaction) per request."""
import os

import psycopg
from flask import g
from psycopg.rows import dict_row


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row,
                           prepare_threshold=None)  # works with pooled hosts such as Neon


def db():
    if "db" not in g:
        g.db = connect()
    return g.db


def run(sql, *params):
    return db().execute(sql, params or None)


def one(sql, *params):
    return run(sql, *params).fetchone()


def many(sql, *params):
    return run(sql, *params).fetchall()
