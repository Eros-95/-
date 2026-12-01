import sqlite3
import uuid
from datetime import date, timedelta
from typing import Dict, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile

from app.database import db_transaction, get_db
from app.schemas.his import (
    DispenseRequest,
    InpatientOrderCreate,
    DrugCreate,
    DrugPriceUpdate,
    DrugSettingsUpdate,
    SettlementCreate,
    StockAdjustRequest,
)
from app.security import get_current_user, require_roles
from app.services.audit_service import write_audit_log
from app.services.pharmacy_service import deduct_batch_stock_fefo
from app.services.pricing_service import calculate_item_subtotal, import_drugs_from_csv

router = APIRouter(prefix="/api/pharmacy", tags=["药品管理分系统（门诊药房）"])


@router.get("/list")
def list_pharmacies(
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """第13条：支持多个门诊药房管理。"""
    rows = conn.execute(
        "SELECT id, code, name, location, require_two_level_audit, is_active FROM pharmacies WHERE is_active = 1 ORDER BY id;"
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/drugs")
def list_drugs(
    pharmacy_id: int = Query(default=1),
    keyword: Optional[str] = Query(default=None),
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """第1、5、12、14条：查询药品完整属性、包装/低限/控制标识/别名及分批次库存效期预警。"""
    sql = """
        SELECT d.*, COALESCE(SUM(b.quantity), 0) AS total_stock
        FROM drugs d
        LEFT JOIN drug_batches b ON d.id = b.drug_id AND b.pharmacy_id = ?
        WHERE d.is_active = 1
    """
    params = [pharmacy_id]
    if keyword:
        sql += " AND (d.generic_name LIKE ? OR d.trade_name LIKE ? OR d.alias_name LIKE ? OR d.insurance_code LIKE ?)"
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw, kw])
    sql += " GROUP BY d.id ORDER BY d.id ASC;"
    drug_rows = conn.execute(sql, params).fetchall()

    today = date.today()
    near_limit = (today + timedelta(days=90)).isoformat()
    today_str = today.isoformat()

    result = []
    for dr in drug_rows:
        item = dict(dr)
        batches = conn.execute(
            """
            SELECT id, pharmacy_id, batch_no, expiry_date, quantity, cost_price, created_at
            FROM drug_batches
            WHERE pharmacy_id = ? AND drug_id = ?
            ORDER BY expiry_date ASC, id ASC;
            """,
            (pharmacy_id, dr["id"]),
        ).fetchall()
        batch_list = []
        has_near_expiry = False
        has_expired = False
        for b in batches:
            bd = dict(b)
            if bd["quantity"] > 0 and bd["expiry_date"] < today_str:
                bd["expiry_status"] = "已过期"
                has_expired = True
            elif bd["quantity"] > 0 and bd["expiry_date"] <= near_limit:
                bd["expiry_status"] = "近效期"
                has_near_expiry = True
            else:
                bd["expiry_status"] = "正常"
            batch_list.append(bd)

        item["batches"] = batch_list
        item["low_stock_alert"] = item["total_stock"] < item["min_stock_alert"]
        item["has_near_expiry"] = has_near_expiry
        item["has_expired"] = has_expired
        result.append(item)
    return result


@router.post("/drugs")
def create_drug(
    body: DrugCreate,
    user: Dict = Depends(require_roles("admin", "pharmacist")),
):
    with db_transaction() as conn:
        dup = conn.execute(
            "SELECT id FROM drugs WHERE generic_name = ? AND specification = ? AND manufacturer = ?;",
            (body.generic_name, body.specification, body.manufacturer),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail="相同通用名、规格与生产厂家的药品已存在")
        cur = conn.execute(
            """
            INSERT INTO drugs (
                generic_name, trade_name, alias_name, specification, dosage_form,
                insurance_type, insurance_code, manufacturer, drug_source, drug_attribute,
                drug_category, pack_size, unit_price, min_stock_alert, is_controlled
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                body.generic_name, body.trade_name, body.alias_name, body.specification,
                body.dosage_form, body.insurance_type, body.insurance_code, body.manufacturer,
                body.drug_source, body.drug_attribute, body.drug_category, body.pack_size,
                round(body.unit_price, 2), body.min_stock_alert, 1 if body.is_controlled else 0,
            ),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "新增药品", "drug", str(cur.lastrowid), f"新增药品 {body.generic_name} {body.specification}"
        )
        return {"id": cur.lastrowid, "generic_name": body.generic_name}


@router.post("/drugs/import-csv")
async def import_drugs_csv(
    file: UploadFile = File(...),
    user: Dict = Depends(require_roles("admin", "pharmacist")),
):
    """第10课：CSV 药品批量导入（服务端逐行校验、UTF-8/GBK自动识别、错误行不阻断合法行）。"""
    raw = await file.read()
    with db_transaction() as conn:
        try:
            report = import_drugs_from_csv(conn, raw)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "CSV批量导入药品", "drug", file.filename or "upload.csv",
            f"成功 {report['success_count']} 条，跳过重复 {report['skipped_duplicates']} 条，失败 {report['failed_count']} 条"
        )
        return report


@router.put("/drugs/{drug_id}/price")
def update_drug_price(
    drug_id: int,
    body: DrugPriceUpdate,
    user: Dict = Depends(require_roles("admin")),
):
    """第7课 RBAC 规矩二：药师不能修改药品价格，仅管理员可改价（药师调用返回 403）。"""
    with db_transaction() as conn:
        drug = conn.execute("SELECT id, generic_name, unit_price FROM drugs WHERE id = ?;", (drug_id,)).fetchone()
        if not drug:
            raise HTTPException(status_code=404, detail="药品不存在")
        old_price = drug["unit_price"]
        new_price = round(body.unit_price, 2)
        conn.execute("UPDATE drugs SET unit_price = ? WHERE id = ?;", (new_price, drug_id))
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "药品改价", "drug", str(drug_id),
            f"药品 {drug['generic_name']} 单价由 {old_price:.2f} 元调整为 {new_price:.2f} 元，原因：{body.reason}"
        )
        return {"id": drug_id, "old_price": old_price, "new_price": new_price}


@router.put("/drugs/{drug_id}/settings")
def update_drug_settings(
    drug_id: int,
    body: DrugSettingsUpdate,
    user: Dict = Depends(require_roles("admin", "pharmacist")),
):
    """第5条：设置包装数、低限报警值、控制药品标志与药品别名。"""
    with db_transaction() as conn:
        drug = conn.execute("SELECT * FROM drugs WHERE id = ?;", (drug_id,)).fetchone()
        if not drug:
            raise HTTPException(status_code=404, detail="药品不存在")
        pack_size = body.pack_size if body.pack_size is not None else drug["pack_size"]
        min_stock = body.min_stock_alert if body.min_stock_alert is not None else drug["min_stock_alert"]
        is_ctrl = (1 if body.is_controlled else 0) if body.is_controlled is not None else drug["is_controlled"]
        alias = body.alias_name if body.alias_name is not None else drug["alias_name"]
        conn.execute(
            "UPDATE drugs SET pack_size = ?, min_stock_alert = ?, is_controlled = ?, alias_name = ? WHERE id = ?;",
            (pack_size, min_stock, is_ctrl, alias, drug_id),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "更新药品药房参数", "drug", str(drug_id),
            f"包装数={pack_size}, 低限={min_stock}, 控制药品={is_ctrl}, 别名={alias}"
        )
        return {"id": drug_id, "pack_size": pack_size, "min_stock_alert": min_stock, "is_controlled": bool(is_ctrl), "alias_name": alias}


@router.post("/prescriptions/{prescription_id}/review")
def first_level_review(
    prescription_id: int,
    user: Dict = Depends(require_roles("pharmacist", "admin")),
):
    """第15条：二级审核发药 —— 一级审方确认。"""
    with db_transaction() as conn:
        rx = conn.execute("SELECT id, rx_no, status FROM prescriptions WHERE id = ?;", (prescription_id,)).fetchone()
        if not rx:
            raise HTTPException(status_code=404, detail="处方不存在")
        if rx["status"] != "已收费":
            raise HTTPException(status_code=400, detail=f"处方当前状态为【{rx['status']}】，无法执行一审")
        conn.execute(
            "UPDATE prescriptions SET status = '一审通过', reviewer_id = ?, reviewed_at = datetime('now', 'localtime') WHERE id = ?;",
            (user["user_id"], prescription_id),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "处方一审通过", "prescription", rx["rx_no"], "药师完成处方一级审核"
        )
        return {"id": prescription_id, "rx_no": rx["rx_no"], "status": "一审通过"}


@router.post("/prescriptions/{prescription_id}/dispense")
def dispense_prescription(
    prescription_id: int,
    body: DispenseRequest,
    request: Request,
    user: Dict = Depends(require_roles("pharmacist", "admin")),
):
    """
    第3、12、14、15条核心事务：
    - 二级审核校验（药房开启二审或处方含控制药品时，必须先完成一审）
    - 事务内按批次（FEFO）扣减库存，库存不足返回 400 全部回滚
    - 标记处方状态为“已发药”并记录领药人
    """
    with db_transaction() as conn:
        rx = conn.execute(
            """
            SELECT pr.*, p.name AS patient_name, ph.require_two_level_audit
            FROM prescriptions pr
            JOIN patients p ON pr.patient_id = p.id
            JOIN pharmacies ph ON pr.pharmacy_id = ph.id
            WHERE pr.id = ?;
            """,
            (prescription_id,),
        ).fetchone()
        if not rx:
            raise HTTPException(status_code=404, detail="处方不存在")
        if rx["status"] in ("已发药", "已退药", "已作废"):
            raise HTTPException(status_code=400, detail=f"处方状态为【{rx['status']}】，无法发药")
        if rx["status"] == "待收费":
            raise HTTPException(status_code=400, detail="处方尚未收费，禁止发药")

        items = conn.execute(
            """
            SELECT pi.drug_id, pi.quantity, d.unit_price, d.generic_name, d.is_controlled
            FROM prescription_items pi
            JOIN drugs d ON pi.drug_id = d.id
            WHERE pi.prescription_id = ?;
            """,
            (prescription_id,),
        ).fetchall()

        has_controlled = any(i["is_controlled"] for i in items)
        need_two_level = bool(rx["require_two_level_audit"]) or has_controlled
        if need_two_level and rx["status"] != "一审通过":
            raise HTTPException(
                status_code=400,
                detail="该处方含控制药品或所属药房已开启二级审核，请先完成【一审通过】后再发药复核",
            )

        batch_details = []
        for item in items:
            deducted = deduct_batch_stock_fefo(
                conn=conn,
                pharmacy_id=rx["pharmacy_id"],
                drug_id=item["drug_id"],
                required_qty=item["quantity"],
                unit_price=item["unit_price"],
                related_order_no=rx["rx_no"],
                operator_id=user["user_id"],
                preferred_batch_id=body.batch_id,
            )
            batch_details.append({"drug": item["generic_name"], "batches": deducted})

        receiver = body.receiver_name.strip() or rx["patient_name"]
        conn.execute(
            """
            UPDATE prescriptions
            SET status = '已发药', dispenser_id = ?, receiver_name = ?, dispensed_at = datetime('now', 'localtime')
            WHERE id = ?;
            """,
            (user["user_id"], receiver, prescription_id),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "发药确认", "prescription", rx["rx_no"],
            f"领药人 {receiver}，扣减批次明细：{batch_details}",
            request.client.host if request.client else "",
        )
        return {
            "id": prescription_id,
            "rx_no": rx["rx_no"],
            "status": "已发药",
            "receiver_name": receiver,
            "deducted": batch_details,
        }


@router.get("/reconciliation")
def reconcile_charge_vs_dispense(
    target_date: Optional[str] = Query(default=None),
    pharmacy_id: Optional[int] = Query(default=None),
    _: Dict = Depends(require_roles("pharmacist", "cashier", "admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    """第6条：门诊收费药品金额与药房发药金额对账。"""
    day = target_date or date.today().isoformat()
    sql_charge = """
        SELECT COALESCE(SUM(c.total_amount), 0) AS charged_amount, COUNT(*) AS charged_count
        FROM charge_orders c
        JOIN prescriptions pr ON c.prescription_id = pr.id
        WHERE date(c.created_at) = ?
    """
    sql_dispense = """
        SELECT COALESCE(SUM(pr.total_amount), 0) AS dispensed_amount, COUNT(*) AS dispensed_count
        FROM prescriptions pr
        WHERE pr.status = '已发药' AND date(pr.dispensed_at) = ?
    """
    c_params = [day]
    d_params = [day]
    if pharmacy_id:
        sql_charge += " AND pr.pharmacy_id = ?"
        sql_dispense += " AND pr.pharmacy_id = ?"
        c_params.append(pharmacy_id)
        d_params.append(pharmacy_id)

    c_row = conn.execute(sql_charge, c_params).fetchone()
    d_row = conn.execute(sql_dispense, d_params).fetchone()
    charged_amount = round(c_row["charged_amount"], 2)
    dispensed_amount = round(d_row["dispensed_amount"], 2)
    diff = round(charged_amount - dispensed_amount, 2)

    pending_rows = conn.execute(
        """
        SELECT pr.rx_no, p.name AS patient_name, pr.total_amount, pr.status, pr.paid_at
        FROM prescriptions pr JOIN patients p ON pr.patient_id = p.id
        WHERE pr.status IN ('已收费', '一审通过') AND date(pr.paid_at) = ?
        ORDER BY pr.id DESC;
        """,
        (day,),
    ).fetchall()

    return {
        "date": day,
        "charged_count": c_row["charged_count"],
        "charged_amount": charged_amount,
        "dispensed_count": d_row["dispensed_count"],
        "dispensed_amount": dispensed_amount,
        "difference": diff,
        "is_matched": abs(diff) < 0.01,
        "pending_dispense_list": [dict(r) for r in pending_rows],
    }


@router.get("/purchase-plans")
def list_purchase_plans(
    pharmacy_id: Optional[int] = Query(default=None),
    _: Dict = Depends(require_roles("pharmacist", "admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    sql = """
        SELECT pp.*, ph.name AS pharmacy_name
        FROM purchase_plans pp JOIN pharmacies ph ON pp.pharmacy_id = ph.id
        WHERE 1=1
    """
    params = []
    if pharmacy_id:
        sql += " AND pp.pharmacy_id = ?"
        params.append(pharmacy_id)
    sql += " ORDER BY pp.id DESC;"
    plans = conn.execute(sql, params).fetchall()
    result = []
    for p in plans:
        pd = dict(p)
        items = conn.execute(
            """
            SELECT ppi.*, d.generic_name, d.specification, d.unit_price
            FROM purchase_plan_items ppi JOIN drugs d ON ppi.drug_id = d.id
            WHERE ppi.plan_id = ?;
            """,
            (p["id"],),
        ).fetchall()
        pd["items"] = [dict(i) for i in items]
        result.append(pd)
    return result


@router.post("/purchase-plans/auto-generate")
def auto_generate_purchase_plan(
    pharmacy_id: int = Query(default=1),
    user: Dict = Depends(require_roles("pharmacist", "admin")),
):
    """第7条：根据低限报警值自动生成药品进药计划申请单，并可发往药库。"""
    with db_transaction() as conn:
        low_drugs = conn.execute(
            """
            SELECT d.id, d.generic_name, d.min_stock_alert, d.unit_price,
                   COALESCE(SUM(b.quantity), 0) AS current_stock
            FROM drugs d
            LEFT JOIN drug_batches b ON d.id = b.drug_id AND b.pharmacy_id = ?
            WHERE d.is_active = 1
            GROUP BY d.id
            HAVING current_stock < d.min_stock_alert;
            """,
            (pharmacy_id,),
        ).fetchall()
        if not low_drugs:
            raise HTTPException(status_code=400, detail="当前药房所有药品库存均高于低限报警值，无需生成进药计划")

        plan_no = f"PLAN-{uuid.uuid4().hex[:8].upper()}"
        total_est = 0.0
        plan_items = []
        for ld in low_drugs:
            suggested_qty = max(ld["min_stock_alert"] * 2 - ld["current_stock"], 10)
            est_amt = round(suggested_qty * ld["unit_price"], 2)
            total_est = round(total_est + est_amt, 2)
            plan_items.append((ld["id"], ld["current_stock"], ld["min_stock_alert"], suggested_qty, est_amt))

        cur = conn.execute(
            """
            INSERT INTO purchase_plans (plan_no, pharmacy_id, status, total_estimated_amount, created_by)
            VALUES (?, ?, '已发往药库', ?, ?);
            """,
            (plan_no, pharmacy_id, total_est, user["user_id"]),
        )
        plan_id = cur.lastrowid
        conn.executemany(
            """
            INSERT INTO purchase_plan_items (plan_id, drug_id, current_stock, min_stock_alert, suggested_qty, estimated_amount)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            [(plan_id, d_id, cur_s, min_s, sug, est) for d_id, cur_s, min_s, sug, est in plan_items],
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "生成进药计划", "purchase_plan", plan_no,
            f"自动扫描缺药 {len(plan_items)} 种，预估金额 {total_est:.2f} 元并已发往药库"
        )
        return {"id": plan_id, "plan_no": plan_no, "status": "已发往药库", "item_count": len(plan_items), "total_estimated_amount": total_est}


@router.get("/warehouse-outbounds")
def list_warehouse_outbounds(
    pharmacy_id: Optional[int] = Query(default=None),
    _: Dict = Depends(require_roles("pharmacist", "admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    sql = """
        SELECT w.*, ph.name AS pharmacy_name
        FROM warehouse_outbound_orders w JOIN pharmacies ph ON w.pharmacy_id = ph.id
        WHERE 1=1
    """
    params = []
    if pharmacy_id:
        sql += " AND w.pharmacy_id = ?"
        params.append(pharmacy_id)
    sql += " ORDER BY w.id DESC;"
    rows = conn.execute(sql, params).fetchall()
    result = []
    for r in rows:
        od = dict(r)
        items = conn.execute(
            """
            SELECT wi.*, d.generic_name, d.specification
            FROM warehouse_outbound_items wi JOIN drugs d ON wi.drug_id = d.id
            WHERE wi.outbound_id = ?;
            """,
            (r["id"],),
        ).fetchall()
        od["items"] = [dict(i) for i in items]
        result.append(od)
    return result


@router.post("/warehouse-outbounds/{outbound_id}/confirm")
def confirm_warehouse_inbound(
    outbound_id: int,
    user: Dict = Depends(require_roles("pharmacist", "admin")),
):
    """第8条：对药库发到本药房的出库单执行入库确认（原子事务增加批次库存并记入明细账）。"""
    with db_transaction() as conn:
        order = conn.execute("SELECT * FROM warehouse_outbound_orders WHERE id = ?;", (outbound_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="药库出库单不存在")
        if order["status"] == "已入库确认":
            raise HTTPException(status_code=400, detail="该出库单已确认入库，请勿重复操作")

        items = conn.execute(
            """
            SELECT wi.*, d.unit_price
            FROM warehouse_outbound_items wi JOIN drugs d ON wi.drug_id = d.id
            WHERE wi.outbound_id = ?;
            """,
            (outbound_id,),
        ).fetchall()
        for item in items:
            existing_batch = conn.execute(
                "SELECT id, quantity FROM drug_batches WHERE pharmacy_id = ? AND drug_id = ? AND batch_no = ?;",
                (order["pharmacy_id"], item["drug_id"], item["batch_no"]),
            ).fetchone()
            if existing_batch:
                conn.execute(
                    "UPDATE drug_batches SET quantity = quantity + ? WHERE id = ?;",
                    (item["quantity"], existing_batch["id"]),
                )
                batch_id = existing_batch["id"]
            else:
                b_cur = conn.execute(
                    """
                    INSERT INTO drug_batches (pharmacy_id, drug_id, batch_no, expiry_date, quantity, cost_price)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (order["pharmacy_id"], item["drug_id"], item["batch_no"], item["expiry_date"], item["quantity"], item["cost_price"]),
                )
                batch_id = b_cur.lastrowid

            total_after = conn.execute(
                "SELECT COALESCE(SUM(quantity), 0) AS qty FROM drug_batches WHERE pharmacy_id = ? AND drug_id = ?;",
                (order["pharmacy_id"], item["drug_id"]),
            ).fetchone()["qty"]

            conn.execute(
                """
                INSERT INTO stock_transactions (
                    pharmacy_id, drug_id, batch_id, tx_type, quantity_delta,
                    balance_after, unit_price, amount, related_order_no, operator_id, remark
                ) VALUES (?, ?, ?, '入库确认', ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    order["pharmacy_id"], item["drug_id"], batch_id, item["quantity"],
                    total_after, item["unit_price"], round(item["quantity"] * item["unit_price"], 2),
                    order["outbound_no"], user["user_id"], f"药库出库单 {order['outbound_no']} 入库确认"
                ),
            )

        conn.execute(
            "UPDATE warehouse_outbound_orders SET status = '已入库确认', confirmed_at = datetime('now', 'localtime'), confirmed_by = ? WHERE id = ?;",
            (user["user_id"], outbound_id),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "药房入库确认", "warehouse_outbound", order["outbound_no"], f"确认 {len(items)} 项药品入库"
        )
        return {"id": outbound_id, "outbound_no": order["outbound_no"], "status": "已入库确认"}


@router.post("/stock/adjust")
def adjust_pharmacy_stock(
    body: StockAdjustRequest,
    user: Dict = Depends(require_roles("pharmacist", "admin")),
):
    """第9条：药房药品调拨、盘点、报损、调换与退药功能（全走事务并记录明细账）。"""
    with db_transaction() as conn:
        batch = conn.execute(
            "SELECT * FROM drug_batches WHERE id = ? AND pharmacy_id = ? AND drug_id = ?;",
            (body.batch_id, body.pharmacy_id, body.drug_id),
        ).fetchone()
        if not batch:
            raise HTTPException(status_code=404, detail="未找到对应的药房药品批次")

        drug = conn.execute("SELECT generic_name, unit_price FROM drugs WHERE id = ?;", (body.drug_id,)).fetchone()
        order_no = f"ADJ-{uuid.uuid4().hex[:8].upper()}"

        if body.action_type == "盘点":
            if body.quantity < 0:
                raise HTTPException(status_code=400, detail="盘点实际库存不能为负数")
            delta = body.quantity - batch["quantity"]
            conn.execute("UPDATE drug_batches SET quantity = ? WHERE id = ?;", (body.quantity, batch["id"]))
            tx_type = "盘点调整"
        elif body.action_type == "退药":
            if body.quantity <= 0:
                raise HTTPException(status_code=400, detail="退药数量必须大于 0")
            delta = body.quantity
            conn.execute("UPDATE drug_batches SET quantity = quantity + ? WHERE id = ?;", (delta, batch["id"]))
            tx_type = "退药入库"
        elif body.action_type in ("报损", "调换"):
            if body.quantity <= 0:
                raise HTTPException(status_code=400, detail="操作数量必须大于 0")
            if batch["quantity"] < body.quantity:
                raise HTTPException(status_code=400, detail="当前批次库存不足，无法执行操作")
            delta = -body.quantity
            conn.execute("UPDATE drug_batches SET quantity = quantity - ? WHERE id = ?;", (body.quantity, batch["id"]))
            tx_type = "报损出库" if body.action_type == "报损" else "调换出库"
        elif body.action_type == "调拨":
            if body.quantity <= 0:
                raise HTTPException(status_code=400, detail="调拨数量必须大于 0")
            if not body.target_pharmacy_id or body.target_pharmacy_id == body.pharmacy_id:
                raise HTTPException(status_code=400, detail="调拨必须指定不同的目标药房")
            if batch["quantity"] < body.quantity:
                raise HTTPException(status_code=400, detail="当前批次库存不足，无法调拨")
            delta = -body.quantity
            conn.execute("UPDATE drug_batches SET quantity = quantity - ? WHERE id = ?;", (body.quantity, batch["id"]))
            tx_type = "调拨出库"

            target_batch = conn.execute(
                "SELECT id FROM drug_batches WHERE pharmacy_id = ? AND drug_id = ? AND batch_no = ?;",
                (body.target_pharmacy_id, body.drug_id, batch["batch_no"]),
            ).fetchone()
            if target_batch:
                conn.execute("UPDATE drug_batches SET quantity = quantity + ? WHERE id = ?;", (body.quantity, target_batch["id"]))
                t_bid = target_batch["id"]
            else:
                t_cur = conn.execute(
                    """
                    INSERT INTO drug_batches (pharmacy_id, drug_id, batch_no, expiry_date, quantity, cost_price)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (body.target_pharmacy_id, body.drug_id, batch["batch_no"], batch["expiry_date"], body.quantity, batch["cost_price"]),
                )
                t_bid = t_cur.lastrowid

            t_bal = conn.execute(
                "SELECT COALESCE(SUM(quantity), 0) AS qty FROM drug_batches WHERE pharmacy_id = ? AND drug_id = ?;",
                (body.target_pharmacy_id, body.drug_id),
            ).fetchone()["qty"]
            conn.execute(
                """
                INSERT INTO stock_transactions (
                    pharmacy_id, drug_id, batch_id, tx_type, quantity_delta,
                    balance_after, unit_price, amount, related_order_no, operator_id, remark
                ) VALUES (?, ?, ?, '调拨入库', ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    body.target_pharmacy_id, body.drug_id, t_bid, body.quantity,
                    t_bal, drug["unit_price"], round(body.quantity * drug["unit_price"], 2),
                    order_no, user["user_id"], f"由药房 {body.pharmacy_id} 调入：{body.remark}"
                ),
            )
        else:
            raise HTTPException(status_code=400, detail="不支持的库存异动类型")

        total_after = conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) AS qty FROM drug_batches WHERE pharmacy_id = ? AND drug_id = ?;",
            (body.pharmacy_id, body.drug_id),
        ).fetchone()["qty"]

        conn.execute(
            """
            INSERT INTO stock_transactions (
                pharmacy_id, drug_id, batch_id, tx_type, quantity_delta,
                balance_after, unit_price, amount, related_order_no, operator_id, remark
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                body.pharmacy_id, body.drug_id, batch["id"], tx_type, delta,
                total_after, drug["unit_price"], round(abs(delta) * drug["unit_price"], 2),
                order_no, user["user_id"], body.remark or f"{body.action_type}操作"
            ),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            f"药房{body.action_type}", "drug_batch", str(batch["id"]),
            f"药品 {drug['generic_name']} 批次 {batch['batch_no']} 变动 {delta}，结存 {total_after}"
        )
        return {"order_no": order_no, "tx_type": tx_type, "quantity_delta": delta, "balance_after": total_after}


@router.post("/settlements")
def create_settlement(
    body: SettlementCreate,
    user: Dict = Depends(require_roles("pharmacist", "admin")),
):
    """第10条：日结、月结和年结算，并自动比较会计账（期初+入-出）与实物账（批次结存）平衡关系。"""
    with db_transaction() as conn:
        in_row = conn.execute(
            """
            SELECT COALESCE(SUM(quantity_delta), 0) AS qty, COALESCE(SUM(amount), 0) AS amt
            FROM stock_transactions WHERE pharmacy_id = ? AND quantity_delta > 0;
            """,
            (body.pharmacy_id,),
        ).fetchone()
        out_row = conn.execute(
            """
            SELECT COALESCE(SUM(ABS(quantity_delta)), 0) AS qty, COALESCE(SUM(amount), 0) AS amt
            FROM stock_transactions WHERE pharmacy_id = ? AND quantity_delta < 0;
            """,
            (body.pharmacy_id,),
        ).fetchone()
        phys_row = conn.execute(
            """
            SELECT COALESCE(SUM(b.quantity), 0) AS qty,
                   COALESCE(SUM(b.quantity * d.unit_price), 0) AS amt
            FROM drug_batches b JOIN drugs d ON b.drug_id = d.id
            WHERE b.pharmacy_id = ?;
            """,
            (body.pharmacy_id,),
        ).fetchone()

        inbound_qty = in_row["qty"]
        outbound_qty = out_row["qty"]
        book_closing_qty = inbound_qty - outbound_qty
        physical_closing_qty = phys_row["qty"]
        book_amount = round(in_row["amt"] - out_row["amt"], 2)
        physical_amount = round(phys_row["amt"], 2)
        is_balanced = 1 if book_closing_qty == physical_closing_qty else 0

        cur = conn.execute(
            """
            INSERT INTO pharmacy_settlements (
                pharmacy_id, period_type, period_label, opening_qty, inbound_qty, outbound_qty,
                book_closing_qty, physical_closing_qty, is_balanced, book_amount, physical_amount, operator_id
            ) VALUES (?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                body.pharmacy_id, body.period_type, body.period_label, inbound_qty, outbound_qty,
                book_closing_qty, physical_closing_qty, is_balanced, book_amount, physical_amount, user["user_id"]
            ),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            f"药房{body.period_type}", "settlement", str(cur.lastrowid),
            f"账期 {body.period_label}：会计账={book_closing_qty}，实物账={physical_closing_qty}，平衡={bool(is_balanced)}"
        )
        return {
            "id": cur.lastrowid,
            "period_type": body.period_type,
            "period_label": body.period_label,
            "inbound_qty": inbound_qty,
            "outbound_qty": outbound_qty,
            "book_closing_qty": book_closing_qty,
            "physical_closing_qty": physical_closing_qty,
            "is_balanced": bool(is_balanced),
            "book_amount": book_amount,
            "physical_amount": physical_amount,
        }


@router.get("/settlements")
def list_settlements(
    pharmacy_id: Optional[int] = Query(default=None),
    _: Dict = Depends(require_roles("pharmacist", "admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    sql = """
        SELECT s.*, ph.name AS pharmacy_name
        FROM pharmacy_settlements s JOIN pharmacies ph ON s.pharmacy_id = ph.id
        WHERE 1=1
    """
    params = []
    if pharmacy_id:
        sql += " AND s.pharmacy_id = ?"
        params.append(pharmacy_id)
    sql += " ORDER BY s.id DESC;"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


@router.get("/ledger")
def query_stock_ledger(
    pharmacy_id: Optional[int] = Query(default=None),
    drug_id: Optional[int] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    _: Dict = Depends(require_roles("pharmacist", "admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    """第11条：任意时间段入库药品消耗及单品入、出、存明细账查询。"""
    sql = """
        SELECT st.*, ph.name AS pharmacy_name, d.generic_name, d.specification,
               b.batch_no, u.full_name AS operator_name
        FROM stock_transactions st
        JOIN pharmacies ph ON st.pharmacy_id = ph.id
        JOIN drugs d ON st.drug_id = d.id
        LEFT JOIN drug_batches b ON st.batch_id = b.id
        LEFT JOIN users u ON st.operator_id = u.id
        WHERE 1=1
    """
    params = []
    if pharmacy_id:
        sql += " AND st.pharmacy_id = ?"
        params.append(pharmacy_id)
    if drug_id:
        sql += " AND st.drug_id = ?"
        params.append(drug_id)
    if start_date:
        sql += " AND date(st.created_at) >= ?"
        params.append(start_date)
    if end_date:
        sql += " AND date(st.created_at) <= ?"
        params.append(end_date)
    sql += " ORDER BY st.id DESC LIMIT 200;"
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    total_in = sum(r["quantity_delta"] for r in rows if r["quantity_delta"] > 0)
    total_out = sum(abs(r["quantity_delta"]) for r in rows if r["quantity_delta"] < 0)
    return {"total_in": total_in, "total_out": total_out, "records": rows}


@router.get("/inpatient/admissions")
def list_inpatient_admissions(
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """第4条：查询在院住院患者及累计药品记账总额。"""
    rows = conn.execute(
        """
        SELECT a.id, a.admission_no, a.patient_id, p.name AS patient_name, p.id_card_masked,
               dep.name AS department_name, doc.name AS doctor_name, a.ward_bed, a.status, a.admitted_at,
               COALESCE((SELECT SUM(il.amount) FROM inpatient_ledger il WHERE il.admission_id = a.id), 0) AS total_billed
        FROM inpatient_admissions a
        JOIN patients p ON a.patient_id = p.id
        JOIN departments dep ON a.department_id = dep.id
        JOIN doctors doc ON a.doctor_id = doc.id
        ORDER BY a.id DESC;
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/inpatient/orders")
def list_inpatient_orders(
    pharmacy_id: Optional[int] = Query(default=None),
    _: Dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """第4条：查询住院医嘱列表。"""
    sql = """
        SELECT o.*, a.admission_no, a.ward_bed, p.name AS patient_name, p.id_card_masked,
               doc.name AS doctor_name, ph.name AS pharmacy_name,
               d.generic_name, d.specification, d.dosage_form, d.manufacturer, d.insurance_type,
               (SELECT b.batch_no FROM drug_batches b WHERE b.pharmacy_id = o.pharmacy_id AND b.drug_id = o.drug_id AND b.quantity > 0 ORDER BY b.expiry_date ASC, b.id ASC LIMIT 1) AS batch_no,
               (SELECT b.expiry_date FROM drug_batches b WHERE b.pharmacy_id = o.pharmacy_id AND b.drug_id = o.drug_id AND b.quantity > 0 ORDER BY b.expiry_date ASC, b.id ASC LIMIT 1) AS expiry_date
        FROM inpatient_orders o
        JOIN inpatient_admissions a ON o.admission_id = a.id
        JOIN patients p ON o.patient_id = p.id
        JOIN doctors doc ON o.doctor_id = doc.id
        JOIN pharmacies ph ON o.pharmacy_id = ph.id
        JOIN drugs d ON o.drug_id = d.id
        WHERE 1=1
    """
    params = []
    if pharmacy_id:
        sql += " AND o.pharmacy_id = ?"
        params.append(pharmacy_id)
    sql += " ORDER BY o.id DESC;"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


@router.post("/inpatient/orders")
def create_inpatient_order(
    body: InpatientOrderCreate,
    user: Dict = Depends(require_roles("doctor", "admin")),
):
    """第4条：医生开具住院药品医嘱（后端自动按药品档案单价计算金额）。"""
    with db_transaction() as conn:
        adm = conn.execute(
            "SELECT id, patient_id, doctor_id, status FROM inpatient_admissions WHERE id = ?;",
            (body.admission_id,),
        ).fetchone()
        if not adm or adm["status"] != "在院":
            raise HTTPException(status_code=404, detail="在院患者记录不存在或已出院")

        drug = conn.execute("SELECT id, generic_name, unit_price, is_active FROM drugs WHERE id = ?;", (body.drug_id,)).fetchone()
        if not drug or not drug["is_active"]:
            raise HTTPException(status_code=404, detail="药品不存在或已停用")

        total_amount = calculate_item_subtotal(drug["unit_price"], body.quantity)
        order_no = f"ORD-{uuid.uuid4().hex[:8].upper()}"
        cur = conn.execute(
            """
            INSERT INTO inpatient_orders (
                order_no, admission_id, patient_id, doctor_id, pharmacy_id, drug_id,
                quantity, unit_price, total_amount, dosage_note, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '待划价记账');
            """,
            (
                order_no, adm["id"], adm["patient_id"], adm["doctor_id"], body.pharmacy_id,
                body.drug_id, body.quantity, drug["unit_price"], total_amount, body.dosage_note
            ),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "开具住院医嘱", "inpatient_order", order_no,
            f"药品 {drug['generic_name']} × {body.quantity}，金额 {total_amount:.2f} 元"
        )
        return {"id": cur.lastrowid, "order_no": order_no, "status": "待划价记账", "total_amount": total_amount}


@router.post("/inpatient/orders/{order_id}/bill")
def bill_inpatient_order(
    order_id: int,
    user: Dict = Depends(require_roles("pharmacist", "cashier", "admin")),
):
    """第4条：为住院患者执行划价与记账（原子事务重算金额、写住院记账明细、置为已记账待发药）。"""
    with db_transaction() as conn:
        order = conn.execute("SELECT * FROM inpatient_orders WHERE id = ?;", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="住院医嘱不存在")
        if order["status"] != "待划价记账":
            raise HTTPException(status_code=400, detail=f"医嘱当前状态为【{order['status']}】，不能重复划价记账")

        drug = conn.execute("SELECT unit_price, generic_name FROM drugs WHERE id = ?;", (order["drug_id"],)).fetchone()
        recalc_amount = calculate_item_subtotal(drug["unit_price"], order["quantity"])

        conn.execute(
            """
            UPDATE inpatient_orders
            SET unit_price = ?, total_amount = ?, status = '已记账待发药', billed_at = datetime('now', 'localtime')
            WHERE id = ?;
            """,
            (drug["unit_price"], recalc_amount, order_id),
        )
        conn.execute(
            "INSERT INTO inpatient_ledger (admission_id, order_id, amount, operator_id) VALUES (?, ?, ?, ?);",
            (order["admission_id"], order_id, recalc_amount, user["user_id"]),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "住院划价记账", "inpatient_order", order["order_no"],
            f"住院患者记账 {recalc_amount:.2f} 元（{drug['generic_name']} × {order['quantity']}）"
        )
        return {"id": order_id, "order_no": order["order_no"], "status": "已记账待发药", "total_amount": recalc_amount}


@router.post("/inpatient/orders/{order_id}/dispense")
def dispense_inpatient_order(
    order_id: int,
    user: Dict = Depends(require_roles("pharmacist", "admin")),
):
    """第4条：按住院医嘱执行摆药发药（原子事务校验已记账并按 FEFO 批次扣减库存）。"""
    with db_transaction() as conn:
        order = conn.execute("SELECT * FROM inpatient_orders WHERE id = ?;", (order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="住院医嘱不存在")
        if order["status"] == "待划价记账":
            raise HTTPException(status_code=400, detail="该住院医嘱尚未划价记账，禁止发药")
        if order["status"] != "已记账待发药":
            raise HTTPException(status_code=400, detail=f"医嘱当前状态为【{order['status']}】，无法发药")

        drug = conn.execute("SELECT unit_price, generic_name FROM drugs WHERE id = ?;", (order["drug_id"],)).fetchone()
        deducted = deduct_batch_stock_fefo(
            conn=conn,
            pharmacy_id=order["pharmacy_id"],
            drug_id=order["drug_id"],
            required_qty=order["quantity"],
            unit_price=drug["unit_price"],
            related_order_no=order["order_no"],
            operator_id=user["user_id"],
        )
        conn.execute(
            """
            UPDATE inpatient_orders
            SET status = '已摆药发药', dispenser_id = ?, dispensed_at = datetime('now', 'localtime')
            WHERE id = ?;
            """,
            (user["user_id"], order_id),
        )
        write_audit_log(
            conn, user["user_id"], user["username"], user["role"],
            "按医嘱住院发药", "inpatient_order", order["order_no"],
            f"药品 {drug['generic_name']} × {order['quantity']}，扣减批次：{deducted}"
        )
        return {"id": order_id, "order_no": order["order_no"], "status": "已摆药发药", "deducted": deducted}
