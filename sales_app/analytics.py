import csv
import io
from decimal import Decimal

from flask import Blueprint, Response, abort, render_template, request, url_for

from .catalog import list_categories
from .db import get_db
from .reports import Totals, category_detail, category_report, csv_text, filter_period, percentage

analytics = Blueprint("analytics", __name__)


def summary():
    db = get_db()
    categories = list_categories(db)
    start, end, errors = filter_period(db, request.args)
    checked = set(request.args.getlist("category"))
    selected = [
        item["id"] for item in categories
        if "selection" not in request.args or str(item["id"]) in checked
    ]
    grouped, total = category_report(db, start, end) if not errors else ({}, Totals())
    rows = sorted(
        ((category, grouped.get(category["id"], Totals()))
         for category in categories if category["id"] in selected),
        key=lambda row: (-row[1].revenue, row[0]["name"]),
    )
    visible = Totals(
        revenue=sum(metrics.revenue for _, metrics in rows),
        units=sum(metrics.units for _, metrics in rows),
        profit=sum(metrics.profit for _, metrics in rows),
    )
    return {
        "start": start, "end": end, "errors": errors, "categories": categories,
        "selected": selected, "rows": rows, "total": total, "visible": visible,
    }


@analytics.get("/")
def index():
    context = summary()
    db = get_db()
    if db.execute("SELECT 1 FROM sales WHERE is_demo = 1 LIMIT 1").fetchone():
        mixed = db.execute("SELECT 1 FROM sales WHERE is_demo = 0 LIMIT 1").fetchone()
        context["data_label"] = "Учебные и собственные данные" if mixed else "Учебные данные"
    rows = context["rows"]
    total = context["total"]
    detail_urls = {
        category["id"]: url_for(
            "analytics.detail", category_id=category["id"], start=context["start"],
            end=context["end"], selection=1, category=context["selected"],
        )
        for category, _ in rows
    }
    shares = [
        (category["name"], metrics.revenue, metrics.share(total), detail_urls[category["id"]])
        for category, metrics in rows
    ]
    hidden = total.revenue - context["visible"].revenue
    if hidden:
        shares.append(("Скрытые категории", hidden, percentage(hidden, total.revenue), None))

    context.update(
        summary_url="#summary",
        detail_urls=detail_urls,
        shares=shares,
        chart_data={
            "labels": [category["name"] for category, _ in rows],
            "revenue": [metrics.revenue for _, metrics in rows],
            "profit": [metrics.profit for _, metrics in rows],
            "urls": list(detail_urls.values()),
        },
    )
    return render_template("dashboard.html", **context), 400 if context["errors"] else 200


@analytics.get("/categories/<int(max=9223372036854775807):category_id>")
def detail(category_id):
    db = get_db()
    category = db.execute("SELECT id, name FROM categories WHERE id = ?", (category_id,)).fetchone()
    if category is None:
        abort(404)
    start, end, errors = filter_period(db, request.args)
    products, trend, total = category_detail(db, category_id, start, end) if not errors else ([], [], Totals())
    chart_data = {
        "labels": [label for label, _ in trend],
        "revenue": [metrics.revenue for _, metrics in trend],
        "profit": [metrics.profit for _, metrics in trend],
    }
    selected = request.args.getlist("category")
    filtered = "selection" in request.args
    summary_url = url_for(
        "analytics.index", start=start, end=end, selection=1 if filtered else None,
        category=selected, _anchor="summary",
    )
    return render_template(
        "detail.html", category=category, start=start, end=end, products=products, trend=trend,
        total=total, errors=errors, chart_data=chart_data, selected=selected, filtered=filtered,
        summary_url=summary_url,
    ), 400 if errors else 200


def csv_number(value):
    return "" if value is None else format(value, ".2f").replace(".", ",")


@analytics.get("/summary.csv")
def export():
    context = summary()
    if context["errors"]:
        abort(400, description=next(iter(context["errors"].values())))

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow([
        "Начало периода", "Конец периода", "Категория", "Выручка, ₽",
        "Доля от выручки всех категорий периода, %", "Единицы, шт.",
        "Валовая прибыль, ₽", "Маржинальность, %",
    ])
    for category, metrics in context["rows"]:
        writer.writerow([
            context["start"], context["end"], csv_text(category["name"]),
            csv_number(Decimal(metrics.revenue).scaleb(-2)), csv_number(metrics.share(context["total"])),
            metrics.units, csv_number(Decimal(metrics.profit).scaleb(-2)), csv_number(metrics.margin),
        ])
    return Response(
        buffer.getvalue().encode("utf-8-sig"), content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=sales-summary.csv"},
    )
