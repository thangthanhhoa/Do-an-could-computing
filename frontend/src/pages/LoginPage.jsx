import { useState } from 'react';
import { Lock, Shield, TrendingUp, User } from 'lucide-react';
import { authApi } from '../services/api';

export default function LoginPage({ onLoginSuccess }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const { data } = await authApi.login(username, password);
      localStorage.setItem('fedplus_token', data.token);
      localStorage.setItem('fedplus_user', JSON.stringify(data.user));
      onLoginSuccess(data.user);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          'Không kết nối được Backend (cổng 8000). Hãy kiểm tra uvicorn đang chạy.'
      );
    } finally {
      setLoading(false);
    }
  };

  const quickFill = (u, p) => {
    setUsername(u);
    setPassword(p);
    setError('');
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4 text-slate-100">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/80 p-8 shadow-2xl backdrop-blur">
        {/* Logo & Title */}
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-600/20 text-indigo-400 ring-1 ring-indigo-500/40">
            <TrendingUp className="h-6 w-6" />
          </div>
          <h1 className="text-xl font-bold text-white">
            Fed+ Portfolio Management
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            Hệ thống Quản lý Danh mục Đầu tư Liên hợp (Cloud Computing)
          </p>
        </div>

        {/* Quick Demo Role Buttons */}
        <div className="mb-5">
          <p className="mb-2 text-xs font-medium text-slate-400">
            Chọn nhanh tài khoản Demo (2 quyền):
          </p>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => quickFill('admin', 'admin123')}
              className="flex items-center justify-center gap-2 rounded-xl border border-indigo-500/40 bg-indigo-600/15 px-3 py-2 text-xs font-semibold text-indigo-300 transition hover:bg-indigo-600/30"
            >
              <Shield className="h-4 w-4" />
              Admin (Server)
            </button>
            <button
              type="button"
              onClick={() => quickFill('trader', '123456')}
              className="flex items-center justify-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-600/15 px-3 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-600/30"
            >
              <User className="h-4 w-4" />
              Trader 1 (Tech)
            </button>
            <button
              type="button"
              onClick={() => quickFill('trader2', '123456')}
              className="flex items-center justify-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-600/10 px-3 py-2 text-xs font-medium text-emerald-200 transition hover:bg-emerald-600/25"
            >
              <User className="h-3.5 w-3.5" />
              Trader 2 (Finance)
            </button>
            <button
              type="button"
              onClick={() => quickFill('trader3', '123456')}
              className="flex items-center justify-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-600/10 px-3 py-2 text-xs font-medium text-emerald-200 transition hover:bg-emerald-600/25"
            >
              <User className="h-3.5 w-3.5" />
              Trader 3 (Energy)
            </button>
          </div>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Tên đăng nhập
            </label>
            <div className="relative">
              <User className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="admin hoặc trader"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2.5 pr-3 pl-9 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Mật khẩu
            </label>
            <div className="relative">
              <Lock className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Nhập mật khẩu"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 py-2.5 pr-3 pl-9 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          {error && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-gradient-to-r from-indigo-600 to-purple-600 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-950/50 transition hover:from-indigo-500 hover:to-purple-500 disabled:opacity-60"
          >
            {loading ? 'Đang đăng nhập...' : 'Đăng nhập hệ thống'}
          </button>
        </form>

        <div className="mt-5 border-t border-slate-800 pt-4 text-center text-[11px] text-slate-500">
          Admin: <code className="text-slate-300">admin / admin123</code> • Trader:{' '}
          <code className="text-slate-300">trader / 123456</code>
        </div>
      </div>
    </div>
  );
}
