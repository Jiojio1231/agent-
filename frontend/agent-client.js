/* Browser client for the independently deployed Enterprise Agent API. */
(() => {
  'use strict';
  const LOCAL = ['localhost', '127.0.0.1', '::1'].includes(location.hostname);
  const settings = () => {
    try { return JSON.parse(localStorage.getItem('nova-settings') || '{}'); }
    catch { return {}; }
  };
  const sessionId = () => {
    let id = localStorage.getItem('nova-user-id');
    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem('nova-user-id', id);
    }
    return id;
  };
  const threadId = () => {
    let id = localStorage.getItem('nova-agent-thread');
    if (!id) {
      id = `nova_${crypto.randomUUID().replaceAll('-', '')}`;
      localStorage.setItem('nova-agent-thread', id);
    }
    return id;
  };
  const newThread = () => {
    localStorage.removeItem('nova-agent-thread');
    return threadId();
  };
  function config() {
    const value = settings();
    const base = String(value.gatewayUrl || (LOCAL ? 'http://localhost:8000' : '')).trim().replace(/\/+$/, '');
    const key = sessionStorage.getItem('nova-gateway-api-key') || (LOCAL ? 'demo-key' : '');
    return { base, key, tenant: String(value.tenantId || 'demo-tenant'), user: String(value.userId || sessionId()) };
  }
  function headers(extra = {}) {
    const { key, tenant, user } = config();
    if (!key) throw new Error('请在设置中填入 Agent 网关 API Key；密钥仅在此浏览器会话中保存。');
    return { 'X-API-Key': key, 'X-Tenant-Id': tenant, 'X-User-Id': user, ...extra };
  }
  async function request(route, init = {}) {
    const { base } = config();
    if (!base) throw new Error('请在设置中配置 Agent 网关地址。');
    let response;
    try {
      response = await fetch(base + route, { ...init, headers: headers(init.headers), signal: init.signal || AbortSignal.timeout(60000) });
    } catch (error) {
      if (error.name === 'TimeoutError') throw new Error('Agent 网关连接超时，请检查网关地址及服务状态。');
      if (error.name === 'AbortError') throw error;
      throw new Error('无法连接 Agent 网关。请确认服务已启动、地址正确，且 AGENT_CORS_ORIGINS 已包含当前前端地址。');
    }
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      const message = payload.error?.message || payload.detail || payload.message || `Agent 网关返回 HTTP ${response.status}`;
      const requestId = payload.request_id ? `（请求 ID：${payload.request_id}）` : '';
      throw new Error(message + requestId);
    }
    return payload;
  }
  async function status() {
    const { base, key } = config();
    if (!base) return { connected: false, message: '请配置独立 Agent 网关地址。' };
    if (!key) return { connected: false, message: '请填写网关 API Key；前端不会持久化密钥。' };
    try {
      const me = await request('/api/v1/whoami', { signal: AbortSignal.timeout(6500) });
      return { connected: true, me, base };
    } catch (error) {
      return { connected: false, message: error.message };
    }
  }
  async function models(refresh = false) {
    return request(`/api/v1/models${refresh ? '?refresh=true' : ''}`, {
      signal: AbortSignal.timeout(20000),
    });
  }
  async function chat(message, id = threadId(), model = null) {
    const selectedModel = model || settings().model || null;
    return request('/api/v1/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Idempotency-Key': crypto.randomUUID() },
      body: JSON.stringify({
        message,
        thread_id: id,
        ...(selectedModel ? { model: selectedModel } : {}),
      }),
    });
  }
  async function approve(id, decision) {
    return request(`/api/v1/threads/${encodeURIComponent(id)}/approval`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision, comment: decision === 'approve' ? '用户在 Nova 工作台确认' : '用户在 Nova 工作台拒绝' }),
    });
  }
  globalThis.NovaGateway = { chat, models, status, approve, threadId, newThread };
})();
