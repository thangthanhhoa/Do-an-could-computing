import { useEffect, useState } from 'react';
import {
  Activity,
  Check,
  CloudDownload,
  Cpu,
  Database,
  Edit3,
  Play,
  Plus,
  Save,
  Server,
  Settings,
  ShieldCheck,
  Sliders,
  Trash2,
  TrendingUp,
  X,
} from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import api, { federatedApi } from '../services/api';

export default function AdminDashboard({ data, onRefresh }) {
  const [syncing, setSyncing] = useState(false);
  const handleSyncNow = async () => {
    setSyncing(true);
    try {
      const token = localStorage.getItem("fedplus_token");
      const res = await fetch("/api/etl/trigger?rounds=10", {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      window.location.reload();
    } catch (err) {
      alert("Không thể đồng bộ dữ liệu: " + err.message);
    } finally {
      setSyncing(false);
    }
  };

  const [isTraining, setIsTraining] = useState(false);
  const [algorithm, setAlgorithm] = useState(data.algorithm || 'Fed+');
  const [mu, setMu] = useState(data.mu_regularization ?? 0.05);
  const [editingNodeId, setEditingNodeId] = useState(null);
  const [nodeForm, setNodeForm] = useState({ sector: '', balance: 0, status: 'Online', loss: 0 });
  const [showAddForm, setShowAddForm] = useState(false);
  const [newNodeForm, setNewNodeForm] = useState({
    id: '',
    username: '',
    password: '123456',
    sector: '',
    balance: 10000,
    status: 'Online',
    loss: 0.055,
  });
  const [allocForm, setAllocForm] = useState(data.allocation || {});
  const [fullTraining, setFullTraining] = useState(false);
  const [autoEtlRunning, setAutoEtlRunning] = useState(false);
  const [etlStatus, setEtlStatus] = useState(null);
  const [trainRounds, setTrainRounds] = useState(10);
  const [toast, setToast] = useState({ text: '', type: 'success' });

  useEffect(() => {
    setAllocForm(data.allocation || {});
  }, [data.allocation]);

 const fetchEtlStatus = async () => {
    try {
      const res = await federatedApi.getEtlStatus();
      const nextData = res.data;
      setEtlStatus((prev) => {
        const wasRunning = prev?.etl?.status === 'running';
        const isNowDone = nextData?.etl?.status && nextData.etl.status !== 'running';
        if (wasRunning && isNowDone && typeof onRefresh === 'function') {
          onRefresh();
        }
        return nextData;
      });
    } catch {
      // Bỏ qua nếu backend chưa phản hồi status
    }
  };

  useEffect(() => {
    fetchEtlStatus();
    const timer = setInterval(fetchEtlStatus, 5000);
    return () => clearInterval(timer);
  }, []);

  const handleAutoEtl = async () => {
    setAutoEtlRunning(true);
    try {
      const res = await federatedApi.triggerAutoEtl(Number(trainRounds) || 10);
      await onRefresh();
      await fetchEtlStatus();
      showToast(res.data?.message || 'Đã đồng bộ dữ liệu S&P 500 lên Azure và huấn luyện Fed+!');
    } catch (err) {
      showToast(
        err?.response?.data?.detail || err?.message || 'Lỗi khi chạy Auto ETL & Train',
        'error'
      );
    } finally {
      setAutoEtlRunning(false);
    }
  };

  const handleFullTrain = async () => {
    setFullTraining(true);
    try {
      const res = await federatedApi.runFullTrain(Number(trainRounds), 4);
      await onRefresh();
      await fetchEtlStatus();
      showToast(res.data.message);
    } catch (err) {
      showToast(err?.response?.data?.detail || err?.message || 'Lỗi khi huấn luyện mô hình', 'error');
    } finally {
      setFullTraining(false);
    }
  };

  const showToast = (msg, type = 'success') => {
    setToast({ text: msg, type });
    setTimeout(() => setToast({ text: '', type: 'success' }), type === 'error' ? 8000 : 4000);
  };

  const handleRunRound = async () => {
    setIsTraining(true);
    try {
      const res = await federatedApi.triggerRound();
      await onRefresh();
      showToast(res.data.message);
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Lỗi khi chạy Federated Round');
    } finally {
      setIsTraining(false);
    }
  };

  const handleSaveConfig = async () => {
    try {
      await federatedApi.updateConfig(algorithm, Number(mu));
      await onRefresh();
      showToast(`Đã cập nhật thuật toán ${algorithm} (μ = ${mu})`);
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Lỗi cập nhật cấu hình');
    }
  };

  const startEditNode = (node) => {
    setEditingNodeId(node.id);
    setNodeForm({
      sector: node.sector,
      balance: node.balance,
      status: node.status,
      loss: node.loss,
    });
  };

  const handleSaveNode = async (nodeId) => {
    try {
      await federatedApi.updateNode(nodeId, {
        sector: nodeForm.sector,
        balance: Number(nodeForm.balance),
        status: nodeForm.status,
        loss: Number(nodeForm.loss),
      });
      setEditingNodeId(null);
      await onRefresh();
      showToast(`Đã lưu dữ liệu mới cho ${nodeId}`);
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Lỗi cập nhật dữ liệu Trader');
    }
  };

  const handleCreateNode = async (e) => {
    e.preventDefault();
    try {
      const res = await federatedApi.createNode({
        id: newNodeForm.id.trim() || null,
        username: newNodeForm.username.trim() || null,
        password: newNodeForm.password.trim() || '123456',
        sector: newNodeForm.sector,
        balance: Number(newNodeForm.balance),
        status: newNodeForm.status,
        loss: Number(newNodeForm.loss),
      });
      setNewNodeForm({
        id: '',
        username: '',
        password: '123456',
        sector: '',
        balance: 10000,
        status: 'Online',
        loss: 0.055,
      });
      setShowAddForm(false);
      await onRefresh();
      showToast(res.data.message);
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Lỗi khi thêm Trader Node');
    }
  };

  const handleDeleteNode = async (nodeId) => {
    try {
      const res = await federatedApi.deleteNode(nodeId);
      await onRefresh();
      showToast(res.data.message);
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Không thể xóa Node');
    }
  };

  const handleSaveAllocation = async () => {
    try {
      const payload = {};
      for (const [k, v] of Object.entries(allocForm)) {
        payload[k] = Number(v);
      }
      await federatedApi.updateAllocation(payload);
      await onRefresh();
      showToast('Đã cập nhật tỷ trọng danh mục thành công!');
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Tổng tỷ trọng phải bằng 100%');
    }
  };

  const totalAlloc = Object.values(allocForm).reduce((acc, v) => acc + Number(v || 0), 0);
  const onlineCount = data.nodes.filter((n) => n.status === 'Online').length;

  return (
    <main className="mx-auto max-w-7xl space-y-6 px-6 py-8">
      {toast.text && (
        <div
          className={`rounded-xl border px-4 py-2.5 text-sm ${
            toast.type === 'error'
              ? 'border-rose-500/40 bg-rose-500/15 text-rose-300'
              : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
          }`}
        >
          {toast.text}
        </div>
      )}

{/* Automated Cloud ETL Status Banner */}
      <section className="rounded-2xl border border-cyan-500/30 bg-slate-900/80 p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex h-9 w-9 items-center justify-center rounded-xl bg-cyan-500/15 text-cyan-400">
              <Database className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-white">
                Nguồn dữ liệu tự động (yfinance → Azure Storage)
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                {data.dataset_info
                  ? `${data.dataset_info.rows} phiên (${data.dataset_info.start_date} – ${data.dataset_info.end_date}, giờ sàn Mỹ EST) • ${data.dataset_info.tickers.join(', ')}`
                  : data.has_real_data
                    ? 'Đã đồng bộ kết quả huấn luyện'
                    : 'Đang chờ đồng bộ dữ liệu S&P 500...'}
              </p>
              <p className="mt-1 text-[11px] text-slate-400">
                Lịch tự động: <span className="text-cyan-300">00:05 hằng ngày (UTC+7)</span>
                {' • '}
                Cập nhật hệ thống gần nhất:{' '}
                <span className="text-emerald-400">
                  {etlStatus?.etl?.last_run || data.trained_at || 'Chưa chạy'} (UTC+7)
                </span>
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={handleSyncNow}
              disabled={syncing}
              className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/40 bg-cyan-500/20 px-3.5 py-1 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/30 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <CloudDownload className={`h-3.5 w-3.5 ${syncing ? "animate-bounce" : ""}`} />
              {syncing ? "Đang đồng bộ..." : "Đồng bộ ngay"}
            </button>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              Tự động đồng bộ
            </span>
          </div>
        </div>
      </section>
      {/* Admin Control Bar */}
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-indigo-500/30 bg-indigo-950/20 p-5">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-indigo-300">
            <Settings className="h-4 w-4" />
            Cấu hình
          </div>

          <select
            value={algorithm}
            onChange={(e) => setAlgorithm(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
          >
            <option value="Fed+">Fed+</option>
            <option value="FedAvg">FedAvg</option>
          </select>

          <label className="flex items-center gap-2 text-xs text-slate-300">
            <span>Hệ số μ</span>
            <input
              type="number"
              step="0.01"
              min="0"
              max="1"
              value={mu}
              onChange={(e) => setMu(e.target.value)}
              className="w-20 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
            />
          </label>

          <button
            type="button"
            onClick={handleSaveConfig}
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/50 bg-indigo-600/20 px-3 py-1.5 text-xs font-semibold text-indigo-200 transition hover:bg-indigo-600/40"
          >
            <Save className="h-3.5 w-3.5" />
            Lưu
          </button>
        </div>

        <button
          type="button"
          onClick={handleRunRound}
          disabled={isTraining}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-60"
        >
          <Play className="h-4 w-4" />
          {isTraining ? 'Đang chạy...' : `Chạy vòng ${data.current_round}`}
        </button>
      </section>

      {/* KPI Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          title="Lợi nhuận năm"
          value={`+${data.metrics.fed_plus.annual_return}%`}
          subtext={`S&P 500: +${data.metrics.sp500_bh.annual_return}%`}
          icon={<TrendingUp className="h-5 w-5 text-emerald-400" />}
        />
        <KpiCard
          title="Chỉ số Sharpe"
          value={data.metrics.fed_plus.sharpe_ratio}
          subtext={`FedAvg: ${data.metrics.fed_avg.sharpe_ratio}`}
          icon={<Activity className="h-5 w-5 text-indigo-400" />}
        />
        <KpiCard
          title="Sụt giảm tối đa"
          value={`${data.metrics.fed_plus.max_drawdown}%`}
          subtext={`S&P 500: ${data.metrics.sp500_bh.max_drawdown}%`}
          icon={<ShieldCheck className="h-5 w-5 text-cyan-400" />}
        />
        <KpiCard
          title="Nút hoạt động"
          value={`${onlineCount}/${data.nodes.length}`}
          subtext={`Vòng ${data.current_round}/${data.total_rounds}`}
          icon={<Server className="h-5 w-5 text-amber-400" />}
        />
      </section>

      {/* Editable Trader Nodes Table */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Cpu className="h-5 w-5 text-indigo-400" />
            <h2 className="text-base font-semibold text-white">
              Danh sách nút
            </h2>
          </div>

          <button
            type="button"
            onClick={() => setShowAddForm((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500"
          >
            <Plus className="h-4 w-4" />
            {showAddForm ? 'Đóng' : 'Thêm nút'}
          </button>
        </div>

        {showAddForm && (
          <form
            onSubmit={handleCreateNode}
            className="mb-5 grid grid-cols-1 gap-3 rounded-xl border border-emerald-500/30 bg-slate-950/70 p-4 sm:grid-cols-2 lg:grid-cols-7"
          >
            <input
              type="text"
              value={newNodeForm.username}
              onChange={(e) => setNewNodeForm({ ...newNodeForm, username: e.target.value })}
              placeholder="Tài khoản"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
            <input
              type="text"
              value={newNodeForm.password}
              onChange={(e) => setNewNodeForm({ ...newNodeForm, password: e.target.value })}
              placeholder="Mật khẩu"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
            <input
              type="text"
              required
              value={newNodeForm.sector}
              onChange={(e) => setNewNodeForm({ ...newNodeForm, sector: e.target.value })}
              placeholder="Nhóm ngành"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none lg:col-span-2"
            />
            <input
              type="number"
              min="0"
              required
              value={newNodeForm.balance}
              onChange={(e) => setNewNodeForm({ ...newNodeForm, balance: e.target.value })}
              placeholder="Số dư"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
            />
            <select
              value={newNodeForm.status}
              onChange={(e) => setNewNodeForm({ ...newNodeForm, status: e.target.value })}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
            >
              <option value="Online">Hoạt động</option>
              <option value="Offline">Ngoại tuyến</option>
            </select>
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500"
            >
              <Check className="h-4 w-4" /> Tạo
            </button>
          </form>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <th className="pb-3 pr-4">Tài khoản</th>
                <th className="pb-3 pr-4">Nhóm ngành</th>
                <th className="pb-3 pr-4">Số dư</th>
                <th className="pb-3 pr-4">Trạng thái</th>
                <th className="pb-3 pr-4">Độ lệch</th>
                <th className="pb-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.nodes.map((node) => {
                const isEditing = editingNodeId === node.id;
                return (
                  <tr key={node.id} className="hover:bg-slate-800/30">
                    <td className="py-3 pr-4">
                      <div className="font-mono text-indigo-300">{node.id}</div>
                      <div className="text-[11px] text-slate-400">{node.owner}</div>
                    </td>
                    <td className="py-3 pr-4">
                      {isEditing ? (
                        <input
                          type="text"
                          value={nodeForm.sector}
                          onChange={(e) => setNodeForm({ ...nodeForm, sector: e.target.value })}
                          className="w-full rounded-lg border border-slate-600 bg-slate-950 px-2.5 py-1 text-xs text-white"
                        />
                      ) : (
                        <span className="text-slate-300">{node.sector}</span>
                      )}
                    </td>
                    <td className="py-3 pr-4 font-mono">
                      {isEditing ? (
                        <input
                          type="number"
                          value={nodeForm.balance}
                          onChange={(e) => setNodeForm({ ...nodeForm, balance: e.target.value })}
                          className="w-28 rounded-lg border border-slate-600 bg-slate-950 px-2.5 py-1 text-xs text-white"
                        />
                      ) : (
                        <span className="text-emerald-400">${Number(node.balance).toLocaleString()}</span>
                      )}
                    </td>
                    <td className="py-3 pr-4">
                      {isEditing ? (
                        <select
                          value={nodeForm.status}
                          onChange={(e) => setNodeForm({ ...nodeForm, status: e.target.value })}
                          className="rounded-lg border border-slate-600 bg-slate-950 px-2 py-1 text-xs text-white"
                        >
                          <option value="Online">Hoạt động</option>
                          <option value="Offline">Ngoại tuyến</option>
                        </select>
                      ) : (
                        <span
                          className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                            node.status === 'Online'
                              ? 'bg-emerald-500/10 text-emerald-400'
                              : 'bg-rose-500/10 text-rose-400'
                          }`}
                        >
                          {node.status === 'Online' ? 'Hoạt động' : 'Ngoại tuyến'}
                        </span>
                      )}
                    </td>
                    <td className="py-3 pr-4 font-mono">
                      {isEditing ? (
                        <input
                          type="number"
                          step="0.001"
                          value={nodeForm.loss}
                          onChange={(e) => setNodeForm({ ...nodeForm, loss: e.target.value })}
                          className="w-20 rounded-lg border border-slate-600 bg-slate-950 px-2 py-1 text-xs text-white"
                        />
                      ) : (
                        <span className="text-slate-300">{node.loss}</span>
                      )}
                    </td>
                    <td className="py-3 text-right">
                      {isEditing ? (
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleSaveNode(node.id)}
                            className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-500"
                          >
                            <Check className="h-3.5 w-3.5" /> Lưu
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingNodeId(null)}
                            className="inline-flex items-center rounded-lg bg-slate-700 p-1 text-slate-300 hover:bg-slate-600"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ) : (
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => startEditNode(node)}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 transition hover:border-indigo-500 hover:text-indigo-300"
                          >
                            <Edit3 className="h-3.5 w-3.5" /> Sửa
                          </button>
                          <button
                            type="button"
                            disabled={data.nodes.length <= 1}
                            onClick={() => handleDeleteNode(node.id)}
                            className="inline-flex items-center rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-400 transition hover:border-rose-500/60 hover:bg-rose-500/10 hover:text-rose-400 disabled:opacity-40"
                            title="Xóa Node"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
      
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Equity Curve */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 lg:col-span-2">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">
                Tăng trưởng tài sản
              </h2>
              <p className="text-xs text-slate-400">
                {data.test_period || 'S&P 500'} (phiên NYSE/NASDAQ - EST) • Vốn khởi điểm $10,000
              </p>
            </div>
            {data.trained_at && (
              <span className="rounded-full bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-400 ring-1 ring-emerald-500/30">
                Huấn luyện: {data.trained_at} (UTC+7)
              </span>
            )}
          </div>
          <div className="h-72 w-full">
            {data.equity_curve && data.equity_curve.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.equity_curve}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="month" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={12} domain={['auto', 'auto']} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '0.5rem',
                    }}
                  />
                  <Legend />
                  <Line type="monotone" dataKey="centralized" name="Tập trung" stroke="#10b981" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="fedPlus" name="Fed+" stroke="#6366f1" strokeWidth={3} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="fedAvg" name="FedAvg" stroke="#22d3ee" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="localOnly" name="Cục bộ" stroke="#94a3b8" strokeWidth={1.8} dot={false} />
                  <Line type="monotone" dataKey="sp500" name="S&P 500" stroke="#f59e0b" strokeWidth={2} strokeDasharray="5 5" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-800 text-xs text-slate-500">
                Chưa có dữ liệu biểu đồ
              </div>
            )}
          </div>
        </section>

        {/* Portfolio Allocation Editor */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sliders className="h-4 w-4 text-indigo-400" />
              <h2 className="text-base font-semibold text-white">
                Phân bổ vốn
              </h2>
            </div>
            <span
              className={`text-xs font-semibold ${
                Math.abs(totalAlloc - 100) <= 0.5 ? 'text-emerald-400' : 'text-rose-400'
              }`}
            >
              Tổng: {totalAlloc}%
            </span>
          </div>

          {Object.keys(allocForm).length > 0 ? (
            <>
              <div className="space-y-3">
                {Object.entries(allocForm).map(([ticker, pct]) => (
                  <div key={ticker} className="flex items-center justify-between gap-3">
                    <span className="w-14 font-mono text-xs font-semibold text-slate-200">{ticker}</span>
                    <input
                      type="range"
                      min="0"
                      max="100"
                      value={pct}
                      onChange={(e) => setAllocForm({ ...allocForm, [ticker]: Number(e.target.value) })}
                      className="flex-1 accent-indigo-500"
                    />
                    <input
                      type="number"
                      min="0"
                      max="100"
                      value={pct}
                      onChange={(e) => setAllocForm({ ...allocForm, [ticker]: Number(e.target.value) })}
                      className="w-14 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-right font-mono text-xs text-white"
                    />
                  </div>
                ))}
              </div>

              <button
                type="button"
                onClick={handleSaveAllocation}
                className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500"
              >
                <Save className="h-4 w-4" />
                Lưu tỷ trọng
              </button>
            </>
          ) : (
            <div className="flex h-48 items-center justify-center rounded-xl border border-dashed border-slate-800 p-4 text-center text-xs text-slate-500">
              Chưa có dữ liệu phân bổ
            </div>
          )}
        </section>
      </div>

      {/* Benchmark Comparison Table */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <h2 className="mb-4 text-base font-semibold text-white">
          So sánh hiệu suất
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <th className="pb-3 pr-4">Phương pháp</th>
                <th className="pb-3 pr-4">Bảo mật</th>
                <th className="pb-3 pr-4">Lợi nhuận năm</th>
                <th className="pb-3 pr-4">Sharpe</th>
                <th className="pb-3">Sụt giảm tối đa</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {[
                { key: 'fed_plus', label: 'Fed+', privacy: 'Có', highlight: true },
                { key: 'centralized', label: 'Tập trung', privacy: 'Không', highlight: false },
                { key: 'fed_avg', label: 'FedAvg', privacy: 'Có', highlight: false },
                { key: 'local_only', label: 'Cục bộ', privacy: 'Có', highlight: false },
                { key: 'sp500_bh', label: 'S&P 500', privacy: '—', highlight: false },
              ]
                .filter((row) => data.metrics?.[row.key])
                .map((row) => {
                  const m = data.metrics[row.key];
                  return (
                    <tr
                      key={row.key}
                      className={row.highlight ? 'bg-indigo-600/10 font-medium' : 'hover:bg-slate-800/30'}
                    >
                      <td className="py-3 pr-4 text-white">{row.label}</td>
                      <td className="py-3 pr-4 text-xs text-slate-300">{row.privacy}</td>
                      <td className="py-3 pr-4 font-mono text-emerald-400">+{m.annual_return}%</td>
                      <td className="py-3 pr-4 font-mono text-indigo-300">{m.sharpe_ratio}</td>
                      <td className="py-3 font-mono text-rose-400">{m.max_drawdown}%</td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}

function KpiCard({ title, value, subtext, icon }) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-slate-400">{title}</span>
        {icon}
      </div>
      <div className="mt-3 text-2xl font-bold text-white">{value}</div>
      <p className="mt-1 text-xs text-slate-400">{subtext}</p>
    </div>
  );
}