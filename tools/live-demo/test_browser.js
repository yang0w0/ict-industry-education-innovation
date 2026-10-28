'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const script = fs.readFileSync(path.join(__dirname, 'browser.js'), 'utf8');

function page(beaconWorks = true, pendingHeartbeat = false) {
  const events = {}, requests = [], beacons = [], timers = new Map();
  let sequence = 0, timerId = 0, resolve;
  const response = {json: async () => ({accepted: true, heartbeat_interval_seconds: 5})};
  const context = {
    crypto: {randomUUID: () => `document-${++sequence}`},
    window: {addEventListener: (name, handler) => { events[name] = handler; }},
    document: {visibilityState: 'visible', addEventListener: (name, handler) => { events[name] = handler; }},
    navigator: {sendBeacon: (url, body) => { beacons.push({url, body}); return beaconWorks; }},
    fetch: async (url, options) => {
      requests.push({url, ...options});
      if (pendingHeartbeat && url.endsWith('heartbeat')) return new Promise(done => { resolve = () => done(response); });
      return response;
    },
    setTimeout: handler => { timers.set(++timerId, handler); return timerId; },
    clearTimeout: id => timers.delete(id)
  };
  vm.runInNewContext(script, context);
  return {events, requests, beacons, timers, context, resolve: () => resolve()};
}

(async () => {
  const flush = () => new Promise(resolve => setImmediate(resolve));
  const live = page();
  await flush();
  assert.equal(live.timers.size, 1);
  live.context.document.visibilityState = 'hidden';
  live.events.visibilitychange();
  assert.equal(live.beacons.length, 0);
  live.events.pagehide();
  assert.equal(live.timers.size, 0);
  assert.equal(live.beacons[0].url, '/api/browser/close');
  assert.equal(JSON.parse(live.beacons[0].body).client_id, 'document-1');
  live.events.pageshow({persisted: true});
  await flush();
  assert.equal(JSON.parse(live.requests.at(-1).body).client_id, 'document-2');
  assert.equal(live.timers.size, 1);

  const fallback = page(false);
  await flush();
  fallback.events.pagehide();
  assert.equal(fallback.requests.at(-1).url, '/api/browser/close');
  assert.equal(fallback.requests.at(-1).keepalive, true);

  const rapid = page(true, true);
  rapid.events.pagehide();
  rapid.resolve();
  await flush();
  assert.equal(rapid.timers.size, 0);
  console.log('Browser events OK');
})().catch(error => { console.error(error); process.exitCode = 1; });
