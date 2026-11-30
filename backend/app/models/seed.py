from datetime import date, timedelta
from typing import Optional

from app.database import get_connection
from app.security import hash_password, mask_id_card


def seed_demo_data(db_path: Optional[str] = None) -> None:
    """幂等初始化充实演示数据：三个门诊药房（PH01/PH02/PH03）的每个业务模块均严格预置 20 条数据。"""
    conn = get_connection(db_path)
    try:
        today = date.today()
        near_exp = (today + timedelta(days=30)).isoformat()
        expired_exp = (today - timedelta(days=10)).isoformat()
        normal_exp = (today + timedelta(days=365)).isoformat()
        far_exp = (today + timedelta(days=540)).isoformat()

        existing_users = conn.execute("SELECT COUNT(*) AS cnt FROM users;").fetchone()["cnt"]
        if existing_users == 0:
            # 1. 三个门诊药房
            pharmacies = [
                ("PH01", "中心门诊西药房", "门诊楼一楼大厅东侧", 0),
                ("PH02", "门诊中药房", "门诊楼一楼大厅西侧", 0),
                ("PH03", "急诊药房", "急诊科一楼", 1),
            ]
            conn.executemany(
                "INSERT INTO pharmacies (code, name, location, require_two_level_audit) VALUES (?, ?, ?, ?);",
                pharmacies,
            )

            # 2. 4种角色账号
            users = [
                ("admin", hash_password("Admin@123"), "张主任（系统管理员）", "admin", None),
                ("doctor1", hash_password("Doctor@123"), "李明华（内科主任医师）", "doctor", None),
                ("cashier1", hash_password("Cashier@123"), "王雪（门诊收费员）", "cashier", None),
                ("pharmacist1", hash_password("Pharma@123"), "陈静（主管药师）", "pharmacist", 1),
                ("pharmacist2", hash_password("Pharma@123"), "刘伟（急诊药房药师）", "pharmacist", 3),
            ]
            conn.executemany(
                "INSERT INTO users (username, password_hash, full_name, role, pharmacy_id) VALUES (?, ?, ?, ?, ?);",
                users,
            )

            # 3. 科室与医生
            depts = [
                ("消化内科", "门诊二楼A区", "胃肠、肝胆及消化系统疾病诊疗"),
                ("呼吸内科", "门诊二楼B区", "呼吸道感染、支气管炎及肺部疾病诊疗"),
                ("心血管内科", "门诊三楼A区", "高血压、冠心病及心律失常专科"),
                ("急诊科", "急诊楼一楼", "24小时急危重症抢救与处置"),
                ("中医内科", "门诊四楼C区", "中药汤剂、中成药辨证施治"),
            ]
            conn.executemany(
                "INSERT INTO departments (name, location, description) VALUES (?, ?, ?);",
                depts,
            )

            doc_user_id = conn.execute("SELECT id FROM users WHERE username = 'doctor1';").fetchone()["id"]
            doctors = [
                ("李明华", "主任医师", 1, "消化道炎症与胃溃疡", doc_user_id),
                ("赵建国", "副主任医师", 2, "急性呼吸道感染与慢阻肺", None),
                ("周敏", "主治医师", 3, "原发性高血压规范管理", None),
                ("孙强", "主治医师", 4, "急诊外伤与急性腹痛", None),
                ("陈仲景", "主任中医师", 5, "脾胃调理与呼吸道中成药治疗", None),
            ]
            conn.executemany(
                "INSERT INTO doctors (name, title, department_id, specialty, user_id) VALUES (?, ?, ?, ?, ?);",
                doctors,
            )

            # 4. 未来7天排班号源（充足余号）
            doctor_rows = conn.execute("SELECT id FROM doctors;").fetchall()
            for d_row in doctor_rows:
                for offset in range(0, 7):
                    s_date = (today + timedelta(days=offset)).isoformat()
                    for period in ("上午", "下午"):
                        conn.execute(
                            "INSERT INTO schedules (doctor_id, schedule_date, period, total_slots, remaining_slots) VALUES (?, ?, ?, ?, ?);",
                            (d_row["id"], s_date, period, 50, 50),
                        )

            # 5. 20位脱敏患者
            patients = [
                ("林晓梅", "女", "1991-05-14", mask_id_card("430102199105142821"), "13800138001"),
                ("张伟强", "男", "1985-11-03", mask_id_card("430103198511034519"), "13800138002"),
                ("王芳", "女", "1976-08-22", mask_id_card("43010419760822102X"), "13800138003"),
                ("刘建军", "男", "1958-03-19", mask_id_card("430105195803193317"), "13800138004"),
                ("陈思颖", "女", "2001-12-08", mask_id_card("430111200112085426"), "13800138005"),
                ("周子轩", "男", "2016-07-25", mask_id_card("430102201607251112"), "13800138006"),
                ("黄桂兰", "女", "1964-09-30", mask_id_card("430103196409306623"), "13800138007"),
                ("吴志远", "男", "1994-02-11", mask_id_card("430104199402117815"), "13800138008"),
                ("徐文静", "女", "1989-04-06", mask_id_card("430102198904062124"), "13800138009"),
                ("孙立新", "男", "1972-10-18", mask_id_card("430105197210183911"), "13800138010"),
                ("胡美玲", "女", "1997-01-27", mask_id_card("430111199701274428"), "13800138011"),
                ("朱国强", "男", "1960-06-15", mask_id_card("430103196006151513"), "13800138012"),
                ("郭雅婷", "女", "2003-09-09", mask_id_card("430104200309095220"), "13800138013"),
                ("何明哲", "男", "1981-07-12", mask_id_card("430102198107126816"), "13800138014"),
                ("高丽华", "女", "1968-12-01", mask_id_card("430105196812017729"), "13800138015"),
                ("罗俊杰", "男", "1999-03-23", mask_id_card("430111199903238114"), "13800138016"),
                ("梁佩珊", "女", "1987-08-17", mask_id_card("430103198708179227"), "13800138017"),
                ("谢振华", "男", "1955-05-05", mask_id_card("430104195505051018"), "13800138018"),
                ("唐欣怡", "女", "2012-11-29", mask_id_card("430102201211292225"), "13800138019"),
                ("冯海涛", "男", "1990-06-30", mask_id_card("430105199006303412"), "13800138020"),
            ]
            conn.executemany(
                "INSERT INTO patients (name, gender, birth_date, id_card_masked, phone) VALUES (?, ?, ?, ?, ?);",
                patients,
            )

            # 6. 22种药品档案（结合《药品数据.xlsx》真实目录挑选）
            drugs = [
                ("阿莫西林胶囊", "再林", "羟氨苄青霉素", "0.25g*24粒/盒", "胶囊剂", "甲类", "XA01CA04", "先声药业", "集中采购", "处方药", "西药", 24, 18.50, 30, 0),
                ("奥美拉唑肠溶胶囊", "洛赛克", "奥美拉唑", "20mg*14粒/盒", "肠溶胶囊", "甲类", "XA02BC01", "阿斯利康制药", "集中采购", "处方药", "西药", 14, 36.00, 25, 0),
                ("布洛芬缓释胶囊", "芬必得", "异丁苯丙酸", "0.3g*20粒/盒", "缓释胶囊", "乙类", "XM01AE01", "中美天津史克", "常规采购", "非处方药", "西药", 20, 24.80, 20, 0),
                ("盐酸氨溴索口服溶液", "沐舒坦", "氨溴索", "100ml/瓶", "口服溶液", "甲类", "XR05CB06", "勃林格殷格翰", "集中采购", "非处方药", "西药", 1, 29.00, 20, 0),
                ("硝苯地平控释片", "拜新同", "心痛定控释片", "30mg*7片/盒", "控释片", "甲类", "XC08CA05", "拜耳医药", "集中采购", "处方药", "西药", 7, 32.50, 25, 0),
                ("连花清瘟胶囊", "以岭连花清瘟", "清瘟胶囊", "0.35g*36粒/盒", "胶囊剂", "甲类", "XZ01AA01", "以岭药业", "常规采购", "中成药", "中成药", 36, 26.00, 30, 0),
                ("地西泮片", "安定", "苯甲二氮卓", "2.5mg*20片/盒", "片剂", "甲类", "XN05BA01", "华中药业", "定点采购", "精神药品(二类)", "控制药品", 20, 12.00, 15, 1),
                ("磷酸可待因片", "可待因", "甲基吗啡", "15mg*10片/盒", "片剂", "乙类", "XR05DA04", "青海制药", "定点采购", "麻醉药品", "控制药品", 10, 45.00, 10, 1),
                ("铝碳酸镁", "威地美", "达喜", "0.5g", "片剂", "乙类", "X-A02AD-L183-A001", "重庆华森制药股份有限公司", "医保目录", "非处方药", "西药", 20, 40.00, 20, 0),
                ("尿囊素铝", "悉景", "铝克罗", "0.1g", "片剂", "乙类", "X-A02AB-N057-A001", "无锡济民可信山禾药业股份有限公司", "医保目录", "处方药", "西药", 24, 25.00, 20, 0),
                ("复方氢氧化铝", "胃舒平", "复方铝酸铋", "复方", "片剂", "甲类", "X-A02AB-F438-A001", "百正药业股份有限公司", "医保目录", "非处方药", "西药", 30, 22.50, 20, 0),
                ("铝镁加", "安达", "铝镁加混悬液", "15ml:1.5g", "口服混悬剂", "乙类", "X-A02AD-L309-X002", "扬州一洋制药有限公司", "医保目录", "处方药", "西药", 10, 42.50, 15, 0),
                ("海藻酸铝镁", "海藻酸铝镁颗粒", "", "3g", "颗粒剂", "乙类", "X-A02AD-H003-N001", "天津力生制药股份有限公司", "医保目录", "非处方药", "西药", 12, 35.00, 15, 0),
                ("克霉唑", "克霉唑片", "", "0.25g", "片剂", "乙类", "X-A01AB-K079-A001", "朝阳富祥药业有限公司", "医保目录", "处方药", "西药", 12, 15.00, 20, 0),
                ("西地碘", "华素片", "西地碘含片", "1.5mg", "含片", "乙类", "X-A01AB-X004-A002", "江西药都仁和制药有限公司", "医保目录", "非处方药", "西药", 15, 17.50, 20, 0),
                ("碳酸钙甘氨酸", "碳酸钙甘氨酸胶囊", "", "碳酸钙210mg,甘氨酸90mg", "硬胶囊", "乙类", "X-A02AC-T015-E001", "天津金虹胜利药业有限公司", "医保目录", "非处方药", "西药", 24, 27.50, 20, 0),
                ("板蓝根颗粒", "白云山板蓝根", "板蓝根冲剂", "10g*20袋/盒", "颗粒剂", "甲类", "Z-A01AA-B012", "广州白云山和记黄埔中药", "常规采购", "中成药", "中成药", 20, 19.00, 25, 0),
                ("藿香正气口服液", "太极藿香正气", "藿香正气水", "10ml*10支/盒", "口服液", "甲类", "Z-A03FA-H005", "太极集团重庆涪陵制药", "常规采购", "中成药", "中成药", 10, 28.00, 20, 0),
                ("糠甾醇", "糠甾醇片", "", "40mg", "片剂", "乙类", "X-A01AD-K038-A001", "江苏四环生物制药有限公司", "医保目录", "处方药", "西药", 20, 20.00, 20, 0),
                ("复方木香铝镁", "复方木香铝镁片", "", "复方", "片剂", "乙类", "X-A02AD-F409-A001", "上海金城药业有限公司", "医保目录", "处方药", "西药", 24, 30.00, 20, 0),
                ("盖胃平", "盖胃平片", "", "0.8g", "片剂", "乙类", "X-A02AD-G175-A001", "沈阳管城制药有限责任公司", "医保目录", "非处方药", "西药", 20, 32.50, 20, 0),
                ("替格瑞洛", "倍林达", "替格瑞洛片", "90mg", "片剂", "乙类", "X-B01AC-T157-A001", "AstraZeneca AB", "集中采购", "处方药", "西药", 14, 58.00, 20, 0),
            ]
            conn.executemany(
                """
                INSERT INTO drugs (
                    generic_name, trade_name, alias_name, specification, dosage_form,
                    insurance_type, insurance_code, manufacturer, drug_source, drug_attribute,
                    drug_category, pack_size, unit_price, min_stock_alert, is_controlled
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                drugs,
            )

            # 7. 为三个门诊药房（PH01/PH02/PH03）分别生成 22 个药品批次（每家药房均有近效期、过期、低库存预警，且同时生成期初明细账）
            drug_rows_all = conn.execute("SELECT id, unit_price FROM drugs ORDER BY id;").fetchall()
            for ph_id in (1, 2, 3):
                for idx, dr in enumerate(drug_rows_all, start=1):
                    d_id = dr["id"]
                    # 保留测试期望：PH01 的阿莫西林(1)有两个批次且 B20260101 近效期；布洛芬(3)库存15低于20
                    if ph_id == 1 and d_id == 1:
                        ph_batches = [
                            ("B20260101", near_exp, 40, 12.0),
                            ("B20260501", far_exp, 80, 12.0),
                        ]
                    elif d_id == 3:
                        ph_batches = [(f"PH{ph_id}-2026003", normal_exp, 15, 16.0)]
                    elif d_id == 14:
                        ph_batches = [
                            (f"PH{ph_id}-EXP014", expired_exp, 5, 10.0),
                            (f"PH{ph_id}-2026014", normal_exp, 50, 10.0),
                        ]
                    else:
                        exp_d = near_exp if idx % 7 == 0 else normal_exp
                        qty_val = 50 if d_id == 2 and ph_id == 1 else (35 + (idx % 5) * 10)
                        ph_batches = [(f"PH{ph_id}-2026{d_id:03d}", exp_d, qty_val, round(dr["unit_price"] * 0.65, 2))]

                    for b_no, exp_dt, q_val, c_price in ph_batches:
                        cur = conn.execute(
                            "INSERT INTO drug_batches (pharmacy_id, drug_id, batch_no, expiry_date, quantity, cost_price) VALUES (?, ?, ?, ?, ?, ?);",
                            (ph_id, d_id, b_no, exp_dt, q_val, c_price),
                        )
                        bal_after = conn.execute(
                            "SELECT COALESCE(SUM(quantity), 0) AS qty FROM drug_batches WHERE pharmacy_id = ? AND drug_id = ?;",
                            (ph_id, d_id),
                        ).fetchone()["qty"]
                        conn.execute(
                            """
                            INSERT INTO stock_transactions (
                                pharmacy_id, drug_id, batch_id, tx_type, quantity_delta,
                                balance_after, unit_price, amount, related_order_no, operator_id, remark
                            ) VALUES (?, ?, ?, '入库确认', ?, ?, ?, ?, 'INIT-STOCK', 1, '系统初始化期初库存');
                            """,
                            (ph_id, d_id, cur.lastrowid, q_val, bal_after, dr["unit_price"], round(q_val * dr["unit_price"], 2)),
                        )

        # 8. 三个药房各 20 条药库出库单（共 60 条：每家 12 待入库确认 + 8 已入库确认）
        existing_ob = conn.execute("SELECT COUNT(*) AS cnt FROM warehouse_outbound_orders;").fetchone()["cnt"]
        if existing_ob == 0:
            for ph_id in (1, 2, 3):
                for i in range(1, 21):
                    st = "待入库确认" if i <= 12 else "已入库确认"
                    conf_at = None if st == "待入库确认" else today.isoformat()
                    conf_by = None if st == "待入库确认" else 4
                    cur = conn.execute(
                        "INSERT INTO warehouse_outbound_orders (outbound_no, pharmacy_id, status, confirmed_at, confirmed_by) VALUES (?, ?, ?, ?, ?);",
                        (f"OUT-PH{ph_id}-{i:03d}", ph_id, st, conf_at, conf_by),
                    )
                    drug_id = ((i - 1) % 20) + 1
                    conn.execute(
                        "INSERT INTO warehouse_outbound_items (outbound_id, drug_id, batch_no, expiry_date, quantity, cost_price) VALUES (?, ?, ?, ?, ?, ?);",
                        (cur.lastrowid, drug_id, f"OB-PH{ph_id}-{i:03d}", far_exp, 20 + (i % 4) * 10, 15.0),
                    )

        # 9. 三个药房各 20 张门诊处方（共 60 条挂号单 + 60 张处方）
        existing_rx = conn.execute("SELECT COUNT(*) AS cnt FROM prescriptions;").fetchone()["cnt"]
        if existing_rx == 0:
            scheds = conn.execute("SELECT id, doctor_id FROM schedules ORDER BY id LIMIT 10;").fetchall()
            diags = [
                ("急性支气管炎", "J20.9"), ("慢性浅表性胃炎", "K29.5"), ("原发性高血压", "I10"),
                ("急性上呼吸道感染", "J06.9"), ("焦虑性失眠症", "G47.0"), ("胃食管反流病", "K21.9"),
                ("急性扁桃体炎", "J03.9"), ("风热感冒", "J00"), ("消化性溃疡", "K27.9"), ("冠心病稳定型心绞痛", "I20.9"),
            ]
            statuses = [
                "已收费", "已收费", "已收费", "已收费", "已收费", "已收费",
                "待收费", "待收费", "待收费", "待收费",
                "一审通过", "一审通过", "一审通过",
                "已发药", "已发药", "已发药", "已发药", "已发药", "已发药", "已发药",
            ]
            drug_rows = conn.execute("SELECT id, unit_price, is_controlled FROM drugs ORDER BY id;").fetchall()
            patient_names = [r["name"] for r in conn.execute("SELECT name FROM patients ORDER BY id;").fetchall()]

            seq = 0
            for ph_id in (1, 2, 3):
                for i in range(20):
                    seq += 1
                    patient_id = (i % 20) + 1
                    sc = scheds[i % len(scheds)]
                    st = statuses[i]
                    reg_st = "候诊" if st == "待收费" else "完成"
                    reg_cur = conn.execute(
                        "INSERT INTO reg_orders (reg_no, patient_id, doctor_id, schedule_id, status, queue_no) VALUES (?, ?, ?, ?, ?, ?);",
                        (f"REG-PH{ph_id}-{i+1:03d}", patient_id, sc["doctor_id"], sc["id"], reg_st, seq),
                    )
                    reg_id = reg_cur.lastrowid

                    diag, icd = diags[i % len(diags)]
                    if ph_id == 2:
                        d_row = drug_rows[(5, 16, 17)[i % 3]]  # 中药房特色中成药
                    elif ph_id == 3:
                        d_row = drug_rows[(0, 2, 7)[i % 3]]    # 急诊药房常用/控制药
                    else:
                        d_row = drug_rows[6 if i in (1, 10) else (i % 5)]  # 西药房含地西泮

                    qty = 1 if d_row["is_controlled"] else (1 + (i % 3))
                    tot = round(d_row["unit_price"] * qty, 2)
                    rx_no = f"RX-PH{ph_id}-{i+1:03d}"
                    paid_at = "datetime('now', 'localtime')" if st != "待收费" else "NULL"
                    rev_at = "datetime('now', 'localtime')" if st in ("一审通过", "已发药") else "NULL"
                    disp_at = "datetime('now', 'localtime')" if st == "已发药" else "NULL"
                    rec_name = patient_names[patient_id - 1] if st == "已发药" else ""

                    rx_cur = conn.execute(
                        f"""
                        INSERT INTO prescriptions (
                            rx_no, reg_order_id, patient_id, doctor_id, pharmacy_id,
                            diagnosis_name, icd10_code, status, total_amount, receiver_name,
                            paid_at, reviewed_at, dispensed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {paid_at}, {rev_at}, {disp_at});
                        """,
                        (rx_no, reg_id, patient_id, sc["doctor_id"], ph_id, diag, icd, st, tot, rec_name),
                    )
                    rx_id = rx_cur.lastrowid
                    conn.execute(
                        "INSERT INTO prescription_items (prescription_id, drug_id, quantity, unit_price, subtotal, dosage_note) VALUES (?, ?, ?, ?, ?, '口服，遵医嘱');",
                        (rx_id, d_row["id"], qty, d_row["unit_price"], tot),
                    )
                    if st != "待收费":
                        pm = ("医保统筹", "微信", "支付宝", "银行卡")[i % 4]
                        conn.execute(
                            "INSERT INTO charge_orders (charge_no, prescription_id, patient_id, total_amount, payment_method, cashier_id) VALUES (?, ?, ?, ?, ?, 3);",
                            (f"CHG-PH{ph_id}-{i+1:03d}", rx_id, patient_id, tot, pm),
                        )

        # 10. 20位住院在院患者 + 三个药房各 20 条住院医嘱（共 60 条）
        existing_adm = conn.execute("SELECT COUNT(*) AS cnt FROM inpatient_admissions;").fetchone()["cnt"]
        if existing_adm == 0:
            dept_names = ["消化内科", "呼吸内科", "心血管内科", "急诊科", "中医内科"]
            for i in range(1, 21):
                dept_id = ((i - 1) % 5) + 1
                conn.execute(
                    """
                    INSERT INTO inpatient_admissions (admission_no, patient_id, department_id, doctor_id, ward_bed, status)
                    VALUES (?, ?, ?, ?, ?, '在院');
                    """,
                    (f"ADM-202611-{i:03d}", i, dept_id, dept_id, f"{dept_names[dept_id-1]}-{i:02d}床"),
                )

            drug_rows = conn.execute("SELECT id, unit_price FROM drugs ORDER BY id LIMIT 10;").fetchall()
            ord_statuses = ["待划价记账"] * 7 + ["已记账待发药"] * 7 + ["已摆药发药"] * 6
            for ph_id in (1, 2, 3):
                for i in range(1, 21):
                    st = ord_statuses[i - 1]
                    d_row = drug_rows[(i - 1) % len(drug_rows)]
                    qty = 1 + (i % 3)
                    tot = round(d_row["unit_price"] * qty, 2)
                    b_at = today.isoformat() if st != "待划价记账" else None
                    d_at = today.isoformat() if st == "已摆药发药" else None
                    cur = conn.execute(
                        """
                        INSERT INTO inpatient_orders (
                            order_no, admission_id, patient_id, doctor_id, pharmacy_id, drug_id,
                            quantity, unit_price, total_amount, dosage_note, status, billed_at, dispensed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '每日2次，按医嘱执行', ?, ?, ?);
                        """,
                        (f"ORD-PH{ph_id}-{i:03d}", i, i, ((i - 1) % 5) + 1, ph_id, d_row["id"], qty, d_row["unit_price"], tot, st, b_at, d_at),
                    )
                    if st != "待划价记账":
                        conn.execute(
                            "INSERT INTO inpatient_ledger (admission_id, order_id, amount, operator_id) VALUES (?, ?, ?, 4);",
                            (i, cur.lastrowid, tot),
                        )

        # 11. 三个药房各 20 份进药计划申请单（共 60 份）
        existing_plans = conn.execute("SELECT COUNT(*) AS cnt FROM purchase_plans;").fetchone()["cnt"]
        if existing_plans == 0:
            for ph_id in (1, 2, 3):
                for i in range(1, 21):
                    st = "已发往药库" if i <= 12 else ("药库已确认" if i <= 18 else "草稿")
                    cur = conn.execute(
                        "INSERT INTO purchase_plans (plan_no, pharmacy_id, status, total_estimated_amount, created_by) VALUES (?, ?, ?, ?, 4);",
                        (f"PLAN-PH{ph_id}-{i:03d}", ph_id, st, round(600.0 + i * 85.5, 2)),
                    )
                    conn.execute(
                        "INSERT INTO purchase_plan_items (plan_id, drug_id, current_stock, min_stock_alert, suggested_qty, estimated_amount) VALUES (?, 3, 15, 20, ?, ?);",
                        (cur.lastrowid, 20 + i, round((20 + i) * 24.8, 2)),
                    )

        # 12. 三个药房各 20 条历史日结/月结结算单（共 60 条）
        existing_settle = conn.execute("SELECT COUNT(*) AS cnt FROM pharmacy_settlements;").fetchone()["cnt"]
        if existing_settle == 0:
            for ph_id in (1, 2, 3):
                for i in range(1, 21):
                    ptype = "日结" if i <= 15 else "月结"
                    label = (today - timedelta(days=i)).isoformat() if ptype == "日结" else f"2026-{(i%12)+1:02d}"
                    conn.execute(
                        """
                        INSERT INTO pharmacy_settlements (
                            pharmacy_id, period_type, period_label, opening_qty, inbound_qty, outbound_qty,
                            book_closing_qty, physical_closing_qty, is_balanced, book_amount, physical_amount, operator_id
                        ) VALUES (?, ?, ?, 500, 120, 80, 540, 540, 1, 14580.0, 14580.0, 4);
                        """,
                        (ph_id, ptype, label),
                    )

        # 13. 20条初始操作审计日志
        existing_logs = conn.execute("SELECT COUNT(*) AS cnt FROM audit_logs;").fetchone()["cnt"]
        if existing_logs == 0:
            actions = [
                (1, "admin", "admin", "系统初始化", "system", "init", "初始化三家药房与22种医保目录药品批次"),
                (3, "cashier1", "cashier", "挂号", "reg_order", "REG-PH1-001", "患者林晓梅挂号消化内科"),
                (2, "doctor1", "doctor", "开方划价", "prescription", "RX-PH1-001", "诊断 急性支气管炎(J20.9)，后端自动划价"),
                (3, "cashier1", "cashier", "门诊收费", "charge_order", "CHG-PH1-001", "处方 RX-PH1-001 医保统筹收费成功"),
                (4, "pharmacist1", "pharmacist", "发药确认", "prescription", "RX-PH1-014", "按 FEFO 批次扣减库存并完成发药"),
                (4, "pharmacist1", "pharmacist", "处方一审通过", "prescription", "RX-PH2-011", "中药房处方完成一级审方"),
                (5, "pharmacist2", "pharmacist", "处方一审通过", "prescription", "RX-PH3-011", "急诊药房控制药品完成一级审方"),
                (4, "pharmacist1", "pharmacist", "住院划价记账", "inpatient_order", "ORD-PH1-008", "住院患者完成医嘱记账"),
                (4, "pharmacist1", "pharmacist", "药房入库确认", "warehouse_outbound", "OUT-PH1-013", "确认药库出库药品入库"),
                (4, "pharmacist1", "pharmacist", "药房日结", "settlement", "2026-11-27", "日结账实核对平衡"),
            ]
            for i in range(20):
                u_id, uname, role, act, ttype, tid, det = actions[i % len(actions)]
                conn.execute(
                    "INSERT INTO audit_logs (user_id, username, role, action, target_type, target_id, detail) VALUES (?, ?, ?, ?, ?, ?, ?);",
                    (u_id, uname, role, act, ttype, f"{tid}-{i+1}", det),
                )

        conn.commit()
    finally:
        conn.close()
