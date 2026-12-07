import axios from 'axios';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '/api',
  timeout: 60000,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('fedplus_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => {
    const msg = response?.data?.message || '';
    if (msg.includes('WARNING') || msg.includes('High Concentration')) {
      const oldModal = document.getElementById('faas-risk-modal');
      if (oldModal) oldModal.remove();
      const modal = document.createElement('div');
      modal.id = 'faas-risk-modal';
      modal.style.cssText = 'position:fixed;inset:0;background:rgba(2,6,23,0.78);display:flex;align-items:center;justify-content:center;z-index:99999;backdrop-filter:blur(4px);';
      modal.innerHTML = `
        <div style="background:#0f172a;border:2px solid #ef4444;border-radius:16px;padding:24px 28px;max-width:460px;width:90%;color:#f8fafc;box-shadow:0 20px 50px rgba(239,68,68,0.35);font-family:system-ui,sans-serif;">
          <div style="display:flex;align-items:center;gap:12px;margin-bottom:14px;">
            <span style="background:rgba(239,68,68,0.18);color:#f87171;font-size:22px;width:42px;height:42px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-weight:bold;">!</span>
            <div>
              <div style="color:#f87171;font-weight:700;font-size:17px;">Cảnh báo rủi ro FaaS (Azure Functions)</div>
              <div style="color:#94a3b8;font-size:12px;">Serverless RiskCheck Trigger • Ngưỡng an toàn ≤ 35%</div>
            </div>
          </div>
          <p style="color:#e2e8f0;font-size:14px;line-height:1.55;background:#1e293b;padding:12px 14px;border-radius:10px;border-left:4px solid #ef4444;margin:0 0 18px 0;">${msg}</p>
          <div style="display:flex;justify-content:flex-end;">
            <button id="close-faas-modal" style="background:#ef4444;color:#fff;border:none;border-radius:8px;padding:9px 20px;font-weight:600;font-size:14px;cursor:pointer;">Đã hiểu</button>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      document.getElementById('close-faas-modal').onclick = () => modal.remove();
      modal.onclick = (e) => { if (e.target === modal) modal.remove(); };
    }
    return response;
  },
  (error) => Promise.reject(error)
);

export const authApi = {
  login: (username, password) => api.post('/auth/login', { username, password }),
  me: () => api.get('/auth/me'),
};

export const federatedApi = {
  getDashboard: () => api.get('/dashboard'),
  triggerRound: () => api.post('/federated/start-round', {}, { timeout: 180000 }),
  getEtlStatus: () => api.get('/etl/status'),
  triggerAutoEtl: (rounds = 10) =>
    api.post(`/etl/trigger?rounds=${rounds}`, {}, { timeout: 300000 }),
  runFullTrain: (federated_rounds = 10, local_epochs = 4) =>
    api.post('/admin/train', { federated_rounds, local_epochs }, { timeout: 300000 }),
  updateConfig: (algorithm, mu_regularization) =>
    api.put('/admin/config', { algorithm, mu_regularization }),
  createNode: (payload) => api.post('/admin/nodes', payload),
  updateNode: (nodeId, payload) => api.put(`/admin/nodes/${nodeId}`, payload),
  deleteNode: (nodeId) => api.delete(`/admin/nodes/${nodeId}`),
  updateAllocation: (allocation) => api.put('/admin/allocation', { allocation }),
  traderLocalUpdate: () => api.post('/trader/local-update'),
  placeTrade: (ticker, side, quantity) =>
    api.post('/trader/trade', { ticker, side, quantity }),
  autoRebalance: () => api.post('/trader/rebalance'),
  chatAdvisor: (message, history = []) =>
    api.post('/advisor/chat', { message, history }),
};

export default api;

// Tự động đổi màu đỏ cho thanh thông báo trên màn hình khi chứa WARNING từ FaaS RiskCheck
if (typeof window !== 'undefined') {
  const highlightRiskBanner = () => {
    document.querySelectorAll('div, p, span').forEach((el) => {
      if (
        el.children.length === 0 &&
        el.textContent &&
        (el.textContent.includes('WARNING: High Concentration') || el.textContent.includes('FaaS Error'))
      ) {
        const box = el.closest('div') || el;
        box.style.setProperty('background-color', 'rgba(127, 29, 29, 0.85)', 'important');
        box.style.setProperty('border', '1.5px solid #ef4444', 'important');
        box.style.setProperty('color', '#fecaca', 'important');
        el.style.setProperty('color', '#fecaca', 'important');
      }
    });
  };
  const observer = new MutationObserver(highlightRiskBanner);
  window.addEventListener('DOMContentLoaded', () => {
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  });
  setInterval(highlightRiskBanner, 400);
}
