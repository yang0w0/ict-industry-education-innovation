'use strict';
(() => {
  let clientId, active = false, timer, interval = 5000;
  const payload = () => JSON.stringify({client_id: clientId});
  async function heartbeat() {
    clearTimeout(timer);
    const id = clientId;
    try {
      const response = await fetch('/api/browser/heartbeat', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: payload()
      });
      const state = await response.json();
      if (clientId !== id || !active) return;
      if (state.accepted === false) { active = false; return; }
      if (state.heartbeat_interval_seconds > 0) interval = state.heartbeat_interval_seconds * 1000;
    } catch (_) {}
    if (active && clientId === id) {
      clearTimeout(timer);
      timer = setTimeout(heartbeat, interval);
    }
  }
  function start() {
    clientId = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    active = true;
    heartbeat();
  }
  window.addEventListener('pagehide', () => {
    if (!active) return;
    active = false;
    clearTimeout(timer);
    const body = payload();
    try { if (navigator.sendBeacon('/api/browser/close', body)) return; } catch (_) {}
    fetch('/api/browser/close', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body, keepalive: true
    }).catch(() => {});
  });
  window.addEventListener('pageshow', event => { if (event.persisted) start(); });
  document.addEventListener('visibilitychange', () => {
    if (active && document.visibilityState === 'visible') heartbeat();
  });
  start();
})();
