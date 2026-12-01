import sqlite3
import uuid
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.database import db_transaction, get_db
from app.schemas.his import ChargeRequest, PatientCreate, PrescriptionCreate, RegistrationCreate
from app.security import get_current_user, mask_id_card, require_roles
from app.services.audit_service import write_audit_log
from app.services.pricing_service import calculate_item_subtotal

router = APIRouter(prefix="/api/clinic", tags=["门诊闭环（挂号/开方/收费）"])


@router.get("/departments")
def list_departments(
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT id, name, location, description FROM departments ORDER BY id;").fetchall()
    return [dict(r) for r in rows]


@router.get("/doctors")
def list_doctors(
    department_id: Optional[int] = Query(default=None),
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    if department_id:
        rows = conn.execute(
            """
            SELECT d.id, d.name, d.title, d.department_id, dep.name AS department_name, d.specialty
            FROM doctors d JOIN departments dep ON d.department_id = dep.id
            WHERE d.department_id = ? ORDER BY d.id;
            """,
            (department_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT d.id, d.name, d.title, d.department_id, dep.name AS department_name, d.specialty
            FROM doctors d JOIN departments dep ON d.department_id = dep.id
            ORDER BY d.id;
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/schedules")
def list_schedules(
    department_id: Optional[int] = Query(default=None),
    schedule_date: Optional[str] = Query(default=None),
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    sql = """
        SELECT s.id, s.doctor_id, doc.name AS doctor_name, doc.title,
               doc.department_id, dep.name AS department_name,
               s.schedule_date, s.period, s.total_slots, s.remaining_slots
        FROM schedules s
        JOIN doctors doc ON s.doctor_id = doc.id
        JOIN departments dep ON doc.department_id = dep.id
        WHERE 1=1
    """
    params = []
    if department_id:
        sql += " AND doc.department_id = ?"
        params.append(department_id)
    if schedule_date:
        sql += " AND s.schedule_date = ?"
        params.append(schedule_date)
    sql += " ORDER BY s.schedule_date ASC, s.period ASC, s.doctor_id ASC;"
    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


@router.get("/patients")
def list_patients(
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """患者列表（第7课合规：仅返回脱敏身份证号）。"""
    rows = conn.execute(
        "SELECT id, name, gender, birth_date, id_card_masked, phone, created_at FROM patients ORDER BY id DESC;"
    ).fetchall()
    return [dict(r) for r in rows]


@router.post("/patients")
def create_patient(
    body: PatientCreate,
    user: Dict = Depends(require_roles("admin", "cashier", "doctor")),
):
    masked = mask_id_card(body.id_card)
    with db_transaction() as conn:
        dup = conn.execute("SELECT id FROM patients WHERE id_card_masked = ?;", (masked,)).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail="该身份证号患者档案已存在")
        cur = conn.execute(
            "INSERT INTO patients (name, gender, birth_date, id_card_masked, phone) VALUES (?, ?, ?, ?, ?);",
            (body.name, body.gender, body.birth_date, masked, body.phone),
        )
        patient_id = cur.lastrowid
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "新建患者", "patient", str(patient_id), f"患者 {body.name}（{masked}）"
        )
        return {"id": patient_id, "name": body.name, "id_card_masked": masked}


@router.get("/registrations")
def list_registrations(
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        """
        SELECT r.id, r.reg_no, r.patient_id, p.name AS patient_name, p.id_card_masked,
               r.doctor_id, doc.name AS doctor_name, dep.name AS department_name,
               r.schedule_id, s.schedule_date, s.period, r.status, r.queue_no, r.created_at
        FROM reg_orders r
        JOIN patients p ON r.patient_id = p.id
        JOIN doctors doc ON r.doctor_id = doc.id
        JOIN departments dep ON doc.department_id = dep.id
        JOIN schedules s ON r.schedule_id = s.id
        ORDER BY r.id DESC;
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.post("/registrations")
def create_registration(
    body: RegistrationCreate,
    request: Request,
    user: Dict = Depends(require_roles("admin", "cashier", "doctor")),
):
    """挂号接口（第4/5课原子事务：扣减排班号源 + 生成挂号单与排队号）。"""
    with db_transaction() as conn:
        sched = conn.execute(
            "SELECT id, doctor_id, total_slots, remaining_slots FROM schedules WHERE id = ?;",
            (body.schedule_id,),
        ).fetchone()
        if not sched:
            raise HTTPException(status_code=404, detail="排班号源不存在")
        if sched["doctor_id"] != body.doctor_id:
            raise HTTPException(status_code=400, detail="医生与所选排班不匹配")
        if sched["remaining_slots"] <= 0:
            raise HTTPException(status_code=409, detail="号源不足，无法挂号")

        updated = conn.execute(
            "UPDATE schedules SET remaining_slots = remaining_slots - 1 WHERE id = ? AND remaining_slots > 0;",
            (body.schedule_id,),
        )
        if updated.rowcount == 0:
            raise HTTPException(status_code=409, detail="号源已被抢完，请重试")

        queue_no = sched["total_slots"] - (sched["remaining_slots"] - 1)
        reg_no = f"REG-{uuid.uuid4().hex[:8].upper()}"
        cur = conn.execute(
            """
            INSERT INTO reg_orders (reg_no, patient_id, doctor_id, schedule_id, status, queue_no)
            VALUES (?, ?, ?, ?, '候诊', ?);
            """,
            (reg_no, body.patient_id, body.doctor_id, body.schedule_id, queue_no),
        )
        reg_id = cur.lastrowid
        write_audit_log(
            conn,
            user["user_id"],
            user["username"],
            user["role"],
            "挂号",
            "reg_order",
            reg_no,
            f"患者ID {body.patient_id} 挂号医生ID {body.doctor_id}，排队号 {queue_no}",
            request.client.host if request.client else "",
        )
        return {
            "id": reg_id,
            "reg_no": reg_no,
            "queue_no": queue_no,
            "remaining_slots": sched["remaining_slots"] - 1,
            "status": "候诊",
        }


@router.get("/prescriptions")
def list_prescriptions(
    status_filter: Optional[str] = Query(default=None),
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    sql = """
        SELECT pr.id, pr.rx_no, pr.reg_order_id, r.reg_no, r.queue_no,
               pr.patient_id, p.name AS patient_name, p.id_card_masked,
               pr.doctor_id, doc.name AS doctor_name, dep.name AS department_name,
               pr.pharmacy_id, ph.name AS pharmacy_name,
               pr.diagnosis_name, pr.icd10_code, pr.status, pr.total_amount,
               pr.receiver_name, pr.created_at, pr.paid_at, pr.reviewed_at, pr.dispensed_at
        FROM prescriptions pr
        JOIN reg_orders r ON pr.reg_order_id = r.id
        JOIN patients p ON pr.patient_id = p.id
        JOIN doctors doc ON pr.doctor_id = doc.id
        JOIN departments dep ON doc.department_id = dep.id
        JOIN pharmacies ph ON pr.pharmacy_id = ph.id
        WHERE 1=1
    """
    params = []
    if status_filter:
        sql += " AND pr.status = ?"
        params.append(status_filter)
    sql += " ORDER BY pr.id DESC;"
    rows = conn.execute(sql, params).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        items = conn.execute(
            """
            SELECT pi.id, pi.drug_id, pi.quantity, pi.unit_price, pi.subtotal, pi.dosage_note,
                   d.generic_name, d.trade_name, d.alias_name, d.specification, d.dosage_form,
                   d.insurance_type, d.insurance_code, d.manufacturer, d.drug_source,
                   d.drug_attribute, d.drug_category, d.pack_size, d.is_controlled,
                   (SELECT b.batch_no FROM drug_batches b WHERE b.pharmacy_id = ? AND b.drug_id = pi.drug_id AND b.quantity > 0 ORDER BY b.expiry_date ASC, b.id ASC LIMIT 1) AS batch_no,
                   (SELECT b.expiry_date FROM drug_batches b WHERE b.pharmacy_id = ? AND b.drug_id = pi.drug_id AND b.quantity > 0 ORDER BY b.expiry_date ASC, b.id ASC LIMIT 1) AS expiry_date
            FROM prescription_items pi
            JOIN drugs d ON pi.drug_id = d.id
            WHERE pi.prescription_id = ?;
            """,
            (row["pharmacy_id"], row["pharmacy_id"], row["id"]),
        ).fetchall()
        item["items"] = [dict(i) for i in items]
        result.append(item)
    return result


@router.post("/prescriptions")
def create_prescription(
    body: PrescriptionCreate,
    request: Request,
    user: Dict = Depends(require_roles("doctor", "admin")),
):
    """医生开方与自动划价（第6课铁律：金额由后端按药品档案单价计算，收费员不可开药）。"""
    with db_transaction() as conn:
        reg = conn.execute(
            "SELECT id, patient_id, doctor_id, status FROM reg_orders WHERE id = ?;",
            (body.reg_order_id,),
        ).fetchone()
        if not reg:
            raise HTTPException(status_code=404, detail="挂号单不存在")
        if reg["status"] == "取消":
            raise HTTPException(status_code=400, detail="已取消的挂号单无法开方")

        pharmacy = conn.execute("SELECT id FROM pharmacies WHERE id = ?;", (body.pharmacy_id,)).fetchone()
        if not pharmacy:
            raise HTTPException(status_code=404, detail="所选门诊药房不存在")

        computed_items = []
        total_amount = 0.0
        for item in body.items:
            drug = conn.execute(
                "SELECT id, generic_name, unit_price, is_active FROM drugs WHERE id = ?;",
                (item.drug_id,),
            ).fetchone()
            if not drug or not drug["is_active"]:
                raise HTTPException(status_code=404, detail=f"药品 ID {item.drug_id} 不存在或已停用")
            subtotal = calculate_item_subtotal(drug["unit_price"], item.quantity)
            total_amount = round(total_amount + subtotal, 2)
            computed_items.append((item.drug_id, item.quantity, drug["unit_price"], subtotal, item.dosage_note))

        rx_no = f"RX-{uuid.uuid4().hex[:8].upper()}"
        cur = conn.execute(
            """
            INSERT INTO prescriptions (
                rx_no, reg_order_id, patient_id, doctor_id, pharmacy_id,
                diagnosis_name, icd10_code, status, total_amount
            ) VALUES (?, ?, ?, ?, ?, ?, ?, '待收费', ?);
            """,
            (
                rx_no,
                reg["id"],
                reg["patient_id"],
                reg["doctor_id"],
                body.pharmacy_id,
                body.diagnosis_name,
                body.icd10_code,
                total_amount,
            ),
        )
        rx_id = cur.lastrowid

        conn.executemany(
            """
            INSERT INTO prescription_items (prescription_id, drug_id, quantity, unit_price, subtotal, dosage_note)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            [(rx_id, d_id, qty, price, sub, note) for d_id, qty, price, sub, note in computed_items],
        )

        conn.execute("UPDATE reg_orders SET status = '完成' WHERE id = ?;", (reg["id"],))
        write_audit_log(
            conn,
            user["user_id"],
            user["username"],
            user["role"],
            "开方划价",
            "prescription",
            rx_no,
            f"诊断 {body.diagnosis_name}({body.icd10_code})，处方总金额 {total_amount:.2f} 元",
            request.client.host if request.client else "",
        )
        return {"id": rx_id, "rx_no": rx_no, "status": "待收费", "total_amount": total_amount}


@router.post("/charges")
def charge_prescription(
    body: ChargeRequest,
    request: Request,
    user: Dict = Depends(require_roles("cashier", "admin")),
):
    """门诊收费（第6课：创建收费单 + 标记处方已收费在同一事务，金额由后端重算）。"""
    with db_transaction() as conn:
        rx = conn.execute(
            "SELECT id, rx_no, patient_id, status FROM prescriptions WHERE id = ?;",
            (body.prescription_id,),
        ).fetchone()
        if not rx:
            raise HTTPException(status_code=404, detail="处方不存在")
        if rx["status"] != "待收费":
            raise HTTPException(status_code=400, detail=f"处方当前状态为【{rx['status']}】，不能重复收费")

        items = conn.execute(
            """
            SELECT pi.quantity, d.unit_price
            FROM prescription_items pi
            JOIN drugs d ON pi.drug_id = d.id
            WHERE pi.prescription_id = ?;
            """,
            (rx["id"],),
        ).fetchall()
        if not items:
            raise HTTPException(status_code=400, detail="处方无药品明细")

        recalculated_total = round(sum(calculate_item_subtotal(i["unit_price"], i["quantity"]) for i in items), 2)
        charge_no = f"CHG-{uuid.uuid4().hex[:8].upper()}"

        cur = conn.execute(
            """
            INSERT INTO charge_orders (charge_no, prescription_id, patient_id, total_amount, payment_method, cashier_id)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (charge_no, rx["id"], rx["patient_id"], recalculated_total, body.payment_method, user["user_id"]),
        )
        conn.execute(
            "UPDATE prescriptions SET status = '已收费', total_amount = ?, paid_at = datetime('now', 'localtime') WHERE id = ?;",
            (recalculated_total, rx["id"]),
        )
        write_audit_log(
            conn,
            user["user_id"],
            user["username"],
            user["role"],
            "门诊收费",
            "charge_order",
            charge_no,
            f"处方 {rx['rx_no']} 收费 {recalculated_total:.2f} 元（{body.payment_method}）",
            request.client.host if request.client else "",
        )
        return {
            "id": cur.lastrowid,
            "charge_no": charge_no,
            "prescription_id": rx["id"],
            "total_amount": recalculated_total,
            "payment_method": body.payment_method,
        }


@router.get("/charges/list")
def list_charges(
    _: Dict = Depends(require_roles("cashier", "admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    """收费流水查询（第7课 RBAC 规矩三：医生不能看收费流水，返回 403）。"""
    rows = conn.execute(
        """
        SELECT c.id, c.charge_no, c.prescription_id, pr.rx_no, c.patient_id,
               p.name AS patient_name, c.total_amount, c.payment_method,
               u.full_name AS cashier_name, c.created_at
        FROM charge_orders c
        JOIN prescriptions pr ON c.prescription_id = pr.id
        JOIN patients p ON c.patient_id = p.id
        JOIN users u ON c.cashier_id = u.id
        ORDER BY c.id DESC;
        """
    ).fetchall()
    return [dict(r) for r in rows]
