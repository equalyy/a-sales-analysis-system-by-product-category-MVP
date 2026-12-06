from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import re

MONTHS = (
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август",
    "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
)


def iso_date(value):
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


@dataclass
class Totals:
    revenue: int = 0
    units: int = 0
    profit: int = 0

    def add_sale(self, sale):
        quantity = sale["quantity"]
        self.revenue += quantity * sale["price"]
        self.profit += quantity * (sale["price"] - sale["cost"])
        self.units += quantity

    @property
    def margin(self):
        return percentage(self.profit, self.revenue)

    def share(self, total):
        return percentage(self.revenue, total.revenue)


def percentage(numerator, denominator):
    return Decimal(numerator) * 100 / denominator if denominator else None


def number(value, places=0):
    if value is None:
        return "—"
    return format(value, f",.{places}f").replace(",", "\u00a0").replace(".", ",")


def money(cents):
    return number(Decimal(cents).scaleb(-2), 2) + "\u00a0₽"


def percent(value):
    return number(value, 2) + "\u00a0%" if value is not None else "—"


def filter_period(db, args):
    bounds = db.execute("SELECT min(date) AS start, max(date) AS end FROM sales").fetchone()
    today = date.today()
    start = args.get("start", bounds["start"] or today.replace(day=1).isoformat())
    end = args.get("end", bounds["end"] or today.isoformat())
    errors = {}
    if not iso_date(start):
        errors["start"] = "Укажите корректную дату начала."
    if not iso_date(end):
        errors["end"] = "Укажите корректную дату окончания."
    elif "start" not in errors and start > end:
        errors["end"] = "Дата окончания должна быть не раньше начала."
    return start, end, errors


def category_report(db, start, end):
    grouped = defaultdict(Totals)
    total = Totals()
    sales = db.execute(
        "SELECT category_id, quantity, price, cost FROM sales WHERE date BETWEEN ? AND ?",
        (start, end),
    )
    for sale in sales:
        grouped[sale["category_id"]].add_sale(sale)
        total.add_sale(sale)
    return grouped, total


def category_detail(db, category_id, start, end):
    products = {}
    months = defaultdict(Totals)
    total = Totals()
    sales = db.execute(
        """SELECT s.date, s.product_id, s.quantity, s.price, s.cost, p.name, p.sku
           FROM sales s JOIN products p ON s.product_id = p.id
           WHERE s.category_id = ? AND s.date BETWEEN ? AND ?""",
        (category_id, start, end),
    )
    for sale in sales:
        product_id = sale["product_id"]
        if product_id not in products:
            products[product_id] = (sale["name"], sale["sku"], Totals())
        products[product_id][2].add_sale(sale)
        months[sale["date"][:7]].add_sale(sale)
        total.add_sale(sale)

    trend = []
    month = date.fromisoformat(start).replace(day=1)
    while month.isoformat()[:7] <= end[:7]:
        trend.append((f"{MONTHS[month.month - 1]} {month.year}", months[month.isoformat()[:7]]))
        if month.year == 9999 and month.month == 12:
            break
        month = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    return sorted(products.values(), key=lambda row: (-row[2].revenue, row[0])), trend, total


def csv_text(value):
    """Guard against spreadsheet formulas even after leading whitespace."""
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(
        ("=", "-", "+", "@", "＝", "－", "＋", "＠")
    ):
        return "'" + value
    return value
