import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient


class TestOutpatientPharmacyAPIAndE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls._tmpdir.name, "test_e2e.db")
        os.environ["DATABASE_URL"] = cls.db_path

        # Reload config/database/main after setting DATABASE_URL
        import importlib
        import app.config as cfg
        import app.database as db
        import app.models.schema as schema
        import app.models.seed as seed
        import app.main as main_mod

        importlib.reload(cfg)
        importlib.reload(db)
        importlib.reload(schema)
        importlib.reload(seed)
        importlib.reload(main_mod)

        cls.client = TestClient(main_mod.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls._tmpdir.cleanup()

    def _login(self, username: str, password: str) -> str:
        resp = self.client.post("/api/auth/login", json={"username": username, "password": password})
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()["access_token"]

    def test_01_auth_and_rbac_boundaries(self):
        # 未登录访问返回 401
        resp = self.client.get("/api/clinic/patients")
        self.assertEqual(resp.status_code, 401)

        admin_token = self._login("admin", "Admin@123")
        doctor_token = self._login("doctor1", "Doctor@123")
        cashier_token = self._login("cashier1", "Cashier@123")
        pharma_token = self._login("pharmacist1", "Pharma@123")

        # 1. 收费员不能访问管理员用户列表 (403)
        r_admin = self.client.get("/api/admin/users", headers={"Authorization": f"Bearer {cashier_token}"})
        self.assertEqual(r_admin.status_code, 403)

        # 2. 收费员不能开药 (403)
        r_rx = self.client.post(
            "/api/clinic/prescriptions",
            headers={"Authorization": f"Bearer {cashier_token}"},
            json={"reg_order_id": 1, "pharmacy_id": 1, "diagnosis_name": "感冒", "items": [{"drug_id": 1, "quantity": 1}]},
        )
        self.assertEqual(r_rx.status_code, 403)

        # 3. 药师不能改药品价格 (403)
        r_price = self.client.put(
            "/api/pharmacy/drugs/1/price",
            headers={"Authorization": f"Bearer {pharma_token}"},
            json={"unit_price": 99.0, "reason": "越权测试"},
        )
        self.assertEqual(r_price.status_code, 403)

        # 4. 医生不能查看收费流水 (403)
        r_charges = self.client.get("/api/clinic/charges/list", headers={"Authorization": f"Bearer {doctor_token}"})
        self.assertEqual(r_charges.status_code, 403)

        # 管理员可以查看用户列表
        r_ok = self.client.get("/api/admin/users", headers={"Authorization": f"Bearer {admin_token}"})
        self.assertEqual(r_ok.status_code, 200)

    def test_02_full_outpatient_closed_loop_and_pharmacy_features(self):
        doctor_token = self._login("doctor1", "Doctor@123")
        cashier_token = self._login("cashier1", "Cashier@123")
        pharma_token = self._login("pharmacist1", "Pharma@123")
        admin_token = self._login("admin", "Admin@123")

        # 1. 查看患者脱敏数据与排班号源
        patients = self.client.get("/api/clinic/patients", headers={"Authorization": f"Bearer {cashier_token}"}).json()
        self.assertTrue(len(patients) >= 1)
        self.assertIn("********", patients[0]["id_card_masked"])

        schedules = self.client.get("/api/clinic/schedules", headers={"Authorization": f"Bearer {cashier_token}"}).json()
        sched = schedules[0]
        before_slots = sched["remaining_slots"]

        # 2. 挂号（事务扣减号源）
        reg_resp = self.client.post(
            "/api/clinic/registrations",
            headers={"Authorization": f"Bearer {cashier_token}"},
            json={"patient_id": patients[0]["id"], "doctor_id": sched["doctor_id"], "schedule_id": sched["id"]},
        )
        self.assertEqual(reg_resp.status_code, 200, reg_resp.text)
        reg_data = reg_resp.json()
        self.assertEqual(reg_data["remaining_slots"], before_slots - 1)

        # 3. 医生开方（含 ICD-10 编码，后端自动按药品档案单价划价）
        rx_resp = self.client.post(
            "/api/clinic/prescriptions",
            headers={"Authorization": f"Bearer {doctor_token}"},
            json={
                "reg_order_id": reg_data["id"],
                "pharmacy_id": 1,
                "diagnosis_name": "急性支气管炎",
                "icd10_code": "J20.9",
                "items": [{"drug_id": 1, "quantity": 2}],  # 阿莫西林 18.5 * 2 = 37.0
            },
        )
        self.assertEqual(rx_resp.status_code, 200, rx_resp.text)
        rx_data = rx_resp.json()
        self.assertEqual(rx_data["total_amount"], 37.0)

        # 未收费不能发药 (400)
        unpaid_dispense = self.client.post(
            f"/api/pharmacy/prescriptions/{rx_data['id']}/dispense",
            headers={"Authorization": f"Bearer {pharma_token}"},
            json={"receiver_name": "林晓梅"},
        )
        self.assertEqual(unpaid_dispense.status_code, 400)

        # 4. 门诊收费（事务创建收费单）
        chg_resp = self.client.post(
            "/api/clinic/charges",
            headers={"Authorization": f"Bearer {cashier_token}"},
            json={"prescription_id": rx_data["id"], "payment_method": "医保统筹"},
        )
        self.assertEqual(chg_resp.status_code, 200, chg_resp.text)
        self.assertEqual(chg_resp.json()["total_amount"], 37.0)

        # 5. 药房发药核对确认（事务按 FEFO 批次扣减库存）
        disp_resp = self.client.post(
            f"/api/pharmacy/prescriptions/{rx_data['id']}/dispense",
            headers={"Authorization": f"Bearer {pharma_token}"},
            json={"receiver_name": "林晓梅"},
        )
        self.assertEqual(disp_resp.status_code, 200, disp_resp.text)
        self.assertEqual(disp_resp.json()["status"], "已发药")
        self.assertEqual(disp_resp.json()["deducted"][0]["batches"][0]["batch_no"], "B20260101")

        # 6. 测试库存不足拦截 (400)
        reg2 = self.client.post(
            "/api/clinic/registrations",
            headers={"Authorization": f"Bearer {cashier_token}"},
            json={"patient_id": patients[0]["id"], "doctor_id": sched["doctor_id"], "schedule_id": sched["id"]},
        ).json()
        rx_over = self.client.post(
            "/api/clinic/prescriptions",
            headers={"Authorization": f"Bearer {doctor_token}"},
            json={
                "reg_order_id": reg2["id"],
                "pharmacy_id": 1,
                "diagnosis_name": "胃炎",
                "icd10_code": "K29.7",
                "items": [{"drug_id": 2, "quantity": 999}],  # 奥美拉唑库存仅50
            },
        ).json()
        self.client.post(
            "/api/clinic/charges",
            headers={"Authorization": f"Bearer {cashier_token}"},
            json={"prescription_id": rx_over["id"], "payment_method": "微信"},
        )
        over_disp = self.client.post(
            f"/api/pharmacy/prescriptions/{rx_over['id']}/dispense",
            headers={"Authorization": f"Bearer {pharma_token}"},
            json={"receiver_name": "林晓梅"},
        )
        self.assertEqual(over_disp.status_code, 400)
        self.assertIn("库存不足", over_disp.json()["detail"])

        # 7. 测试控制药品二级审核发药（必须先一审再发药）
        rx_ctrl = self.client.post(
            "/api/clinic/prescriptions",
            headers={"Authorization": f"Bearer {doctor_token}"},
            json={
                "reg_order_id": reg2["id"],
                "pharmacy_id": 1,
                "diagnosis_name": "失眠症",
                "icd10_code": "G47.0",
                "items": [{"drug_id": 7, "quantity": 1}],  # 地西泮片（控制药品）
            },
        ).json()
        self.client.post(
            "/api/clinic/charges",
            headers={"Authorization": f"Bearer {cashier_token}"},
            json={"prescription_id": rx_ctrl["id"], "payment_method": "现金"},
        )
        # 未一审直接发药应被拦截
        no_review = self.client.post(
            f"/api/pharmacy/prescriptions/{rx_ctrl['id']}/dispense",
            headers={"Authorization": f"Bearer {pharma_token}"},
            json={"receiver_name": "林晓梅"},
        )
        self.assertEqual(no_review.status_code, 400)
        # 一审通过后再发药成功
        r_rev = self.client.post(
            f"/api/pharmacy/prescriptions/{rx_ctrl['id']}/review",
            headers={"Authorization": f"Bearer {pharma_token}"},
        )
        self.assertEqual(r_rev.status_code, 200)
        r_disp_ctrl = self.client.post(
            f"/api/pharmacy/prescriptions/{rx_ctrl['id']}/dispense",
            headers={"Authorization": f"Bearer {pharma_token}"},
            json={"receiver_name": "林晓梅"},
        )
        self.assertEqual(r_disp_ctrl.status_code, 200)

        # 8. 药库出库单入库确认、自动生成进药计划、日结账实核对、对账、审计日志
        outbounds = self.client.get("/api/pharmacy/warehouse-outbounds", headers={"Authorization": f"Bearer {pharma_token}"}).json()
        self.assertTrue(len(outbounds) >= 1)
        pending_ob = next(o for o in outbounds if o["status"] == "待入库确认")
        confirm_res = self.client.post(
            f"/api/pharmacy/warehouse-outbounds/{pending_ob['id']}/confirm",
            headers={"Authorization": f"Bearer {pharma_token}"},
        )
        self.assertEqual(confirm_res.status_code, 200)

        # 日结账实核对必须平衡
        settle = self.client.post(
            "/api/pharmacy/settlements",
            headers={"Authorization": f"Bearer {pharma_token}"},
            json={"pharmacy_id": 1, "period_type": "日结", "period_label": "2026-11-25"},
        )
        self.assertEqual(settle.status_code, 200)
        self.assertTrue(settle.json()["is_balanced"])

        # 对账与统计报表
        reconcile = self.client.get("/api/pharmacy/reconciliation", headers={"Authorization": f"Bearer {pharma_token}"})
        self.assertEqual(reconcile.status_code, 200)

        summary = self.client.get("/api/reports/summary", headers={"Authorization": f"Bearer {admin_token}"})
        self.assertEqual(summary.status_code, 200)
        self.assertGreaterEqual(summary.json()["dispensed_count"], 2)

        logs = self.client.get("/api/audit-logs?action=发药", headers={"Authorization": f"Bearer {admin_token}"})
        self.assertEqual(logs.status_code, 200)
        self.assertGreaterEqual(len(logs.json()), 2)



    def test_03_inpatient_billing_and_order_dispensing(self):
        doctor_token = self._login("doctor1", "Doctor@123")
        pharma_token = self._login("pharmacist1", "Pharma@123")

        # 1. 查询在院患者
        adms = self.client.get(
            "/api/pharmacy/inpatient/admissions",
            headers={"Authorization": f"Bearer {pharma_token}"},
        ).json()
        self.assertTrue(len(adms) >= 1)

        # 2. 医生开具住院医嘱
        ord_resp = self.client.post(
            "/api/pharmacy/inpatient/orders",
            headers={"Authorization": f"Bearer {doctor_token}"},
            json={"admission_id": adms[0]["id"], "pharmacy_id": 1, "drug_id": 1, "quantity": 2},
        )
        self.assertEqual(ord_resp.status_code, 200, ord_resp.text)
        order_id = ord_resp.json()["id"]

        # 3. 未记账禁止按医嘱发药 (400)
        unbilled = self.client.post(
            f"/api/pharmacy/inpatient/orders/{order_id}/dispense",
            headers={"Authorization": f"Bearer {pharma_token}"},
        )
        self.assertEqual(unbilled.status_code, 400)

        # 4. 划价记账
        bill_resp = self.client.post(
            f"/api/pharmacy/inpatient/orders/{order_id}/bill",
            headers={"Authorization": f"Bearer {pharma_token}"},
        )
        self.assertEqual(bill_resp.status_code, 200, bill_resp.text)
        self.assertEqual(bill_resp.json()["status"], "已记账待发药")
        self.assertEqual(bill_resp.json()["total_amount"], 37.0)

        # 5. 按医嘱发药（FEFO 扣减批次库存）
        disp_resp = self.client.post(
            f"/api/pharmacy/inpatient/orders/{order_id}/dispense",
            headers={"Authorization": f"Bearer {pharma_token}"},
        )
        self.assertEqual(disp_resp.status_code, 200, disp_resp.text)
        self.assertEqual(disp_resp.json()["status"], "已摆药发药")


if __name__ == "__main__":
    unittest.main()
