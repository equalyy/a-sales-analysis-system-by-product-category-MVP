import re
import sqlite3
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .db import get_db
from .reports import iso_date

catalog = Blueprint("catalog", __name__)

ENTITIES = {
    "categories": {
        "title": "Категория",
        "select": "SELECT * FROM categories WHERE id = ?",
        "insert": "INSERT INTO categories(name) VALUES (?)",
        "update": "UPDATE categories SET name = ? WHERE id = ?",
        "delete": "DELETE FROM categories WHERE id = ?",
        "conflict_field": "name",
        "conflict": "Категория с таким названием уже есть.",
        "in_use": "В категории есть товары или продажи. Удаление невозможно.",
    },
    "products": {
        "title": "Товар",
        "select": "SELECT * FROM products WHERE id = ?",
        "insert": "INSERT INTO products(sku, name, category_id) VALUES (?, ?, ?)",
        "update": "UPDATE products SET sku = ?, name = ?, category_id = ? WHERE id = ?",
        "delete": "DELETE FROM products WHERE id = ?",
        "conflict_field": "sku",
        "conflict": "Товар с таким артикулом уже есть.",
        "in_use": "У товара есть строки продаж. Удаление невозможно.",
    },
    "sales": {
        "title": "Продажа",
        "select": "SELECT * FROM sales WHERE id = ?",
        "insert": """INSERT INTO sales(date, product_id, category_id, quantity, price, cost)
                     VALUES (?, ?, ?, ?, ?, ?)""",
        "update": """UPDATE sales SET date = ?, product_id = ?, category_id = ?, quantity = ?,
                                      price = ?, cost = ? WHERE id = ?""",
        "delete": "DELETE FROM sales WHERE id = ?",
    },
}


def list_categories(db):
    return db.execute("SELECT id, name FROM categories ORDER BY id").fetchall()


@catalog.get("/catalog")
def index():
    db = get_db()
    categories = list_categories(db)
    products = db.execute(
        """SELECT p.id, p.sku, p.name, c.name AS category
           FROM products p JOIN categories c ON c.id = p.category_id ORDER BY p.sku"""
    ).fetchall()
    return render_template("catalog.html", categories=categories, products=products)


@catalog.get("/sales")
def sales():
    rows = get_db().execute(
        """SELECT s.*, p.sku, p.name AS product, c.name AS category
           FROM sales s JOIN products p ON p.id = s.product_id
                        JOIN categories c ON c.id = s.category_id
           ORDER BY s.date DESC, s.id DESC"""
    ).fetchall()
    return render_template("sales.html", sales=rows)


def list_url(kind):
    if kind == "sales":
        return url_for("catalog.sales")
    return url_for("catalog.index", _anchor=kind)


def read_text(values, key, limit, errors):
    value = values.get(key, "").strip()
    if not 1 <= len(value) <= limit:
        errors[key] = f"Введите от 1 до {limit} символов."
    return value


def selected_id(db, query, value):
    if re.fullmatch(r"[1-9][0-9]{0,18}", value) and int(value) <= 2**63 - 1:
        return db.execute(query, (int(value),)).fetchone()
    return None


def read_cents(values, key, errors):
    value = values.get(key, "").strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", value):
        errors[key] = "Введите неотрицательную сумму, до двух знаков после запятой."
        return 0
    rubles, _, cents = value.partition(".")
    return int(rubles) * 100 + int(cents.ljust(2, "0"))


def validated_values(db, kind, values, previous):
    errors = {}
    if kind == "categories":
        return (read_text(values, "name", 100, errors),), errors
    if kind == "products":
        sku = read_text(values, "sku", 50, errors)
        name = read_text(values, "name", 150, errors)
        category = selected_id(db, ENTITIES["categories"]["select"], values.get("category_id", ""))
        if category is None:
            errors["category_id"] = "Выберите существующую категорию."
        return (sku, name, category["id"] if category else None), errors

    day = values.get("date", "")
    if not iso_date(day):
        errors["date"] = "Укажите корректную дату."
    product = selected_id(db, ENTITIES["products"]["select"], values.get("product_id", ""))
    product_id = category_id = None
    if product is None:
        errors["product_id"] = "Выберите существующий товар."
    else:
        product_id = product["id"]
        category_id = product["category_id"]
        if previous is not None and product_id == previous["product_id"]:
            category_id = previous["category_id"]
    quantity = values.get("quantity", "").strip()
    if not re.fullmatch(r"[1-9][0-9]{0,8}", quantity):
        errors["quantity"] = "Введите целое число от 1 до 999 999 999."
    price = read_cents(values, "price", errors)
    cost = read_cents(values, "cost", errors)
    return (day, product_id, category_id, quantity, price, cost), errors


@catalog.route("/manage/<kind>/new", methods=["GET", "POST"])
@catalog.route("/manage/<kind>/<int(max=9223372036854775807):record_id>", methods=["GET", "POST"])
def edit(kind, record_id=None):
    entity = ENTITIES.get(kind)
    if entity is None:
        abort(404)
    db = get_db()
    errors = {}
    previous = None
    status = 200
    if request.method == "POST":
        db.execute("BEGIN IMMEDIATE")
    if record_id is not None:
        previous = db.execute(entity["select"], (record_id,)).fetchone()
        if previous is None:
            abort(404)

    if request.method == "POST":
        values = request.form
        params, errors = validated_values(db, kind, values, previous)
        if not errors:
            try:
                if previous is None:
                    db.execute(entity["insert"], params)
                else:
                    db.execute(entity["update"], (*params, record_id))
                db.commit()
            except sqlite3.IntegrityError as exc:
                db.rollback()
                if exc.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
                    raise
                errors[entity["conflict_field"]] = entity["conflict"]
                status = 409
            else:
                flash("Запись сохранена.", "success")
                return redirect(list_url(kind), code=303)
        else:
            db.rollback()
            status = 422
    else:
        values = dict(previous) if previous is not None else {}
        if kind == "sales":
            values.setdefault("date", date.today().isoformat())
            for key in ("price", "cost"):
                if key in values:
                    rubles, cents = divmod(values[key], 100)
                    values[key] = f"{rubles}.{cents:02d}"

    categories = list_categories(db) if kind == "products" else []
    products = db.execute("SELECT id, sku, name FROM products ORDER BY sku").fetchall() if kind == "sales" else []
    return render_template(
        "edit.html", kind=kind, title=entity["title"], record_id=record_id, values=values,
        errors=errors, categories=categories, products=products, back=list_url(kind),
    ), status


@catalog.post("/manage/<kind>/<int(max=9223372036854775807):record_id>/delete")
def delete(kind, record_id):
    entity = ENTITIES.get(kind)
    if entity is None:
        abort(404)
    db = get_db()
    try:
        with db:
            if db.execute(entity["delete"], (record_id,)).rowcount == 0:
                abort(404)
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorname not in ("SQLITE_CONSTRAINT_FOREIGNKEY", "SQLITE_CONSTRAINT_TRIGGER"):
            raise
        return render_template(
            "error.html", heading="Запись используется", message=entity["in_use"], back=list_url(kind)
        ), 409
    flash("Запись удалена.", "success")
    return redirect(list_url(kind), code=303)
