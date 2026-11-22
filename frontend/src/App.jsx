import { useCallback, useEffect, useState } from 'react';
import { LogOut, Shield, TrendingUp, User } from 'lucide-react';
import AdvisorChatBot from './components/AdvisorChatBot';
import AdminDashboard from './pages/AdminDashboard';
import LoginPage from './pages/LoginPage';
import TraderDashboard from './pages/TraderDashboard';
import { federatedApi } from './services/api';

export default function App() {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem('fedplus_user');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [dashboardData, setDashboardData] = useState(null);
  const [loading, setLoading] = useState(false);

  const handleLogout = useCallback(() => {
    localStorage.removeItem('fedplus_token');
    localStorage.removeItem('fedplus_user');
    setUser(null);
    setDashboardData(null);
  }, []);

  const fetchDashboard = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await federatedApi.getDashboard();
      setDashboardData(data);
    } catch (err) {
      if (err?.response?.status === 401) {
        handleLogout();
      }
    } finally {
      setLoading(false);
    }
  }, [handleLogout]);

  useEffect(() => {
    if (user) {
      fetchDashboard();
    }
  }, [user, fetchDashboard]);

  if (!user) {
    return <LoginPage onLoginSuccess={setUser} />;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Shared Top Header */}
      <header className="border-b border-slate-800 bg-slate-900/70 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600/20 text-indigo-400 ring-1 ring-indigo-500/40">
              <TrendingUp className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold text-white">
                Fed+ Portfolio Management (Federated RL)
              </h1>
              <p className="text-xs text-slate-400">
                Cloud Computing Dashboard • S&amp;P 500 Asset Allocation
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ${
                user.role === 'admin'
                  ? 'bg-indigo-500/15 text-indigo-300 ring-indigo-500/40'
                  : 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/40'
              }`}
            >
              {user.role === 'admin' ? <Shield className="h-3.5 w-3.5" /> : <User className="h-3.5 w-3.5" />}
              {user.display_name}
            </span>

            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-rose-500/50 hover:bg-rose-500/10 hover:text-rose-300"
            >
              <LogOut className="h-3.5 w-3.5" />
              Đăng xuất
            </button>
          </div>
        </div>
      </header>

      {/* Role-based Dashboard */}
      {!dashboardData || loading ? (
        <div className="flex h-64 items-center justify-center text-sm text-slate-400">
          Đang tải dữ liệu hệ thống từ Backend...
        </div>
      ) : user.role === 'admin' ? (
        <AdminDashboard data={dashboardData} onRefresh={fetchDashboard} />
      ) : (
        <TraderDashboard user={user} data={dashboardData} onRefresh={fetchDashboard} />
      )}

      <AdvisorChatBot />
    </div>
  );
}
