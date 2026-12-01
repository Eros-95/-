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

  const getDefaultTab = (u: UserInfo): 'clinic' | 'pharmacy' | 'reports' => {
    if (u.role === 'doctor' || u.role === 'cashier') return 'clinic';
    return 'pharmacy';
  };

  useEffect(() => {
    const token = getToken();
    if (token) {
      apiRequest<UserInfo>('/api/auth/me')
        .then((u) => {
          setUser(u);
          setActiveTab(getDefaultTab(u));
        })
        .catch(() => setToken(null));
    }
  }, []);

  if (!user) {
    return (
      <LoginPage
        onLoginSuccess={(u) => {
          setUser(u);
          setActiveTab(getDefaultTab(u));
        }}
      />
    );
  }

  // 按角色隐藏无权限的左侧一级导航
  const canViewClinic = user.role === 'admin' || user.role === 'doctor' || user.role === 'cashier';
  const canViewPharmacy = true; // 4种角色在药房内各自只看有权限的子页签
  const canViewReports = true;

  return (
    <div className="app-shell">
      <aside className="sidebar-rail">
        <div>
          <div className="brand-block">
            <div className="brand-row">
              <div className="mini-seal">药房</div>
              <div>
                <div className="brand-title">医院信息系统</div>
                <div className="brand-sub">门诊药房管理</div>
              </div>
            </div>
          </div>

          <nav className="rail-nav" aria-label="主功能导航">
            {canViewClinic && (
              <button
                className={`rail-btn ${activeTab === 'clinic' ? 'active' : ''}`}
                onClick={() => setActiveTab('clinic')}
              >
                首页
              </button>
            )}
            {canViewPharmacy && (
              <button
                className={`rail-btn ${activeTab === 'pharmacy' ? 'active' : ''}`}
                onClick={() => setActiveTab('pharmacy')}
              >
                门诊药房
              </button>
            )}
            {canViewReports && (
              <button
                className={`rail-btn ${activeTab === 'reports' ? 'active' : ''}`}
                onClick={() => setActiveTab('reports')}
              >
                报表与审计
              </button>
            )}
          </nav>
        </div>

        <div className="rail-footer">
          <div className="user-pill">
            <div><strong>{user.full_name.replace(/[（(][^）)]*[）)]/g, '').trim()}</strong></div>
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
        {activeTab === 'clinic' && canViewClinic && <ClinicLoopPage user={user} />}
        {activeTab === 'pharmacy' && canViewPharmacy && <PharmacyPage user={user} />}
        {activeTab === 'reports' && canViewReports && <ReportsAndAuditPage user={user} />}
      </main>
    </div>
  );
};

export default App;
