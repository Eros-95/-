import csv
import io
import sqlite3
from typing import Dict, List, Tuple

import chardet


def calculate_item_subtotal(unit_price: float, quantity: int) -> float:
    """后端划价核心函数：严格按药品档案单价 * 数量计算，拒绝负值或零数量。"""
    if unit_price < 0:
        raise ValueError("药品单价不能为负数")
    if quantity <= 0:
        raise ValueError("药品数量必须大于 0")
    return round(unit_price * quantity, 2)


def calculate_prescription_total(items: List[Tuple[float, int]]) -> float:
    total = 0.0
    for unit_price, quantity in items:
        total += calculate_item_subtotal(unit_price, quantity)
    return round(total, 2)


def decode_csv_bytes(raw_bytes: bytes) -> str:
    """支持 UTF-8 / UTF-8-BOM / GBK 自动编码检测，解决 Excel 导出 CSV 乱码问题（第10课 FAQ）。"""
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return raw_bytes.decode("utf-8-sig")
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        detected = chardet.detect(raw_bytes)
        encoding = detected.get("encoding") or "gbk"
        try:
            return raw_bytes.decode(encoding)
        except Exception:
            return raw_bytes.decode("gb18030", errors="replace")


def import_drugs_from_csv(conn: sqlite3.Connection, raw_bytes: bytes, pharmacy_id: int = 1) -> Dict:
    """
    CSV 药品批量导入（第10课）：
    - 逐行校验必填项（通用名、规格、剂型、单价）与单价合法性
    - 错误行不影响合法行，记录行号与原因
    - 合法行按 (generic_name, specification, manufacturer) 去重入库
    """
    text = decode_csv_bytes(raw_bytes)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV 文件为空或缺少表头")

    fieldnames = [f.strip() for f in reader.fieldnames if f]
    required_cols = {"通用名", "规格", "剂型", "单价"}
    if not required_cols.issubset(set(fieldnames)):
        missing = sorted(required_cols - set(fieldnames))
        raise ValueError(f"CSV 缺少必填列: {', '.join(missing)}")

    ph_row = conn.execute("SELECT id FROM pharmacies WHERE id = ?;", (pharmacy_id,)).fetchone()
    if not ph_row:
        ph_row = conn.execute("SELECT id FROM pharmacies ORDER BY id LIMIT 1;").fetchone()
    target_pharmacy_id = ph_row["id"] if ph_row else None

    success_count = 0
    skipped_duplicates = 0
    errors: List[Dict] = []

    for row_idx, raw_row in enumerate(reader, start=2):
        row = {(k.strip() if k else ""): (v.strip() if v else "") for k, v in raw_row.items()}
        generic_name = row.get("通用名", "")
        trade_name = row.get("商品名", "")
        alias_name = row.get("别名", "")
        specification = row.get("规格", "")
        dosage_form = row.get("剂型", "")
        insurance_type = row.get("医保类别", "甲类") or "甲类"
        insurance_code = row.get("医保编码", "")
        manufacturer = row.get("生产厂家", "")
        drug_category = row.get("药品类别", "西药") or "西药"
        unit_price_str = row.get("单价", "")
        stock_str = row.get("库存数量", "0") or "0"

        if not generic_name or not specification or not dosage_form or not unit_price_str:
            errors.append({"row": row_idx, "reason": "必填项缺失（通用名/规格/剂型/单价）"})
            continue

        if insurance_type not in ("甲类", "乙类", "自费"):
            errors.append({"row": row_idx, "reason": f"医保类别非法: {insurance_type}（仅支持 甲类/乙类/自费）"})
            continue

        try:
            unit_price = float(unit_price_str)
            if unit_price <= 0:
                raise ValueError("单价必须大于0")
        except ValueError:
            errors.append({"row": row_idx, "reason": f"单价非法: {unit_price_str}"})
            continue

        try:
            init_stock = int(stock_str)
            if init_stock < 0:
                raise ValueError("库存不能为负")
        except ValueError:
            errors.append({"row": row_idx, "reason": f"库存数量非法: {stock_str}"})
            continue

        dup = conn.execute(
            "SELECT id FROM drugs WHERE generic_name = ? AND specification = ? AND manufacturer = ?;",
            (generic_name, specification, manufacturer),
        ).fetchone()
        if dup:
            skipped_duplicates += 1
            continue

        cur = conn.execute(
            """
            INSERT INTO drugs (
                generic_name, trade_name, alias_name, specification, dosage_form,
                insurance_type, insurance_code, manufacturer, drug_category, unit_price
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                generic_name,
                trade_name,
                alias_name,
                specification,
                dosage_form,
                insurance_type,
                insurance_code,
                manufacturer,
                drug_category,
                round(unit_price, 2),
            ),
        )
        drug_id = cur.lastrowid

        if init_stock > 0 and target_pharmacy_id is not None:
            batch_no = row.get("批号", f"IMP{row_idx:04d}") or f"IMP{row_idx:04d}"
            expiry_date = row.get("效期", "2027-12-31") or "2027-12-31"
            b_cur = conn.execute(
                """
                INSERT INTO drug_batches (pharmacy_id, drug_id, batch_no, expiry_date, quantity, cost_price)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (target_pharmacy_id, drug_id, batch_no, expiry_date, init_stock, round(unit_price * 0.7, 2)),
            )
            conn.execute(
                """
                INSERT INTO stock_transactions (
                    pharmacy_id, drug_id, batch_id, tx_type, quantity_delta,
                    balance_after, unit_price, amount, related_order_no, remark
                ) VALUES (?, ?, ?, '入库确认', ?, ?, ?, ?, 'CSV-IMPORT', 'CSV批量导入期初库存');
                """,
                (target_pharmacy_id, drug_id, b_cur.lastrowid, init_stock, init_stock, unit_price, round(init_stock * unit_price, 2)),
            )

        success_count += 1

    return {
        "success_count": success_count,
        "skipped_duplicates": skipped_duplicates,
        "failed_count": len(errors),
        "errors": errors,
    }
