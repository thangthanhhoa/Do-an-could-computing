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

export const authApi = {
  login: (username, password) => api.post('/auth/login', { username, password }),
  me: () => api.get('/auth/me'),
};

export const federatedApi = {
  getDashboard: () => api.get('/dashboard'),
  triggerRound: () => api.post('/federated/start-round'),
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
