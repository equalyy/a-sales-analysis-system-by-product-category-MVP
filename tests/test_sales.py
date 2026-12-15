import csv
import io
import re
import tempfile
import unittest
from pathlib import Path

from sales_app import create_app
from sales_app.db import get_db
from sales_app.reports import category_detail, category_report


class SalesWorkflow(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name) / "test.sqlite3"
        self.config = {"TESTING": True, "DATABASE": self.database, "SEED_DEMO": False}
        self.app = create_app(self.config)
        self.client = self.app.test_client()

    def post_form(self, path, values, page=None):
        response = self.client.get(page or path)
        token = re.search(rb'name="_csrf" value="([^"]+)"', response.data)
        self.assertIsNotNone(token, path)
        return self.client.post(path, data={"_csrf": token[1].decode(), **values})

    def add_categories(self):
        for name in ("Первая", "Вторая"):
            response = self.post_form("/manage/categories/new", {"name": name})
            self.assertEqual(response.status_code, 303)

    def add_products(self):
        for index in ("1", "2"):
            response = self.post_form(
                "/manage/products/new", {"name": "Товар " + index, "sku": "SKU" + index, "category_id": index}
            )
            self.assertEqual(response.status_code, 303)

    def sale(self, **overrides):
        values = {"date": "2026-03-01", "product_id": "1", "quantity": "10", "price": "3000", "cost": "1800"}
        return self.post_form("/manage/sales/new", {**values, **overrides})

    def setup_reference_sales(self):
        self.add_categories()
        self.add_products()
        self.assertEqual(self.sale().status_code, 303)
        self.assertEqual(self.sale(product_id="2", price="1000", cost="800").status_code, 303)

    def test_summary_share_margin_and_filtered_export(self):
        self.setup_reference_sales()
        for query in ("", "&selection=1&category=1"):
            download = self.client.get("/summary.csv?start=2026-03-01&end=2026-03-01" + query)
            self.assertEqual(download.status_code, 200)
            self.assertIn("attachment", download.headers["Content-Disposition"])
            rows = list(csv.reader(io.StringIO(download.data.decode("utf-8-sig")), delimiter=";"))
            self.assertEqual(rows[1][2:], ["Первая", "30000,00", "75,00", "10", "12000,00", "40,00"])
            if query:
                self.assertEqual(len(rows), 2)
            else:
                self.assertEqual(rows[2][2:5], ["Вторая", "10000,00", "25,00"])
        response = self.client.get("/?selection=1&category=1")
        self.assertContains(response, "75,00\u00a0%")
        self.assertRegex(
            response.get_data(as_text=True),
            r'class="share-center"[^>]*>\s*<span>[^<]+</span>\s*<strong>30\s000,00\s₽</strong>',
        )
        self.assertContains(response, 'data-revenue="3000000"')
        self.assertContains(response, 'data-revenue="1000000"')
        self.assertContains(response, "Скрытые категории")
        self.assertEqual(len(self.client.get("/summary.csv?selection=1").data.decode("utf-8-sig").splitlines()), 1)
        self.assertEqual(self.client.get("/summary.csv?start=2026-03-02&end=2026-03-01").status_code, 400)

    def test_move_product_preserves_history_including_after_edit_and_restart(self):
        self.setup_reference_sales()
        move = self.post_form("/manage/products/1", {"name": "Товар 1", "sku": "SKU1", "category_id": "2"})
        self.assertEqual(move.status_code, 303)
        edit = self.post_form(
            "/manage/sales/1", {"date": "2026-03-01", "product_id": "1", "quantity": "10", "price": "3000", "cost": "1800"}
        )
        self.assertEqual(edit.status_code, 303)
        self.assertEqual(self.sale(date="2026-04-01", quantity="1").status_code, 303)
        restarted = create_app(self.config)
        with restarted.app_context():
            grouped, _ = category_report(get_db(), "2026-03-01", "2026-04-01")
            self.assertEqual(grouped[1].revenue, 3_000_000)
            self.assertEqual(grouped[2].revenue, 1_300_000)
            products, trend, _ = category_detail(get_db(), 1, "2026-02-01", "2026-04-01")
            self.assertEqual(products[0][1], "SKU1")
            self.assertEqual([metrics.units for _, metrics in trend], [0, 10, 0])
        self.assertContains(restarted.test_client().get("/categories/1"), "Динамика по месяцам")

    def test_validation_duplicate_foreign_key_and_csrf(self):
        self.setup_reference_sales()
        self.assertEqual(self.client.post("/manage/products/1/delete").status_code, 400)
        for key, value in (("quantity", "0"), ("price", "nan"), ("cost", "-0,01"),
                           ("date", "2026-02-30"), ("product_id", "999")):
            response = self.sale(**{key: value})
            self.assertEqual(response.status_code, 422)
            self.assertContains(response, f'id="{key}-error"')
        duplicate = self.post_form("/manage/products/new", {"name": "Дубликат", "sku": "SKU1", "category_id": 1})
        self.assertEqual(duplicate.status_code, 409)
        self.assertContains(duplicate, 'id="sku-error"')
        blocked = self.post_form("/manage/products/1/delete", {}, page="/catalog")
        self.assertEqual(blocked.status_code, 409)
        with self.app.app_context():
            self.assertEqual(get_db().execute("SELECT COUNT(*) FROM sales").fetchone()[0], 2)
        self.assertEqual(self.client.get("/manage/sales/1/delete").status_code, 405)
        self.assertEqual(self.post_form("/manage/sales/1/delete", {}, page="/sales").status_code, 303)

    def test_zero_revenue_and_spreadsheet_and_html_escaping(self):
        self.assertEqual(self.post_form("/manage/categories/new", {"name": "=@<script>"}).status_code, 303)
        self.assertEqual(
            self.post_form("/manage/products/new", {"name": "Товар", "sku": "Z", "category_id": "1"}).status_code,
            303,
        )
        self.assertEqual(self.sale(quantity="1", price="0", cost="0,05").status_code, 303)
        page = self.client.get("/")
        self.assertContains(page, "=@&lt;script&gt;")
        download = self.client.get("/summary.csv")
        rows = list(csv.reader(io.StringIO(download.data.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(rows[1][2:], ["'=@<script>", "0,00", "", "1", "-0,05", ""])

    def test_demo_first_run_and_idempotent_command(self):
        config = {**self.config, "DATABASE": self.database.with_name("demo.sqlite3"), "SEED_DEMO": True}
        app = create_app(config)
        self.assertContains(app.test_client().get("/"), "Учебные данные")
        for _ in range(2):
            result = app.test_cli_runner().invoke(args=["seed-demo"])
            self.assertEqual(result.exit_code, 0, result.output)
        with app.app_context():
            db = get_db()
            self.assertEqual(db.execute("SELECT COUNT(*) FROM categories").fetchone()[0], 4)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 16)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 50)
            self.assertEqual(db.execute("SELECT COUNT(DISTINCT substr(date, 1, 7)) FROM sales").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT COUNT(DISTINCT category_id) FROM sales").fetchone()[0], 3)

    def test_demo_conflict_rolls_back_all_changes(self):
        self.add_categories()
        self.assertEqual(
            self.post_form("/manage/products/new", {"name": "Рабочий товар", "sku": "EL-01", "category_id": 1}).status_code,
            303,
        )
        result = self.app.test_cli_runner().invoke(args=["seed-demo"])
        self.assertEqual(result.exit_code, 1, result.output)
        with self.app.app_context():
            db = get_db()
            self.assertEqual(db.execute("SELECT COUNT(*) FROM categories").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)

    def assertContains(self, response, string):
        self.assertIn(string.encode(), response.data)


if __name__ == "__main__":
    unittest.main()
