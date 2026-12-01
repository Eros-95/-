import React, { useEffect, useState } from 'react';
import { apiRequest } from '../api/client';
import { AIReviewResponse, Drug, Patient, Pharmacy, Prescription, Registration, Schedule, UserInfo } from '../types/his';

interface Props {
  user: UserInfo;
}

const DEFAULT_ROWS = 6;

export const ClinicLoopPage: React.FC<Props> = ({ user }) => {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [registrations, setRegistrations] = useState<Registration[]>([]);
  const [prescriptions, setPrescriptions] = useState<Prescription[]>([]);
  const [drugs, setDrugs] = useState<Drug[]>([]);
  const [pharmacies, setPharmacies] = useState<Pharmacy[]>([]);

  const [selectedPatientId, setSelectedPatientId] = useState<number>(0);
  const [selectedScheduleId, setSelectedScheduleId] = useState<number>(0);

  const [selectedRegId, setSelectedRegId] = useState<number>(0);
  const [selectedPharmacyId, setSelectedPharmacyId] = useState<number>(1);
  const [diagnosisName, setDiagnosisName] = useState('急性支气管炎');
  const [icd10Code, setIcd10Code] = useState('J20.9');
  const [rxDrugId, setRxDrugId] = useState<number>(1);
  const [rxQty, setRxQty] = useState<number>(2);
  const [aiResult, setAiResult] = useState<AIReviewResponse | null>(null);
  const [showAllRx, setShowAllRx] = useState(false);

  const [msg, setMsg] = useState<{ type: 'ok' | 'error'; text: string } | null>(null);

  const canRegister = user.role === 'admin' || user.role === 'cashier' || user.role === 'doctor';
  const canPrescribe = user.role === 'admin' || user.role === 'doctor';
  const canCharge = user.role === 'admin' || user.role === 'cashier';

  const loadAll = async () => {
    try {
      const [pList, sList, rList, rxList, dList, phList] = await Promise.all([
        apiRequest<Patient[]>('/api/clinic/patients'),
        apiRequest<Schedule[]>('/api/clinic/schedules'),
        apiRequest<Registration[]>('/api/clinic/registrations'),
        apiRequest<Prescription[]>('/api/clinic/prescriptions'),
        apiRequest<Drug[]>('/api/pharmacy/drugs?pharmacy_id=1'),
        apiRequest<Pharmacy[]>('/api/pharmacy/list'),
      ]);
      setPatients(pList);
      setSchedules(sList);
      setRegistrations(rList);
      setPrescriptions(rxList);
      setDrugs(dList);
      setPharmacies(phList);
      if (pList.length && !selectedPatientId) setSelectedPatientId(pList[0].id);
      if (sList.length && !selectedScheduleId) setSelectedScheduleId(sList[0].id);
      if (dList.length && !rxDrugId) setRxDrugId(dList[0].id);
      const waitingReg = rList.find((r) => r.status === '候诊');
      if (waitingReg) setSelectedRegId(waitingReg.id);
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleRegister = async () => {
    setMsg(null);
    const sched = schedules.find((s) => s.id === selectedScheduleId);
    if (!sched || !selectedPatientId) return;
    try {
      const res = await apiRequest<{ reg_no: string; queue_no: number }>('/api/clinic/registrations', {
        method: 'POST',
        body: JSON.stringify({
          patient_id: selectedPatientId,
          doctor_id: sched.doctor_id,
          schedule_id: sched.id,
        }),
      });
      setMsg({ type: 'ok', text: `挂号成功：${res.reg_no}，排队号 #${res.queue_no}` });
      await loadAll();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleAIReview = async () => {
    setMsg(null);
    const drug = drugs.find((d) => d.id === rxDrugId);
    if (!drug) return;
    try {
      const res = await apiRequest<AIReviewResponse>('/api/ai/prescription-review', {
        method: 'POST',
        body: JSON.stringify({
          diagnosis_name: diagnosisName,
          icd10_code: icd10Code,
          drug_names: [drug.generic_name],
        }),
      });
      setAiResult(res);
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleCreateRx = async () => {
    setMsg(null);
    if (!selectedRegId) {
      setMsg({ type: 'error', text: '请先选择候诊挂号单' });
      return;
    }
    try {
      const res = await apiRequest<{ rx_no: string; total_amount: number }>('/api/clinic/prescriptions', {
        method: 'POST',
        body: JSON.stringify({
          reg_order_id: selectedRegId,
          pharmacy_id: selectedPharmacyId,
          diagnosis_name: diagnosisName,
          icd10_code: icd10Code,
          items: [{ drug_id: rxDrugId, quantity: rxQty, dosage_note: '口服，每日3次' }],
        }),
      });
      setMsg({ type: 'ok', text: `开方划价成功：${res.rx_no}，后端计算总金额 ¥${res.total_amount.toFixed(2)}` });
      await loadAll();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleCharge = async (rxId: number) => {
    setMsg(null);
    try {
      const res = await apiRequest<{ charge_no: string; total_amount: number }>('/api/clinic/charges', {
        method: 'POST',
        body: JSON.stringify({ prescription_id: rxId, payment_method: '医保统筹' }),
      });
      setMsg({ type: 'ok', text: `收费成功：${res.charge_no}，实收 ¥${res.total_amount.toFixed(2)}` });
      await loadAll();
    } catch (err: any) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const visibleRx = showAllRx ? prescriptions : prescriptions.slice(0, DEFAULT_ROWS);

  return (
    <div className="page page-clinic">
      <header className="page-header">
        <h1 className="page-heading">首页</h1>
        <span className="seal" aria-hidden="true">门诊</span>
      </header>

      {msg && <div className={`alert ${msg.type === 'ok' ? 'alert-ok' : 'alert-error'}`}>{msg.text}</div>}

      <div className="grid-2">
        {canRegister && (
          <div className="sheet-panel">
            <h3>① 门诊挂号</h3>
            <div className="form-row">
              <select value={selectedPatientId} onChange={(e) => setSelectedPatientId(Number(e.target.value))}>
                {patients.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}（{p.id_card_masked}）
                  </option>
                ))}
              </select>
              <select value={selectedScheduleId} onChange={(e) => setSelectedScheduleId(Number(e.target.value))}>
                {schedules.slice(0, 12).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.department_name} - {s.doctor_name} ({s.schedule_date} {s.period}) 余号:{s.remaining_slots}
                  </option>
                ))}
              </select>
              <button className="btn" onClick={handleRegister}>
                确认挂号
              </button>
            </div>
          </div>
        )}

        {canPrescribe && (
          <div className="sheet-panel">
            <h3>② 医生开方</h3>
            <div className="form-row">
              <select value={selectedRegId} onChange={(e) => setSelectedRegId(Number(e.target.value))}>
                <option value={0}>-- 选择候诊挂号单 --</option>
                {registrations
                  .filter((r) => r.status === '候诊')
                  .map((r) => (
                    <option key={r.id} value={r.id}>
                      #{r.queue_no} {r.patient_name} ({r.reg_no})
                    </option>
                  ))}
              </select>
              <select value={selectedPharmacyId} onChange={(e) => setSelectedPharmacyId(Number(e.target.value))}>
                {pharmacies.map((ph) => (
                  <option key={ph.id} value={ph.id}>
                    取药：{ph.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-row">
              <input value={diagnosisName} onChange={(e) => setDiagnosisName(e.target.value)} placeholder="临床诊断" />
              <input value={icd10Code} onChange={(e) => setIcd10Code(e.target.value)} placeholder="ICD-10编码" style={{ width: 110 }} />
            </div>
            <div className="form-row">
              <select value={rxDrugId} onChange={(e) => setRxDrugId(Number(e.target.value))}>
                {drugs.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.generic_name} ({d.specification}) ¥{d.unit_price}
                  </option>
                ))}
              </select>
              <input
                type="number"
                min={1}
                value={rxQty}
                onChange={(e) => setRxQty(Number(e.target.value))}
                style={{ width: 70 }}
              />
              <button type="button" className="btn btn-outline" onClick={handleAIReview}>
                AI 合理性审查
              </button>
              <button type="button" className="btn btn-accent" onClick={handleCreateRx}>
                开具处方并划价
              </button>
            </div>

            {aiResult && (
              <div className="alert alert-ai" style={{ marginTop: 10, marginBottom: 0 }}>
                <div>
                  <strong>AI 审方提醒（{aiResult.risk_level}）</strong>
                </div>
                <ul style={{ margin: '6px 0', paddingLeft: 18 }}>
                  {aiResult.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
                <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--alert-vermilion)' }}>{aiResult.disclaimer}</div>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="sheet-panel">
        <h3>处方与收费台</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>处方号</th>
                <th>患者</th>
                <th>诊断 (ICD-10)</th>
                <th>取药药房</th>
                <th>药品明细（厂家 / 批号 / 有效期）</th>
                <th>划价金额</th>
                <th>状态</th>
                {canCharge && <th>操作</th>}
              </tr>
            </thead>
            <tbody>
              {visibleRx.map((pr) => (
                <tr key={pr.id}>
                  <td className="mono">{pr.rx_no}</td>
                  <td>{pr.patient_name}</td>
                  <td>
                    {pr.diagnosis_name} <span className="badge badge-info mono">{pr.icd10_code || '-'}</span>
                  </td>
                  <td>{pr.pharmacy_name}</td>
                  <td>
                    {pr.items.map((it) => (
                      <div key={it.id} style={{ fontSize: 12 }}>
                        <strong>{it.generic_name}</strong> × {it.quantity}
                        <span style={{ color: 'var(--text-muted)' }}>
                          {' '}· {it.manufacturer || '-'} · 批号:{it.batch_no || '-'} · 效期:{it.expiry_date || '-'}
                        </span>
                      </div>
                    ))}
                  </td>
                  <td className="num-col">¥{pr.total_amount.toFixed(2)}</td>
                  <td>
                    <span
                      className={`badge ${
                        pr.status === '已发药'
                          ? 'badge-ok'
                          : pr.status === '待收费'
                          ? 'badge-warn'
                          : 'badge-info'
                      }`}
                    >
                      {pr.status}
                    </span>
                  </td>
                  {canCharge && (
                    <td>
                      {pr.status === '待收费' && (
                        <button className="btn" onClick={() => handleCharge(pr.id)}>
                          确认收费
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {prescriptions.length > DEFAULT_ROWS && (
          <div className="table-more-bar">
            <button type="button" className="btn btn-outline" onClick={() => setShowAllRx(!showAllRx)}>
              {showAllRx ? '收起部分处方' : `查看更多（共 ${prescriptions.length} 条）`}
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
