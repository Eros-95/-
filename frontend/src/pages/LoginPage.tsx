import React, { useState } from 'react';
import { apiRequest, setToken } from '../api/client';
import { UserInfo } from '../types/his';

interface Props {
  onLoginSuccess: (user: UserInfo) => void;
}

const DEMO_ACCOUNTS = [
  { label: '管理员', u: 'admin', p: 'Admin@123' },
  { label: '医生', u: 'doctor1', p: 'Doctor@123' },
  { label: '收费员', u: 'cashier1', p: 'Cashier@123' },
  { label: '药师', u: 'pharmacist1', p: 'Pharma@123' },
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
          <h2 style={{ marginBottom: 16 }}>工作人员登录</h2>

          {error && <div className="alert alert-error">{error}</div>}

          <div className="demo-role-grid">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.u}
                type="button"
                className={`demo-role-btn ${username === acc.u ? 'active' : ''}`}
                onClick={() => {
                  setUsername(acc.u);
                  setPassword(acc.p);
                }}
              >
                {acc.label}
              </button>
            ))}
          </div>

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
        </div>
      </section>
    </div>
  );
};