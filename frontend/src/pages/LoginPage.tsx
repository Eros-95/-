import React, { useState } from 'react';
import { apiRequest, setToken } from '../api/client';
import { UserInfo } from '../types/his';

interface Props {
  onLoginSuccess: (user: UserInfo) => void;
}

const DEMO_ACCOUNTS = [
  { label: '管理员 (admin)', u: 'admin', p: 'Admin@123' },
  { label: '医生 (doctor1)', u: 'doctor1', p: 'Doctor@123' },
  { label: '收费员 (cashier1)', u: 'cashier1', p: 'Cashier@123' },
  { label: '药师 (pharmacist1)', u: 'pharmacist1', p: 'Pharma@123' },
];

export const LoginPage: React.FC<Props> = ({ onLoginSuccess }) => {
  const [username, setUsername] = useState('pharmacist1');
  const [password, setPassword] = useState('Pharma@123');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = await apiRequest<{ access_token: string; user: UserInfo }>('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      });
      setToken(res.access_token);
      onLoginSuccess(res.user);
    } catch (err: any) {
      setError(err.message || '登录失败');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-shell">
      <section className="login-brand-pane">
        <div>
          <div className="login-brand-title">
            <div className="mini-seal">药房</div>
            <div>
              <h1>医院信息系统</h1>
              <p className="login-brand-sub">
                药品管理分系统 · 门诊药房管理与门诊闭环工作台
              </p>
            </div>
          </div>

          <div className="login-roles">
            <span className="role-chip"><b>admin</b> 系统与物价</span>
            <span className="role-chip"><b>doctor</b> 就诊与开方</span>
            <span className="role-chip"><b>cashier</b> 挂号与收费</span>
            <span className="role-chip"><b>pharmacist</b> 审方与发药</span>
          </div>
        </div>

        <div className="login-brand-art">
          <img src="/pharmacy-bg.jpg" alt="门诊药房配药台与本草线描插画" />
        </div>

        <blockquote className="login-citation">
          协助医院完成药库、门诊药房、住院药房、药品价格及会计核算管理，并支持处方合理用药审查、批次效期预警与全流程操作留痕。
        </blockquote>
      </section>

      <section className="login-form-pane">
        <div className="login-card">
          <div className="seal">认证</div>
          <h2>工作人员登录</h2>
          <p className="login-card-desc">请使用对应岗位账号进入工作台</p>

          {error && <div className="alert alert-error">{error}</div>}

          <form onSubmit={handleSubmit}>
            <div style={{ marginBottom: 12 }}>
              <label style={{ display: 'block', fontSize: 13, marginBottom: 4, fontWeight: 500 }}>账号</label>
              <input
                style={{ width: '100%' }}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="请输入用户名"
              />
            </div>
            <div style={{ marginBottom: 18 }}>
              <label style={{ display: 'block', fontSize: 13, marginBottom: 4, fontWeight: 500 }}>密码</label>
              <input
                style={{ width: '100%' }}
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="请输入密码"
              />
            </div>
            <button className="btn" style={{ width: '100%', padding: '10px' }} disabled={loading}>
              {loading ? '正在登录...' : '登录系统'}
            </button>
          </form>

          <div style={{ marginTop: 18, paddingTop: 14, borderTop: '1px solid var(--hairline)' }}>
            <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 8 }}>演示账号</div>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.u}
                  type="button"
                  className="btn btn-outline"
                  style={{ fontSize: 12, padding: '4px 9px' }}
                  onClick={() => {
                    setUsername(acc.u);
                    setPassword(acc.p);
                  }}
                >
                  {acc.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
};