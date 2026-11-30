import React, { useEffect, useState } from 'react';
import { apiRequest } from '../api/client';
import { Drug, Pharmacy, Prescription, UserInfo } from '../types/his';

interface Props {
  user: UserInfo;
}

export const PharmacyPage: React.FC<Props> = ({ user }) => {
  const [pharmacies, setPharmacies] = useState<Pharmacy[]>([]);
  const [pharmacyId, setPharmacyId] = useState<number>(user.pharmacy_id || 1);
  const [subTab, setSubTab] = useState<'dispense' | 'inpatient' | 'inventory' | 'plans' | 'reconcile' | 'ledger'>('dispense');

  const [prescriptions, setPrescriptions] = useState<Prescription[]>([]);
  const [drugs, setDrugs] = useState<Drug[]>([]);
  const [plans, setPlans] = useState<any[]>([]);
  const [outbounds, setOutbounds] = useState<any[]>([]);
  const [reconcile, setReconcile] = useState<any>(null);
  const [settlements, setSettlements] = useState<any[]>([]);
  const [ledger, setLedger] = useState<{ total_in: number; total_out: number; records: any[] }>({
    total_in: 0,
    total_out: 0,
    records: [],
  });
  const [admissions, setAdmissions] = useState<any[]>([]);
  const [inpatientOrders, setInpatientOrders] = useState<any[]>([]);
  const [newOrdAdmId, setNewOrdAdmId] = useState<number>(1);
  const [newOrdDrugId, setNewOrdDrugId] = useState<number>(1);
  const [newOrdQty, setNewOrdQty] = useState<number>(1);

  const [keyword, setKeyword] = useState('');
  const [msg, setMsg] = useState<{ type: 'ok' | 'error'; text: string } | null>(null);

  // 库存异动表单（调拨/盘点/报损/调换/退药）
  const [adjDrugId, setAdjDrugId] = useState<number>(1);
  const [adjBatchId, setAdjBatchId] = useState<number>(0);
  const [adjAction, setAdjAction] = useState<'调拨' | '盘点' | '报损' | '调换' | '退药'>('盘点');
  const [adjQty, setAdjQty] = useState<number>(1);
  const [adjTargetPhId, setAdjTargetPhId] = useState<number>(2);
  const [adjRemark, setAdjRemark] = useState('');

  const loadData = async (pid = pharmacyId) => {
    try {
      const [phList, rxList, dList] = await Promise.all([
        apiRequest<Pharmacy[]>('/api/pharmacy/list'),
        apiRequest<Prescription[]>('/api/clinic/prescriptions'),
        apiRequest<Drug[]>(`/api/pharmacy/drugs?pharmacy_id=${pid}&keyword=${encodeURIComponent(keyword)}`),
      ]);
      setPharmacies(phList);
      setPrescriptions(rxList.filter((r) => r.pharmacy_id === pid));
      setDrugs(dList);

      if (dList.length) {
        const matched = dList.find((d) => d.id === adjDrugId) || dList[0];
        setAdjDrugId(matched.id);
        if (matched.batches.length) setAdjBatchId(matched.batches[0].id);
      }

      if (user.role === 'pharmacist' || user.role === 'admin') {
        const [pRows, oRows, rec, stRows, led, admRows, ordRows] = await Promise.all([
          apiRequest<any[]>(`/api/pharmacy/purchase-plans?pharmacy_id=${pid}`),
          apiRequest<any[]>(`/api/pharmacy/warehouse-outbounds?pharmacy_id=${pid}`),
          apiRequest<any>(`/api/pharmacy/reconciliation?pharmacy_id=${pid}`),
          apiRequest<any[]>(`/api/pharmacy/settlements?pharmacy_id=${pid}`),
          apiRequest<any>(`/api/pharmacy/ledger?pharmacy_id=${pid}`),
          apiRequest<any[]>('/api/pharmacy/inpatient/admissions'),
          apiRequest<any[]>(`/api/pharmacy/inpatient/orders?pharmacy_id=${pid}`),
        ]);
        setPlans(pRows);
        setOutbounds(oRows);
        setReconcile(rec);
        setSettlements(stRows);
        setLedger(led);
        setAdmissions(admRows);
        setInpatientOrders(ordRows);
      }
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  useEffect(() => {
    loadData(pharmacyId);
  }, [pharmacyId]);

  const handleReview = async (rxId: number) => {
    setMsg(null);
    try {
      const res = await apiRequest<{ rx_no: string }>(`/api/pharmacy/prescriptions/${rxId}/review`, { method: 'POST' });
      setMsg({ type: 'ok', text: `处方 ${res.rx_no} 一级审方通过，可执行二审发药` });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleDispense = async (rx: Prescription) => {
    setMsg(null);
    try {
      const res = await apiRequest<{ rx_no: string; status: string }>(`/api/pharmacy/prescriptions/${rx.id}/dispense`, {
        method: 'POST',
        body: JSON.stringify({ receiver_name: rx.patient_name }),
      });
      setMsg({ type: 'ok', text: `发药核对确认成功：${res.rx_no}（库存已按批次扣减）` });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setMsg(null);
    const form = new FormData();
    form.append('file', file);
    try {
      const res = await apiRequest<{ success_count: number; failed_count: number; skipped_duplicates: number }>(
        '/api/pharmacy/drugs/import-csv',
        { method: 'POST', body: form }
      );
      setMsg({
        type: 'ok',
        text: `CSV导入完成：成功 ${res.success_count} 条，重复跳过 ${res.skipped_duplicates} 条，失败 ${res.failed_count} 条`,
      });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleAutoPlan = async () => {
    setMsg(null);
    try {
      const res = await apiRequest<{ plan_no: string; item_count: number }>(
        `/api/pharmacy/purchase-plans/auto-generate?pharmacy_id=${pharmacyId}`,
        { method: 'POST' }
      );
      setMsg({ type: 'ok', text: `已生成进药计划 ${res.plan_no}（含 ${res.item_count} 种低库存药品）并发往药库` });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleConfirmInbound = async (outboundId: number) => {
    setMsg(null);
    try {
      const res = await apiRequest<{ outbound_no: string }>(`/api/pharmacy/warehouse-outbounds/${outboundId}/confirm`, {
        method: 'POST',
      });
      setMsg({ type: 'ok', text: `出库单 ${res.outbound_no} 入库确认成功，批次库存已增加` });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleStockAdjust = async () => {
    setMsg(null);
    try {
      const res = await apiRequest<{ order_no: string; balance_after: number }>('/api/pharmacy/stock/adjust', {
        method: 'POST',
        body: JSON.stringify({
          pharmacy_id: pharmacyId,
          drug_id: adjDrugId,
          batch_id: adjBatchId,
          action_type: adjAction,
          quantity: adjQty,
          target_pharmacy_id: adjAction === '调拨' ? adjTargetPhId : null,
          remark: adjRemark,
        }),
      });
      setMsg({ type: 'ok', text: `${adjAction}成功（单号 ${res.order_no}），该药品当前总库存 ${res.balance_after}` });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleSettlement = async (periodType: '日结' | '月结' | '年结') => {
    setMsg(null);
    const label =
      periodType === '日结'
        ? new Date().toISOString().slice(0, 10)
        : periodType === '月结'
        ? new Date().toISOString().slice(0, 7)
        : new Date().toISOString().slice(0, 4);
    try {
      const res = await apiRequest<{ is_balanced: boolean; book_closing_qty: number; physical_closing_qty: number }>(
        '/api/pharmacy/settlements',
        {
          method: 'POST',
          body: JSON.stringify({ pharmacy_id: pharmacyId, period_type: periodType, period_label: label }),
        }
      );
      setMsg({
        type: 'ok',
        text: `${periodType}完成（${label}）：会计账 ${res.book_closing_qty} vs 实物账 ${res.physical_closing_qty}，${
          res.is_balanced ? '账实平衡' : '存在差异'
        }`,
      });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };


  const handleCreateInpatientOrder = async () => {
    setMsg(null);
    try {
      const res = await apiRequest<{ order_no: string; total_amount: number }>('/api/pharmacy/inpatient/orders', {
        method: 'POST',
        body: JSON.stringify({
          admission_id: newOrdAdmId,
          pharmacy_id: pharmacyId,
          drug_id: newOrdDrugId,
          quantity: newOrdQty,
          dosage_note: '每日1次，遵医嘱',
        }),
      });
      setMsg({ type: 'ok', text: `住院医嘱开具成功：${res.order_no}，待划价记账 ¥${res.total_amount.toFixed(2)}` });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleBillInpatientOrder = async (orderId: number) => {
    setMsg(null);
    try {
      const res = await apiRequest<{ order_no: string; total_amount: number }>(
        `/api/pharmacy/inpatient/orders/${orderId}/bill`,
        { method: 'POST' }
      );
      setMsg({ type: 'ok', text: `住院划价记账成功：${res.order_no}，记账 ¥${res.total_amount.toFixed(2)}` });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleDispenseInpatientOrder = async (orderId: number) => {
    setMsg(null);
    try {
      const res = await apiRequest<{ order_no: string }>(`/api/pharmacy/inpatient/orders/${orderId}/dispense`, {
        method: 'POST',
      });
      setMsg({ type: 'ok', text: `按医嘱发药成功：${res.order_no}（已按批次扣减库存）` });
      await loadData();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const selectedAdjDrug = drugs.find((d) => d.id === adjDrugId);

  return (
    <div className="page page-pharmacy">
      {msg && <div className={`alert ${msg.type === 'ok' ? 'alert-ok' : 'alert-error'}`}>{msg.text}</div>}

      <header className="page-header"><div><h1 className="page-heading">门诊药房管理工作台</h1><p className="page-desc">多药房切换 · 审方与 FEFO 批次发药 · 住院医嘱发药 · 效期预警 · 对账日结与明细账</p></div><span className="seal" aria-hidden="true">药房</span></header>
      <div className="pharmacy-bar">
        <div className="form-row" style={{ marginBottom: 0 }}>
          <strong>当前药房：</strong>
          <select value={pharmacyId} onChange={(e) => setPharmacyId(Number(e.target.value))}>
            {pharmacies.map((ph) => (
              <option key={ph.id} value={ph.id}>
                {ph.name}（{ph.code}）{ph.require_two_level_audit ? ' [开启二级审核]' : ''}
              </option>
            ))}
          </select>
        </div>

        <div className="subnav-group">
          {[
            ['dispense', '审方发药台'],
            ['inpatient', '住院划价记账发药'],
            ['inventory', '药品批次与效期预警'],
            ['plans', '进药计划与入库确认'],
            ['reconcile', '对账与日/月/年结'],
            ['ledger', '异动与入出存明细账'],
          ].map(([k, label]) => (
            <button
              key={k}
              className={`subnav-btn ${subTab === k ? 'active' : ''}`}
              onClick={() => setSubTab(k as any)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {subTab === 'dispense' && (
        <div className="sheet-panel">
          <h3>门诊审方与发药</h3>
          <div className="table-wrap"><table>
            <thead>
              <tr>
                <th>处方号</th>
                <th>患者 (脱敏)</th>
                <th>开方医生</th>
                <th>药品完整信息</th>
                <th>金额</th>
                <th>状态</th>
                <th>发药/审核操作</th>
              </tr>
            </thead>
            <tbody>
              {prescriptions.map((pr) => (
                <tr key={pr.id}>
                  <td>{pr.rx_no}</td>
                  <td>
                    {pr.patient_name}
                    <div style={{ fontSize: 11, color: '#64748b' }}>{pr.id_card_masked}</div>
                  </td>
                  <td>
                    {pr.doctor_name} ({pr.department_name})
                  </td>
                  <td>
                    {pr.items.map((it) => (
                      <div key={it.id} style={{ fontSize: 12 }}>
                        <strong>{it.generic_name}</strong>（{it.specification} · {it.dosage_form} · {it.manufacturer} · {it.insurance_type}）× {it.quantity}
                        {it.is_controlled ? <span className="badge badge-danger" style={{ marginLeft: 4 }}>控制药品</span> : null}
                      </div>
                    ))}
                  </td>
                  <td>¥{pr.total_amount.toFixed(2)}</td>
                  <td>
                    <span className={`badge ${pr.status === '已发药' ? 'badge-ok' : 'badge-warn'}`}>{pr.status}</span>
                  </td>
                  <td>
                    {pr.status === '已收费' && (
                      <div style={{ display: 'flex', gap: 6 }}>
                        <button className="btn btn-outline" onClick={() => handleReview(pr.id)}>
                          一审通过
                        </button>
                        <button className="btn btn-accent" onClick={() => handleDispense(pr)}>
                          发药确认
                        </button>
                      </div>
                    )}
                    {pr.status === '一审通过' && (
                      <button className="btn btn-accent" onClick={() => handleDispense(pr)}>
                        二审发药确认
                      </button>
                    )}
                    {pr.status === '已发药' && <span style={{ fontSize: 12, color: '#64748b' }}>领药人：{pr.receiver_name}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </div>
      )}


      {subTab === 'inpatient' && (
        <div>
          <div className="sheet-panel">
            <h3>住院医嘱开具</h3>
            <div className="form-row">
              <select value={newOrdAdmId} onChange={(e) => setNewOrdAdmId(Number(e.target.value))}>
                {admissions.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.ward_bed} - {a.patient_name}（{a.admission_no} · 累计记账 ¥{Number(a.total_billed).toFixed(2)}）
                  </option>
                ))}
              </select>
              <select value={newOrdDrugId} onChange={(e) => setNewOrdDrugId(Number(e.target.value))}>
                {drugs.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.generic_name} ({d.specification}) ¥{d.unit_price}
                  </option>
                ))}
              </select>
              <input type="number" min={1} value={newOrdQty} onChange={(e) => setNewOrdQty(Number(e.target.value))} style={{ width: 70 }} />
              <button
                className="btn"
                onClick={handleCreateInpatientOrder}
                disabled={user.role !== 'doctor' && user.role !== 'admin'}
              >
                开具住院医嘱
              </button>
            </div>
          </div>

          <div className="sheet-panel">
            <h3>住院医嘱划价记账与按医嘱发药队列</h3>
            <div className="table-wrap"><table>
              <thead>
                <tr>
                  <th>医嘱号</th>
                  <th>床位 / 患者</th>
                  <th>药品与规格</th>
                  <th>数量</th>
                  <th>划价金额</th>
                  <th>状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {inpatientOrders.map((o) => (
                  <tr key={o.id}>
                    <td>{o.order_no}</td>
                    <td>{o.ward_bed} · {o.patient_name}</td>
                    <td>{o.generic_name}（{o.specification}）</td>
                    <td>{o.quantity}</td>
                    <td>¥{Number(o.total_amount).toFixed(2)}</td>
                    <td>
                      <span className={`badge ${o.status === '已摆药发药' ? 'badge-ok' : o.status === '待划价记账' ? 'badge-warn' : 'badge-info'}`}>
                        {o.status}
                      </span>
                    </td>
                    <td>
                      {o.status === '待划价记账' && (
                        <button className="btn btn-outline" onClick={() => handleBillInpatientOrder(o.id)}>
                          划价记账
                        </button>
                      )}
                      {o.status === '已记账待发药' && (
                        <button className="btn btn-accent" onClick={() => handleDispenseInpatientOrder(o.id)}>
                          按医嘱发药
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          </div>
        </div>
      )}

      {subTab === 'inventory' && (
        <div className="sheet-panel">
          <h3>药品批次与效期</h3>
          <div className="form-row">
            <input value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="搜索通用名/商品名/别名/医保编码" />
            <button className="btn" onClick={() => loadData()}>
              查询
            </button>
            <label className="btn btn-outline" style={{ cursor: 'pointer' }}>
              CSV 批量导入药品
              <input type="file" accept=".csv" style={{ display: 'none' }} onChange={handleCsvUpload} />
            </label>
          </div>
          <div className="table-wrap"><table>
            <thead>
              <tr>
                <th>药品五要素与属性</th>
                <th>类别/控制</th>
                <th>包装数/低限</th>
                <th>单价</th>
                <th>总库存</th>
                <th>批次与效期</th>
              </tr>
            </thead>
            <tbody>
              {drugs.map((d) => (
                <tr key={d.id}>
                  <td>
                    <strong>{d.generic_name}</strong>（{d.trade_name || '-'} / 别名:{d.alias_name || '-'}）
                    <div style={{ fontSize: 11, color: '#64748b' }}>
                      {d.specification} | {d.dosage_form} | {d.insurance_type}({d.insurance_code}) | {d.manufacturer}
                    </div>
                  </td>
                  <td>
                    {d.drug_category}
                    {d.is_controlled ? <div className="badge badge-danger">控制药品</div> : null}
                  </td>
                  <td>
                    {d.pack_size} / 报警:{d.min_stock_alert}
                  </td>
                  <td>¥{d.unit_price.toFixed(2)}</td>
                  <td>
                    <strong>{d.total_stock}</strong>
                    {d.low_stock_alert && <span className="badge badge-danger" style={{ marginLeft: 4 }}>低库存</span>}
                  </td>
                  <td>
                    {d.batches.length === 0 ? (
                      <span style={{ color: '#94a3b8' }}>无批次库存</span>
                    ) : (
                      d.batches.map((b) => (
                        <div key={b.id} style={{ fontSize: 12 }}>
                          批号 {b.batch_no} · 效期 {b.expiry_date} · 数量 {b.quantity}{' '}
                          {b.expiry_status !== '正常' && <span className="badge badge-danger">{b.expiry_status}</span>}
                        </div>
                      ))
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </div>
      )}

      {subTab === 'plans' && (
        <div className="grid-2">
          <div className="sheet-panel">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ borderBottom: 'none', margin: 0 }}>进药计划</h3>
              <button className="btn" onClick={handleAutoPlan}>
                扫描低限自动生成并发往药库
              </button>
            </div>
            <div className="table-wrap"><table>
              <thead>
                <tr>
                  <th>申请单号</th>
                  <th>状态</th>
                  <th>预估金额</th>
                  <th>时间</th>
                </tr>
              </thead>
              <tbody>
                {plans.map((p) => (
                  <tr key={p.id}>
                    <td>{p.plan_no}</td>
                    <td><span className="badge badge-info">{p.status}</span></td>
                    <td>¥{Number(p.total_estimated_amount).toFixed(2)}</td>
                    <td>{p.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          </div>

          <div className="sheet-panel">
            <h3>药库出库入库确认</h3>
            <div className="table-wrap"><table>
              <thead>
                <tr>
                  <th>出库单号</th>
                  <th>明细</th>
                  <th>状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {outbounds.map((o) => (
                  <tr key={o.id}>
                    <td>{o.outbound_no}</td>
                    <td>
                      {o.items.map((i: any) => `${i.generic_name}(${i.batch_no})×${i.quantity}`).join('；')}
                    </td>
                    <td><span className={`badge ${o.status === '已入库确认' ? 'badge-ok' : 'badge-warn'}`}>{o.status}</span></td>
                    <td>
                      {o.status === '待入库确认' && (
                        <button className="btn btn-accent" onClick={() => handleConfirmInbound(o.id)}>
                          入库确认
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          </div>
        </div>
      )}

      {subTab === 'reconcile' && (
        <div className="grid-2">
          <div className="sheet-panel">
            <h3>收费与发药对账</h3>
            {reconcile && (
              <div>
                <p>日期：{reconcile.date}</p>
                <p>门诊收费总金额：<strong>¥{reconcile.charged_amount.toFixed(2)}</strong>（{reconcile.charged_count} 笔）</p>
                <p>药房发药总金额：<strong>¥{reconcile.dispensed_amount.toFixed(2)}</strong>（{reconcile.dispensed_count} 笔）</p>
                <p>
                  对账差额：<strong>¥{reconcile.difference.toFixed(2)}</strong>{' '}
                  <span className={`badge ${reconcile.is_matched ? 'badge-ok' : 'badge-warn'}`}>
                    {reconcile.is_matched ? '账目平齐' : '存在未发药待核对处方'}
                  </span>
                </p>
              </div>
            )}
          </div>

          <div className="sheet-panel">
            <h3>日 / 月 / 年结算</h3>
            <div className="form-row">
              <button className="btn" onClick={() => handleSettlement('日结')}>执行日结</button>
              <button className="btn btn-outline" onClick={() => handleSettlement('月结')}>执行月结</button>
              <button className="btn btn-outline" onClick={() => handleSettlement('年结')}>执行年结</button>
            </div>
            <div className="table-wrap"><table>
              <thead>
                <tr>
                  <th>类型</th>
                  <th>账期</th>
                  <th>会计账</th>
                  <th>实物账</th>
                  <th>平衡状态</th>
                </tr>
              </thead>
              <tbody>
                {settlements.map((s) => (
                  <tr key={s.id}>
                    <td>{s.period_type}</td>
                    <td>{s.period_label}</td>
                    <td>{s.book_closing_qty}</td>
                    <td>{s.physical_closing_qty}</td>
                    <td>
                      <span className={`badge ${s.is_balanced ? 'badge-ok' : 'badge-danger'}`}>
                        {s.is_balanced ? '账实相符' : '不平衡'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          </div>
        </div>
      )}

      {subTab === 'ledger' && (
        <div>
          <div className="sheet-panel">
            <h3>库存异动</h3>
            <div className="form-row">
              <select
                value={adjDrugId}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setAdjDrugId(id);
                  const d = drugs.find((item) => item.id === id);
                  if (d?.batches.length) setAdjBatchId(d.batches[0].id);
                }}
              >
                {drugs.map((d) => (
                  <option key={d.id} value={d.id}>{d.generic_name}</option>
                ))}
              </select>
              <select value={adjBatchId} onChange={(e) => setAdjBatchId(Number(e.target.value))}>
                {(selectedAdjDrug?.batches || []).map((b) => (
                  <option key={b.id} value={b.id}>批号 {b.batch_no} (余:{b.quantity})</option>
                ))}
              </select>
              <select value={adjAction} onChange={(e) => setAdjAction(e.target.value as any)}>
                {['盘点', '调拨', '报损', '调换', '退药'].map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
              {adjAction === '调拨' && (
                <select value={adjTargetPhId} onChange={(e) => setAdjTargetPhId(Number(e.target.value))}>
                  {pharmacies.filter((p) => p.id !== pharmacyId).map((p) => (
                    <option key={p.id} value={p.id}>调往：{p.name}</option>
                  ))}
                </select>
              )}
              <input type="number" min={0} value={adjQty} onChange={(e) => setAdjQty(Number(e.target.value))} style={{ width: 80 }} />
              <input value={adjRemark} onChange={(e) => setAdjRemark(e.target.value)} placeholder="备注原因" />
              <button className="btn" onClick={handleStockAdjust}>提交异动</button>
            </div>
          </div>

          <div className="sheet-panel">
            <h3>药品入、出、存明细账与消耗查询（累计入库 {ledger.total_in} / 累计消耗 {ledger.total_out}）</h3>
            <div className="table-wrap"><table>
              <thead>
                <tr>
                  <th>时间</th>
                  <th>药品</th>
                  <th>批号</th>
                  <th>业务类型</th>
                  <th>数量变动</th>
                  <th>结存</th>
                  <th>关联单号</th>
                  <th>备注</th>
                </tr>
              </thead>
              <tbody>
                {ledger.records.map((r) => (
                  <tr key={r.id}>
                    <td>{r.created_at}</td>
                    <td>{r.generic_name}</td>
                    <td>{r.batch_no || '-'}</td>
                    <td><span className="badge badge-info">{r.tx_type}</span></td>
                    <td style={{ color: r.quantity_delta >= 0 ? '#166534' : '#dc2626', fontWeight: 600 }}>
                      {r.quantity_delta > 0 ? `+${r.quantity_delta}` : r.quantity_delta}
                    </td>
                    <td>{r.balance_after}</td>
                    <td>{r.related_order_no}</td>
                    <td>{r.remark}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          </div>
        </div>
      )}
    </div>
  );
};
