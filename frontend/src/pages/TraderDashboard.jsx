import { useState } from 'react';
import {
  Activity,
  ArrowDownRight,
  ArrowUpRight,
  History,
  PieChart,
  Play,
  RefreshCw,
  ShieldCheck,
  ShoppingCart,
  TrendingUp,
  Wallet,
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

export default function TraderDashboard({ user, data, onRefresh }) {
  const [updating, setUpdating] = useState(false);
  const [trading, setTrading] = useState(false);
  const [rebalancing, setRebalancing] = useState(false);
  const [ticker, setTicker] = useState('NVDA');
  const [side, setSide] = useState('BUY');
  const [quantity, setQuantity] = useState(2);
  const [toast, setToast] = useState({ type: 'success', text: '' });

  const myNode =
    data.nodes.find((n) => n.id === user.node_id) || data.nodes[0];
  const prices = data.stock_prices || {};
  const tickerList = Object.keys(prices);
  const activeTicker = tickerList.includes(ticker) ? ticker : tickerList[0] || '';
  const portfolio = data.trader_portfolio || { cash: 0, holdings: {}, trades: [] };

  const currentPrice = activeTicker ? prices[activeTicker] || 0 : 0;
  const estSubtotal = Number(quantity || 0) * currentPrice;
  const estFee = estSubtotal * 0.001;

  const showToast = (text, type = 'success') => {
    setToast({ text, type });
    setTimeout(() => setToast({ text: '', type: 'success' }), 15000);
  };

  const handleLocalTrain = async () => {
    setUpdating(true);
    try {
      const res = await federatedApi.traderLocalUpdate();
      await onRefresh();
      showToast(res.data.message, (res.data.message?.includes("WARNING") || res.data.message?.includes("High Concentration")) ? "error" : "success");
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Không thể chạy huấn luyện cục bộ', 'error');
    } finally {
      setUpdating(false);
    }
  };

  const handlePlaceTrade = async (e) => {
    e.preventDefault();
    if (!activeTicker) return;
    setTrading(true);
    try {
      const res = await federatedApi.placeTrade(activeTicker, side, Number(quantity));
      await onRefresh();
      showToast(res.data.message, (res.data.message?.includes("WARNING") || res.data.message?.includes("High Concentration")) ? "error" : "success");
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Lỗi đặt lệnh giao dịch', 'error');
    } finally {
      setTrading(false);
    }
  };

  const handleRebalance = async () => {
    setRebalancing(true);
    try {
      const res = await federatedApi.autoRebalance();
      await onRefresh();
      showToast(res.data.message, (res.data.message?.includes("WARNING") || res.data.message?.includes("High Concentration")) ? "error" : "success");
    } catch (err) {
      showToast(err?.response?.data?.detail || 'Lỗi tái cân bằng danh mục', 'error');
    } finally {
      setRebalancing(false);
    }
  };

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

      {/* Trader Info Banner */}
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-emerald-500/30 bg-emerald-950/20 p-5">
        <div>
          <span className="inline-flex items-center rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
            Bảo mật cục bộ
          </span>
          <h2 className="mt-2 text-lg font-bold text-white">
            {myNode.id} — {myNode.sector}
          </h2>
          <p className="text-xs text-slate-400">
            Thuật toán: <strong className="text-indigo-300">{data.algorithm}</strong> •{' '}
            <span className={myNode.status === 'Online' ? 'text-emerald-400' : 'text-rose-400'}>
              {myNode.status === 'Online' ? 'Hoạt động' : 'Ngoại tuyến'}
            </span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleRebalance}
            disabled={rebalancing}
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-indigo-500/50 bg-indigo-600/20 px-4 py-2.5 text-xs font-semibold text-indigo-200 transition hover:bg-indigo-600/40 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${rebalancing ? 'animate-spin' : ''}`} />
            {rebalancing ? 'Đang cân bằng...' : 'Tự động cân bằng'}
          </button>

          <button
            type="button"
            onClick={handleLocalTrain}
            disabled={updating}
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            {updating ? 'Đang huấn luyện...' : 'Huấn luyện cục bộ'}
          </button>
        </div>
      </section>

      {/* KPI Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          title="Tổng tài sản"
          value={`$${Number(myNode.balance).toLocaleString()}`}
          subtext={`Tiền mặt: $${Number(portfolio.cash).toLocaleString()}`}
          icon={<Wallet className="h-5 w-5 text-emerald-400" />}
        />
        <KpiCard
          title="Lợi nhuận năm"
          value={`+${data.metrics.fed_plus.annual_return}%`}
          subtext={`Cục bộ: +${data.metrics.local_only.annual_return}%`}
          icon={<TrendingUp className="h-5 w-5 text-indigo-400" />}
        />
        <KpiCard
          title="Chỉ số Sharpe"
          value={data.metrics.fed_plus.sharpe_ratio}
          subtext={`Độ lệch: ${myNode.loss}`}
          icon={<Activity className="h-5 w-5 text-cyan-400" />}
        />
        <KpiCard
          title="Sụt giảm tối đa"
          value={`${data.metrics.fed_plus.max_drawdown}%`}
          subtext={`Đã hội tụ: ${data.current_round}/${data.total_rounds} vòng`}
          icon={<ShieldCheck className="h-5 w-5 text-amber-400" />}
        />
      </section>

      {/* Trading Panel + Holdings & History */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Buy / Sell Order Form */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <div className="mb-4 flex items-center gap-2">
            <ShoppingCart className="h-5 w-5 text-emerald-400" />
            <h2 className="text-base font-semibold text-white">
              Đặt lệnh
            </h2>
          </div>

          <form onSubmit={handlePlaceTrade} className="space-y-4">
            {/* BUY / SELL Switch */}
            <div className="grid grid-cols-2 gap-2 rounded-xl bg-slate-950 p-1">
              <button
                type="button"
                onClick={() => setSide('BUY')}
                className={`flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition ${
                  side === 'BUY'
                    ? 'bg-emerald-600 text-white shadow'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                <ArrowUpRight className="h-4 w-4" /> MUA
              </button>
              <button
                type="button"
                onClick={() => setSide('SELL')}
                className={`flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold transition ${
                  side === 'SELL'
                    ? 'bg-rose-600 text-white shadow'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                <ArrowDownRight className="h-4 w-4" /> BÁN
              </button>
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-400">Mã cổ phiếu</label>
              <select
                value={activeTicker}
                onChange={(e) => setTicker(e.target.value)}
                disabled={tickerList.length === 0}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none disabled:opacity-50"
              >
                {tickerList.length === 0 ? (
                  <option value="">Chưa có dữ liệu giá</option>
                ) : (
                  Object.entries(prices).map(([sym, p]) => (
                    <option key={sym} value={sym}>
                      {sym} — ${p.toFixed(2)} (Giữ: {portfolio.holdings?.[sym] || 0})
                    </option>
                  ))
                )}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-400">Số lượng</label>
              <input
                type="number"
                min="1"
                step="1"
                required
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div className="space-y-1.5 rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
              <div className="flex justify-between text-slate-400">
                <span>Giá khớp (phiên EST)</span>
                <span className="font-mono text-white">${currentPrice.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Phí (0.1%)</span>
                <span className="font-mono text-amber-300">${estFee.toFixed(2)}</span>
              </div>
              <div className="flex justify-between border-t border-slate-800 pt-1.5 font-semibold text-white">
                <span>{side === 'BUY' ? 'Tổng tiền' : 'Thực nhận'}</span>
                <span className="font-mono text-emerald-400">
                  ${(side === 'BUY' ? estSubtotal + estFee : Math.max(0, estSubtotal - estFee)).toFixed(2)}
                </span>
              </div>
            </div>

            <button
              type="submit"
              disabled={trading || !activeTicker}
              className={`w-full rounded-xl py-2.5 text-sm font-semibold text-white transition disabled:opacity-60 ${
                side === 'BUY'
                  ? 'bg-emerald-600 hover:bg-emerald-500'
                  : 'bg-rose-600 hover:bg-rose-500'
              }`}
            >
              {trading
                ? 'Đang xử lý...'
                : !activeTicker
                  ? 'Chưa có dữ liệu'
                  : side === 'BUY'
                    ? `Mua ${quantity} ${activeTicker}`
                    : `Bán ${quantity} ${activeTicker}`}
            </button>
          </form>
        </section>

        {/* Current Holdings & Trade History */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <History className="h-5 w-5 text-indigo-400" />
              <h2 className="text-base font-semibold text-white">
                Danh mục &amp; Lịch sử lệnh
              </h2>
            </div>
            <span className="font-mono text-xs text-emerald-400">
              Tiền mặt: ${Number(portfolio.cash).toLocaleString()}
            </span>
          </div>

          {/* Holdings badges */}
          <div className="mb-5 grid grid-cols-2 gap-2.5 sm:grid-cols-5">
            {Object.entries(prices).map(([sym, p]) => {
              const qty = portfolio.holdings?.[sym] || 0;
              return (
                <div
                  key={sym}
                  className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-center"
                >
                  <div className="font-mono text-xs font-bold text-indigo-300">{sym}</div>
                  <div className="mt-1 text-base font-bold text-white">{qty} cp</div>
                  <div className="text-[11px] text-slate-400">
                    ${Math.round(qty * p).toLocaleString()}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Trade History Table */}
          <div className="max-h-56 overflow-y-auto">
            {(portfolio.trades || []).length > 0 ? (
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 uppercase text-slate-400">
                    <th className="pb-2 pr-3">Mã lệnh</th>
                    <th className="pb-2 pr-3">Giờ (UTC+7)</th>
                    <th className="pb-2 pr-3">Loại</th>
                    <th className="pb-2 pr-3">Cổ phiếu</th>
                    <th className="pb-2 pr-3">SL</th>
                    <th className="pb-2 pr-3">Giá</th>
                    <th className="pb-2 text-right">Tổng tiền</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {portfolio.trades.map((t) => (
                    <tr key={t.id} className="hover:bg-slate-800/30">
                      <td className="py-2 pr-3 font-mono text-slate-400">{t.id}</td>
                      <td className="py-2 pr-3 text-slate-400">{t.time}</td>
                      <td className="py-2 pr-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            t.side === 'BUY'
                              ? 'bg-emerald-500/15 text-emerald-400'
                              : t.side === 'SELL'
                                ? 'bg-rose-500/15 text-rose-400'
                                : 'bg-indigo-500/15 text-indigo-300'
                          }`}
                        >
                          {t.side === 'BUY' ? 'MUA' : t.side === 'SELL' ? 'BÁN' : 'CÂN BẰNG'}
                        </span>
                      </td>
                      <td className="py-2 pr-3 font-mono font-semibold text-white">{t.ticker}</td>
                      <td className="py-2 pr-3 font-mono text-slate-300">{t.quantity}</td>
                      <td className="py-2 pr-3 font-mono text-slate-300">
                        {t.price ? `$${t.price}` : '—'}
                      </td>
                      <td className="py-2 text-right font-mono text-white">
                        ${Number(t.total).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="rounded-xl border border-dashed border-slate-800 py-6 text-center text-xs text-slate-500">
                Chưa có giao dịch nào — đặt lệnh thủ công hoặc nhấn &ldquo;Tự động cân bằng&rdquo; theo tỷ trọng Fed+
              </div>
            )}
          </div>
        </section>
      </div>

      {/* Equity Curve + Fed+ Target Allocation */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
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
                  <XAxis dataKey="month" stroke="#94a3b8" fontSize={12} />
                  <YAxis stroke="#94a3b8" fontSize={12} domain={['auto', 'auto']} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '0.5rem',
                    }}
                  />
                  <Legend />
                  <Line type="monotone" dataKey="fedPlus" name="Fed+" stroke="#6366f1" strokeWidth={3} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="sp500" name="S&P 500" stroke="#f59e0b" strokeWidth={2} strokeDasharray="5 5" dot={false} />
                  <Line type="monotone" dataKey="localOnly" name="Cục bộ" stroke="#94a3b8" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-800 text-xs text-slate-500">
                Chưa có dữ liệu biểu đồ
              </div>
            )}
          </div>
        </section>

        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
          <div className="mb-4 flex items-center gap-2">
            <PieChart className="h-4 w-4 text-emerald-400" />
            <h2 className="text-base font-semibold text-white">
              Tỷ trọng khuyến nghị
            </h2>
          </div>

          <div className="space-y-3">
            {Object.entries(data.allocation).map(([sym, pct]) => (
              <div key={sym} className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span className="font-mono font-semibold text-slate-200">{sym}</span>
                  <span className="text-slate-300">
                    {pct}% (~${Math.round((myNode.balance * pct) / 100).toLocaleString()})
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-emerald-400"
                    style={{ width: `${Math.min(100, pct * 2)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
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