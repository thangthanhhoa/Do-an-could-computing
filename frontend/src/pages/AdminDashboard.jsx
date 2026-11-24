import { useEffect, useState } from 'react';
import {
  Activity,
  Check,
  Cpu,
  Database,
  Edit3,
  FileUp,
  Play,
  Plus,
  RotateCcw,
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
import { federatedApi } from '../services/api';

export default function AdminDashboard({ data, onRefresh }) {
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
  const [trainRounds, setTrainRounds] = useState(10);
  const [toast, setToast] = useState('');

  useEffect(() => {
    setAllocForm(data.allocation || {});
  }, [data.allocation]);

  const handleUploadCsv = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const content = await file.text();
      const res = await federatedApi.uploadCsv(file.name, content);
      await onRefresh();
      showToast(res.data.message);
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Lỗi khi nạp file CSV');
    } finally {
      e.target.value = '';
    }
  };

  const handleUploadJson = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const res = await federatedApi.uploadResults(parsed);
      await onRefresh();
      showToast(res.data.message);
    } catch (err) {
      showToast(err?.response?.data?.detail || 'File JSON kết quả không hợp lệ');
    } finally {
      e.target.value = '';
    }
  };

  const handleFullTrain = async () => {
    setFullTraining(true);
    try {
      const res = await federatedApi.runFullTrain(Number(trainRounds), 4);
      await onRefresh();
      showToast(res.data.message);
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Lỗi khi huấn luyện từ CSV');
    } finally {
      setFullTraining(false);
    }
  };

  const handleResetAll = async () => {
    try {
      const res = await federatedApi.resetData();
      await onRefresh();
      showToast(res.data.message);
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Lỗi khi làm sạch dữ liệu');
    }
  };

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3000);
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
      {toast && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-4 py-2.5 text-sm text-emerald-300">
          {toast}
        </div>
      )}

      {/* Real Data Ingestion & Training Panel */}
      <section className="rounded-2xl border border-cyan-500/30 bg-slate-900/80 p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex h-9 w-9 items-center justify-center rounded-xl bg-cyan-500/15 text-cyan-400">
              <Database className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-white">
                Nguồn Dữ liệu Thật của Nhóm (S&amp;P 500 Dataset &amp; Kết quả Huấn luyện)
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                {data.dataset_info
                  ? `Đã nạp CSV: ${data.dataset_info.rows} phiên (${data.dataset_info.start_date} → ${data.dataset_info.end_date}) • Các mã: ${data.dataset_info.tickers.join(', ')}`
                  : data.has_real_data
                    ? `Đã nạp file JSON kết quả huấn luyện (${data.test_period || 'Out-of-Sample'})`
                    : 'Trạng thái sạch (0% dữ liệu giả định) — Hãy nạp file CSV giá S&P 500 hoặc JSON kết quả từ thành viên nhóm'}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25">
              <FileUp className="h-3.5 w-3.5" />
              Nạp CSV giá S&amp;P 500
              <input type="file" accept=".csv" onChange={handleUploadCsv} className="hidden" />
            </label>

            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-purple-500/40 bg-purple-500/15 px-3 py-2 text-xs font-semibold text-purple-200 transition hover:bg-purple-500/25">
              <FileUp className="h-3.5 w-3.5" />
              Nạp JSON kết quả
              <input type="file" accept=".json" onChange={handleUploadJson} className="hidden" />
            </label>

            {data.dataset_info && (
              <div className="flex items-center gap-1.5">
                <input
                  type="number"
                  min="1"
                  max="50"
                  value={trainRounds}
                  onChange={(e) => setTrainRounds(e.target.value)}
                  title="Số vòng Federated Rounds"
                  className="w-16 rounded-xl border border-slate-700 bg-slate-950 px-2 py-2 text-center font-mono text-xs text-white"
                />
                <button
                  type="button"
                  onClick={handleFullTrain}
                  disabled={fullTraining}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:opacity-60"
                >
                  <Play className="h-3.5 w-3.5" />
                  {fullTraining ? 'Đang train PyTorch...' : 'Huấn luyện từ CSV'}
                </button>
              </div>
            )}

            {(data.has_real_data || data.dataset_info) && (
              <button
                type="button"
                onClick={handleResetAll}
                className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs font-medium text-rose-300 transition hover:bg-rose-500/20"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Làm sạch
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Admin Control Bar */}
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-indigo-500/30 bg-indigo-950/20 p-5">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-indigo-300">
            <Settings className="h-4 w-4" />
            Điều khiển Server (Admin):
          </div>

          <select
            value={algorithm}
            onChange={(e) => setAlgorithm(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
          >
            <option value="Fed+">Thuật toán: Fed+ (Cá nhân hóa)</option>
            <option value="FedAvg">Thuật toán: FedAvg (Cơ bản)</option>
          </select>

          <label className="flex items-center gap-2 text-xs text-slate-300">
            <span>Hệ số phạt μ:</span>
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
            Lưu cấu hình
          </button>
        </div>

        <button
          type="button"
          onClick={handleRunRound}
          disabled={isTraining}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-60"
        >
          <Play className="h-4 w-4" />
          {isTraining ? 'Đang chạy Round...' : `Chạy ${data.algorithm} Round (${data.current_round})`}
        </button>
      </section>

      {/* KPI Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          title={`Annual Return (${data.algorithm})`}
          value={`+${data.metrics.fed_plus.annual_return}%`}
          subtext={`+${(data.metrics.fed_plus.annual_return - data.metrics.sp500_bh.annual_return).toFixed(1)}% so với S&P 500`}
          icon={<TrendingUp className="h-5 w-5 text-emerald-400" />}
        />
        <KpiCard
          title="Sharpe Ratio"
          value={data.metrics.fed_plus.sharpe_ratio}
          subtext={`FedAvg: ${data.metrics.fed_avg.sharpe_ratio} | Local: ${data.metrics.local_only.sharpe_ratio}`}
          icon={<Activity className="h-5 w-5 text-indigo-400" />}
        />
        <KpiCard
          title="Max Drawdown"
          value={`${data.metrics.fed_plus.max_drawdown}%`}
          subtext={`S&P 500: ${data.metrics.sp500_bh.max_drawdown}%`}
          icon={<ShieldCheck className="h-5 w-5 text-cyan-400" />}
        />
        <KpiCard
          title="Active Trader Nodes"
          value={`${onlineCount}/${data.nodes.length} Online`}
          subtext={`Round hiện tại: ${data.current_round}/${data.total_rounds}`}
          icon={<Server className="h-5 w-5 text-amber-400" />}
        />
      </section>

      {/* Editable Trader Nodes Table */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Cpu className="h-5 w-5 text-indigo-400" />
            <div>
              <h2 className="text-base font-semibold text-white">
                Quản lý &amp; Cập nhật Dữ liệu Trader Nodes (Admin)
              </h2>
              <p className="text-xs text-slate-400">
                Thêm mới, chỉnh sửa nhóm ngành, số dư, trạng thái Online/Offline hoặc PPO Loss của từng Trader
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowAddForm((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500"
          >
            <Plus className="h-4 w-4" />
            {showAddForm ? 'Đóng form' : 'Thêm Trader Node'}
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
              placeholder="Tài khoản (vd: trader4a)"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
            <input
              type="text"
              value={newNodeForm.password}
              onChange={(e) => setNewNodeForm({ ...newNodeForm, password: e.target.value })}
              placeholder="Mật khẩu (vd: 123456)"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
            <input
              type="text"
              required
              value={newNodeForm.sector}
              onChange={(e) => setNewNodeForm({ ...newNodeForm, sector: e.target.value })}
              placeholder="Nhóm ngành (vd: Consumer: AMZN, WMT)"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none lg:col-span-2"
            />
            <input
              type="number"
              min="0"
              required
              value={newNodeForm.balance}
              onChange={(e) => setNewNodeForm({ ...newNodeForm, balance: e.target.value })}
              placeholder="Số dư USD"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
            />
            <select
              value={newNodeForm.status}
              onChange={(e) => setNewNodeForm({ ...newNodeForm, status: e.target.value })}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
            >
              <option value="Online">Online</option>
              <option value="Offline">Offline</option>
            </select>
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500"
            >
              <Check className="h-4 w-4" /> Tạo Trader
            </button>
          </form>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <th className="pb-3 pr-4">Node ID / Tài khoản</th>
                <th className="pb-3 pr-4">Phân vùng dữ liệu (Non-IID)</th>
                <th className="pb-3 pr-4">Số dư (USD)</th>
                <th className="pb-3 pr-4">Trạng thái</th>
                <th className="pb-3 pr-4">Local Loss</th>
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
                      <div className="text-[11px] text-slate-400">User: {node.owner}</div>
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
                          <option value="Online">Online</option>
                          <option value="Offline">Offline</option>
                        </select>
                      ) : (
                        <span
                          className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                            node.status === 'Online'
                              ? 'bg-emerald-500/10 text-emerald-400'
                              : 'bg-rose-500/10 text-rose-400'
                          }`}
                        >
                          {node.status}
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

      {/* Grid: Equity Curve + Allocation Editor */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Equity Curve */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 lg:col-span-2">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">
                Biểu đồ tăng trưởng tài sản thực tế (Out-of-Sample Equity Curve)
              </h2>
              <p className="text-xs text-slate-400">
                Dữ liệu thật S&amp;P 500 ({data.test_period || '2024-09 -> 2025-12'}) • Vốn khởi điểm $10,000
              </p>
            </div>
            {data.trained_at && (
              <span className="rounded-full bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-400 ring-1 ring-emerald-500/30">
                PyTorch Trained: {data.trained_at}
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
                  <Line type="monotone" dataKey="centralized" name="Centralized (Tập trung)" stroke="#10b981" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="fedPlus" name="Fed+ (Đề xuất)" stroke="#6366f1" strokeWidth={3} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="fedAvg" name="FedAvg" stroke="#22d3ee" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="localOnly" name="Local Only" stroke="#94a3b8" strokeWidth={1.8} dot={false} />
                  <Line type="monotone" dataKey="sp500" name="S&P 500 Buy & Hold" stroke="#f59e0b" strokeWidth={2} strokeDasharray="5 5" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-800 text-xs text-slate-500">
                Chưa có dữ liệu biểu đồ — Hãy nạp file CSV giá S&amp;P 500 hoặc JSON kết quả của thành viên nhóm ở thanh trên cùng.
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
                Tỷ trọng Danh mục (%)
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
                Lưu tỷ trọng mới
              </button>
            </>
          ) : (
            <div className="flex h-48 items-center justify-center rounded-xl border border-dashed border-slate-800 p-4 text-center text-xs text-slate-500">
              Chưa có tỷ trọng phân bổ — Sẽ tự động hiển thị sau khi nạp dữ liệu &amp; huấn luyện.
            </div>
          )}
        </section>
      </div>

      {/* Benchmark Comparison Table (Required by Assignment Section 4) */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <h2 className="mb-1 text-base font-semibold text-white">
          Bảng Đối chuẩn Chỉ số Tài chính (Out-of-Sample Test Set: {data.test_period || 'S&P 500'})
        </h2>
        <p className="mb-4 text-xs text-slate-400">
          Kết quả huấn luyện thực tế bằng PyTorch PPO trên dữ liệu lịch sử yfinance (Train: {data.train_period || '2020 -> 2024'})
        </p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-xs uppercase text-slate-400">
                <th className="pb-3 pr-4">Phương pháp</th>
                <th className="pb-3 pr-4">Bảo mật dữ liệu Trader</th>
                <th className="pb-3 pr-4">Annual Return (CAGR)</th>
                <th className="pb-3 pr-4">Sharpe Ratio</th>
                <th className="pb-3">Max Drawdown</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {[
                { key: 'fed_plus', label: 'Fed+ (Đề xuất — Regularization + Cá nhân hóa)', privacy: 'Có (Bảo mật tuyệt đối)', highlight: true },
                { key: 'centralized', label: 'Centralized PPO (Học tập trung — Trần lý thuyết)', privacy: 'Không (Phải gom dữ liệu)', highlight: false },
                { key: 'fed_avg', label: 'FedAvg (Học liên hợp cơ bản)', privacy: 'Có', highlight: false },
                { key: 'local_only', label: 'Local Only (Traders tự học riêng lẻ)', privacy: 'Có', highlight: false },
                { key: 'sp500_bh', label: 'S&P 500 Buy & Hold (Benchmark SPY)', privacy: '—', highlight: false },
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
