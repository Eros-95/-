import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import get_connection
from app.models import init_db
from app.security import create_access_token, decode_access_token, hash_password, mask_id_card, verify_password
from app.services.ai_service import DISCLAIMER_TEXT, review_prescription_ai
from app.services.pricing_service import (
    calculate_item_subtotal,
    calculate_prescription_total,
    import_drugs_from_csv,
)


class TestUnitPricingAndSecurity(unittest.TestCase):
    def test_calculate_item_subtotal_normal_and_boundary(self):
        self.assertEqual(calculate_item_subtotal(18.5, 2), 37.0)
        self.assertEqual(calculate_item_subtotal(0.0, 3), 0.0)
        with self.assertRaises(ValueError):
            calculate_item_subtotal(-5.0, 1)
        with self.assertRaises(ValueError):
            calculate_item_subtotal(10.0, 0)

    def test_calculate_prescription_total(self):
        total = calculate_prescription_total([(18.5, 2), (24.8, 1)])
        self.assertEqual(total, 61.8)

    def test_mask_id_card(self):
        self.assertEqual(mask_id_card("430102199105142821"), "430102********2821")
        self.assertEqual(mask_id_card("123456"), "**3456")

    def test_password_hash_and_jwt(self):
        hashed = hash_password("Pharma@123")
        self.assertNotEqual(hashed, "Pharma@123")
        self.assertTrue(verify_password("Pharma@123", hashed))
        self.assertFalse(verify_password("WrongPass", hashed))

        token = create_access_token({"user_id": 1, "username": "admin", "role": "admin"})
        payload = decode_access_token(token)
        self.assertEqual(payload["username"], "admin")
        self.assertEqual(payload["role"], "admin")

    def test_csv_import_gbk_and_dirty_rows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test_csv.db")
            init_db(db_path)
            conn = get_connection(db_path)
            csv_text = (
                "通用名,商品名,规格,剂型,医保类别,单价,库存数量\n"
                "头孢克肟分散片,世福素,0.1g*12片,分散片,甲类,28.5,50\n"
                ",缺通用名,0.1g,片剂,甲类,10.0,10\n"
                "非法单价药,测试,10mg,片剂,乙类,-3.5,10\n"
                "氯雷他定片,开瑞坦,10mg*6片,片剂,乙类,19.8,30\n"
            )
            report = import_drugs_from_csv(conn, csv_text.encode("gbk"))
            conn.commit()
            conn.close()

            self.assertEqual(report["success_count"], 2)
            self.assertEqual(report["failed_count"], 2)
            self.assertEqual(len(report["errors"]), 2)

    def test_ai_review_fallback_and_disclaimer(self):
        res = review_prescription_ai("急性上呼吸道感染", "J06.9", ["地西泮片", "阿莫西林胶囊"], patient_age=70)
        self.assertEqual(res["risk_level"], "高风险")
        self.assertEqual(res["source"], "fallback_rules")
        self.assertEqual(res["disclaimer"], DISCLAIMER_TEXT)


if __name__ == "__main__":
    unittest.main()
