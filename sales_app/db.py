import json
import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA = Path(__file__).with_name("schema.sql")
EXAMPLES = SCHEMA.parent.parent / "examples" / "demo.json"


def connect():
    db = sqlite3.connect(current_app.config["DATABASE"])
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(error=None):
    if (db := g.pop("db", None)) is not None:
        db.close()


def load_demo(db):
    """Call within an IMMEDIATE transaction so concurrent starts seed once."""
    marker = db.execute("SELECT 1 FROM setup WHERE key = 'demo_v1'").fetchone()
    if marker:
        return False

    data = json.loads(EXAMPLES.read_text(encoding="utf-8"))
    categories = {}
    for category in data["categories"]:
        db.execute("INSERT OR IGNORE INTO categories(name) VALUES (?)", (category,))
        row = db.execute("SELECT id FROM categories WHERE name = ?", (category,)).fetchone()
        categories[category] = row["id"]

    products = {}
    for product in data["products"]:
        values = (product["sku"], product["name"], categories[product["category"]])
        product_id = db.execute(
            "INSERT INTO products(sku, name, category_id) VALUES (?, ?, ?)", values
        ).lastrowid
        products[product["sku"]] = (product_id, values[2])

    values = [
        (sale["date"], *products[sale["sku"]], sale["quantity"], sale["price"], sale["cost"])
        for sale in data["sales"]
    ]
    db.executemany(
        """INSERT INTO sales(date, product_id, category_id, quantity, price, cost, is_demo)
           VALUES (?, ?, ?, ?, ?, ?, 1)""",
        values,
    )
    db.execute("INSERT INTO setup(key) VALUES ('demo_v1')")
    return True


def initialize():
    database = Path(current_app.config["DATABASE"])
    database.parent.mkdir(parents=True, exist_ok=True)
    db = connect()
    try:
        db.executescript(SCHEMA.read_text(encoding="utf-8"))
        with db:
            db.execute("BEGIN IMMEDIATE")
            initialized = db.execute("SELECT 1 FROM setup WHERE key = 'initialized'").fetchone()
            if initialized is None:
                occupied = any(
                    db.execute(query).fetchone()
                    for query in (
                        "SELECT 1 FROM categories LIMIT 1",
                        "SELECT 1 FROM products LIMIT 1",
                        "SELECT 1 FROM sales LIMIT 1",
                    )
                )
                if current_app.config["SEED_DEMO"] and not occupied:
                    load_demo(db)
                db.execute("INSERT INTO setup(key) VALUES ('initialized')")
    finally:
        db.close()
