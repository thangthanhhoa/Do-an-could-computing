import { useEffect, useRef, useState } from 'react';
import {
  BrainCircuit,
  MessageSquare,
  Send,
  Sparkles,
  TrendingUp,
  X,
} from 'lucide-react';
import { federatedApi } from '../services/api';

const QUICK_PROMPTS = [
  'Chia vốn 10.000 USD theo Fed+ thế nào?',
  'Tại sao Fed+ hiệu quả hơn FedAvg?',
  'Đánh giá rủi ro Max Drawdown hiện tại',
];

export default function AdvisorChatBot() {
  const [isOpen, setIsOpen] = useState(false);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [mode, setMode] = useState('gemini');
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content:
        'Xin chào bạn! Mình là Trợ lý AI tư vấn danh mục đầu tư Fed+ S&P 500. Bạn có thể trò chuyện tự do hoặc hỏi mình về cách chia vốn, so sánh Fed+ vs FedAvg hay đánh giá rủi ro nhé!',
    },
  ]);

  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isOpen]);

  const sendMessage = async (text) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    const userMsg = { role: 'user', content: trimmed };
    const nextHistory = [...messages, userMsg];
    setMessages(nextHistory);
    setInput('');
    setLoading(true);

    try {
      const cleanHistory = messages.map(({ role, content }) => ({ role, content }));
      const { data } = await federatedApi.chatAdvisor(trimmed, cleanHistory);
      setMode(data.mode || 'gemini');
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: data.reply, note: data.note },
      ]);
    } catch (err) {
      setMode('offline');
      const detail = err?.response?.status
        ? `HTTP ${err.response.status}: ${err.response.data?.detail || err.message}`
        : err?.message || 'Network Error';
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `Không gọi được API Backend (${detail}). Hãy bấm Ctrl+Shift+R để tải lại trang và đảm bảo uvicorn đang chạy ở cổng 8000.`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    sendMessage(input);
  };

  return (
    <div className="fixed bottom-6 right-6 z-50">
      {!isOpen ? (
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          className="group relative flex items-center gap-3 rounded-full bg-gradient-to-r from-indigo-600 via-purple-600 to-pink-500 p-1 pr-5 text-sm font-semibold text-white shadow-xl shadow-indigo-950/60 transition-all duration-300 hover:scale-105 hover:shadow-indigo-800/80 active:scale-95"
        >
          {/* Animated Glow Icon */}
          <div className="relative flex h-10 w-10 items-center justify-center rounded-full bg-slate-950/40 text-cyan-300 backdrop-blur ring-1 ring-white/20">
            <span className="absolute -top-0.5 -right-0.5 flex h-3 w-3">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex h-3 w-3 rounded-full bg-emerald-500" />
            </span>
            <BrainCircuit className="h-5 w-5 text-cyan-300 transition-transform duration-300 group-hover:rotate-12" />
          </div>
          <div className="flex flex-col text-left">
            <span className="text-[11px] font-normal text-indigo-200">Trợ lý AI Gemini</span>
            <span className="text-xs font-semibold tracking-wide">Tư vấn Danh mục</span>
          </div>
        </button>
      ) : (
        <div className="flex h-[520px] max-h-[calc(100vh-4rem)] w-[390px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border border-slate-700/80 bg-slate-900/95 shadow-2xl backdrop-blur-xl">
          {/* Chat Header */}
          <div className="flex items-center justify-between border-b border-slate-800 bg-gradient-to-r from-slate-950 via-slate-900 to-indigo-950/60 px-4 py-3.5">
            <div className="flex items-center gap-3">
              <div className="relative flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 via-purple-500 to-pink-500 text-white shadow-md shadow-indigo-900/50">
                <BrainCircuit className="h-5 w-5" />
                <span className="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full bg-emerald-400 ring-2 ring-slate-900" />
              </div>
              <div>
                <div className="flex items-center gap-1.5">
                  <h3 className="text-sm font-semibold text-white">Gemini Advisor</h3>
                  <span className="inline-flex items-center gap-0.5 rounded-full bg-indigo-500/20 px-1.5 py-0.2 text-[10px] font-medium text-indigo-300 ring-1 ring-indigo-500/40">
                    <Sparkles className="h-2.5 w-2.5" /> AI
                  </span>
                </div>
                <span className="text-[11px] text-emerald-400">
                  {mode === 'gemini'
                    ? 'Đang kết nối Gemini 3.5'
                    : mode === 'fallback'
                      ? 'Chế độ dự phòng nội bộ'
                      : 'Chưa bật Backend (cổng 8000)'}
                </span>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
              aria-label="Đóng khung chat"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Messages */}
          <div className="flex-1 space-y-3.5 overflow-y-auto p-4 text-sm">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex gap-2.5 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {/* Bot Avatar Icon for Assistant Messages */}
                {m.role === 'assistant' && (
                  <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-600 to-purple-600 text-cyan-200 shadow-sm">
                    <BrainCircuit className="h-4 w-4" />
                  </div>
                )}
                <div
                  className={`max-w-[82%] whitespace-pre-line rounded-2xl px-3.5 py-2.5 leading-relaxed shadow-sm ${
                    m.role === 'user'
                      ? 'rounded-br-sm bg-gradient-to-r from-indigo-600 to-purple-600 text-white'
                      : 'rounded-tl-sm border border-slate-700/60 bg-slate-800/90 text-slate-100'
                  }`}
                >
                  {m.content.replace(/\*\*/g, '').replace(/__/g, '')}
                  {m.note && (
                    <p className="mt-1.5 border-t border-slate-700/80 pt-1 text-[11px] text-amber-300">
                      {m.note}
                    </p>
                  )}
                </div>
              </div>
            ))}
            {loading && (
              <div className="flex items-center gap-2.5 text-xs text-slate-400">
                <div className="flex h-6 w-6 items-center justify-center rounded-lg bg-indigo-600/30 text-indigo-400">
                  <BrainCircuit className="h-3.5 w-3.5 animate-pulse" />
                </div>
                <span>Gemini đang suy nghĩ câu trả lời...</span>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Quick prompts */}
          <div className="flex flex-wrap gap-1.5 border-t border-slate-800/80 bg-slate-950/40 px-3 py-2">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => sendMessage(q)}
                disabled={loading}
                className="rounded-full border border-slate-700/50 bg-slate-800/80 px-2.5 py-1 text-[11px] text-slate-300 transition hover:border-indigo-500/60 hover:bg-indigo-600/20 hover:text-indigo-200 disabled:opacity-50"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Input */}
          <form
            onSubmit={handleSubmit}
            className="flex shrink-0 items-center gap-2 border-t border-slate-800 bg-slate-950/80 p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Hỏi bất kỳ điều gì (vd: Xin chào, chia vốn...)"
              className="min-w-0 flex-1 rounded-xl border border-slate-700/80 bg-slate-900 px-3 py-2 text-sm text-white placeholder-slate-400 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-r from-indigo-600 to-purple-600 text-white shadow-md shadow-indigo-950 transition hover:from-indigo-500 hover:to-purple-500 active:scale-95 disabled:opacity-50"
              aria-label="Gửi tin nhắn"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
