import React, { useEffect, useState } from 'react';
import { apiRequest, getToken, setToken } from './api/client';
import { ClinicLoopPage } from './pages/ClinicLoopPage';
import { LoginPage } from './pages/LoginPage';
import { PharmacyPage } from './pages/PharmacyPage';
import { ReportsAndAuditPage } from './pages/ReportsAndAuditPage';
import { UserInfo } from './types/his';

export const App: React.FC = () => {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [activeTab, setActiveTab] = useState<'clinic' | 'pharmacy' | 'reports'>('pharmacy');

  useEffect(() => {
    const token = getToken();
    if (token) {
      apiRequest<UserInfo>('/api/auth/me')
        .then((u) => {
          setUser(u);
          if (u.role === 'doctor' || u.role === 'cashier') setActiveTab('clinic');
          else setActiveTab('pharmacy');
        })
        .catch(() => setToken(null));
    }
  }, []);

  if (!user) {
    return (
      <LoginPage
        onLoginSuccess={(u) => {
          setUser(u);
          setActiveTab(u.role === 'doctor' || u.role === 'cashier' ? 'clinic' : 'pharmacy');
        }}
      />
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar-rail">
        <div>
          <div className="brand-block">
            <div className="brand-title">医院信息系统</div>
            <div className="brand-sub">门诊药房管理</div>
          </div>

          <nav className="rail-nav" aria-label="主功能导航">
            <button
              className={`rail-btn ${activeTab === 'clinic' ? 'active' : ''}`}
              onClick={() => setActiveTab('clinic')}
            >
              门诊闭环
            </button>
            <button
              className={`rail-btn ${activeTab === 'pharmacy' ? 'active' : ''}`}
              onClick={() => setActiveTab('pharmacy')}
            >
              门诊药房
            </button>
            <button
              className={`rail-btn ${activeTab === 'reports' ? 'active' : ''}`}
              onClick={() => setActiveTab('reports')}
            >
              报表与审计
            </button>
          </nav>
        </div>

        <div className="rail-footer">
          <div className="user-pill">
            <div><strong>{user.full_name}</strong></div>
            <span className="user-role-tag">{user.role}</span>
          </div>
          <button
            className="btn-ghost-light"
            onClick={() => {
              setToken(null);
              setUser(null);
            }}
          >
            退出登录
          </button>
        </div>
      </aside>

      <main className="workspace-main" key={activeTab}>
        {activeTab === 'clinic' && <ClinicLoopPage user={user} />}
        {activeTab === 'pharmacy' && <PharmacyPage user={user} />}
        {activeTab === 'reports' && <ReportsAndAuditPage user={user} />}
      </main>
    </div>
  );
};

export default App;
