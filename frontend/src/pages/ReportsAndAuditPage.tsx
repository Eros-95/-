import React, { useEffect, useState } from 'react';
import { API_BASE, apiRequest, getToken } from '../api/client';
import { UserInfo } from '../types/his';

interface Props {
  user: UserInfo;
}

const DEFAULT_ROWS = 6;

export const ReportsAndAuditPage: React.FC<Props> = ({ user }) => {
  const [summary, setSummary] = useState<any>(null);
  const [logs, setLogs] = useState<any[]>([]);
  const [actionFilter, setActionFilter] = useState('');
  const [showAllLogs, setShowAllLogs] = useState(false);
  const [error, setError] = useState('');

  const canExport = user.role === 'admin' || user.role === 'pharmacist' || user.role === 'cashier';
  const canViewLogs = user.role === 'admin' || user.role === 'pharmacist';

  const loadData = async () => {
    setError('');
    try {
      const s = await apiRequest<any>('/api/reports/summary');
      setSummary(s);
      if (canViewLogs) {
        const q = actionFilter ? `?action=${encodeURIComponent(actionFilter)}` : '';
        const l = await apiRequest<any[]>(`/api/audit-logs${q}`);
        setLogs(l);
      }
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleExportCsv = () => {
    const token = getToken();
    fetch(`${API_BASE}/api/reports/export-csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((res) => res.blob())
      .then((blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `pharmacy_report_${new Date().toISOString().slice(0, 10)}.csv`;
        a.click();
        URL.revokeObjectURL(url);
      });
  };

  const visibleLogs = showAllLogs ? logs : logs.slice(0, DEFAULT_ROWS);

  return (
    <div className="page page-reports">
      <header className="page-header">
        <h1 className="page-heading">报表与审计</h1>
        <span className="seal" aria-hidden="true">审计</span>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      {summary && (
        <>
          <div className="kpi-strip">
            <div className="kpi-cell">
              <div className="kpi-label">今日挂号量</div>
              <div className="kpi-val">{summary.registration_count}</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-label">今日收费金额汇总</div>
              <div className="kpi-val">¥{summary.charge_amount.toFixed(2)}</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-label">今日日处方量</div>
              <div className="kpi-val">{summary.prescription_count}</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-label">今日已发药处方</div>
              <div className="kpi-val">{summary.dispensed_count}</div>
            </div>
          </div>

          <div className="sheet-panel">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <h3 style={{ borderBottom: 'none', margin: 0, paddingBottom: 0 }}>各类别处方量统计</h3>
              {canExport && (
                <button className="btn btn-outline" onClick={handleExportCsv}>
                  导出统计报表 CSV
                </button>
              )}
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>药品类别</th>
                    <th>处方数量</th>
                    <th>药品数量合计</th>
                    <th>金额合计 (元)</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.category_breakdown.map((c: any) => (
                    <tr key={c.drug_category}>
                      <td>{c.drug_category}</td>
                      <td className="num-col">{c.rx_count}</td>
                      <td className="num-col">{c.item_qty}</td>
                      <td className="num-col">¥{Number(c.total_amount).toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {canViewLogs && (
        <div className="sheet-panel">
          <h3>操作审计日志</h3>
          <div className="form-row">
            <input
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              placeholder="按动作过滤，如：发药、改价"
            />
            <button className="btn" onClick={loadData}>
              查询日志
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>时间</th>
                  <th>操作人</th>
                  <th>角色</th>
                  <th>动作</th>
                  <th>对象</th>
                  <th>详情</th>
                </tr>
              </thead>
              <tbody>
                {visibleLogs.map((l) => (
                  <tr key={l.id}>
                    <td className="mono">{l.created_at}</td>
                    <td>{l.username}</td>
                    <td className="mono">{l.role}</td>
                    <td>
                      <span className="badge badge-info">{l.action}</span>
                    </td>
                    <td className="mono">
                      {l.target_type} #{l.target_id}
                    </td>
                    <td style={{ maxWidth: 420 }}>{l.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {logs.length > DEFAULT_ROWS && (
            <div className="table-more-bar">
              <button type="button" className="btn btn-outline" onClick={() => setShowAllLogs(!showAllLogs)}>
                {showAllLogs ? '收起' : `查看更多（共 ${logs.length} 条）`}
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
