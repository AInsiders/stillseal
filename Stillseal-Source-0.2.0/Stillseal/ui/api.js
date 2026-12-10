/* Native callbacks enter only through this bundled document. */
(() => {
  'use strict';

  const inFlight = new Map();
  const entropy = new Uint32Array(2);
  crypto.getRandomValues(entropy);
  const documentId = Array.from(entropy, (n) => n.toString(36)).join('');
  let nextId = 0;

  function rejectPending(reason, locked = false) {
    for (const request of inFlight.values()) {
      if (locked && request.operation === 'lockVault') request.resolve(true);
      else request.reject(new Error(reason));
    }
    inFlight.clear();
  }

  function receive(id, ok, raw) {
    const entry = inFlight.get(id);
    if (!entry) return;
    inFlight.delete(id);
    try {
      const value = JSON.parse(raw);
      if (ok === true) entry.resolve(value);
      else
        entry.reject(
          new Error(
            typeof value === 'string' ? value : 'The operation failed.',
          ),
        );
    } catch {
      entry.reject(new Error('Stillseal received an unreadable response.'));
    }
  }

  function notify(type, raw) {
    if (!['state', 'progress', 'drop', 'lock'].includes(type)) return;
    if (type === 'lock') {
      rejectPending('The vault was locked.', true);
      window.dispatchEvent(new Event('stillseal:lock'));
      return;
    }
    let detail;
    try {
      detail = JSON.parse(raw);
    } catch {
      return;
    }
    window.dispatchEvent(new CustomEvent('stillseal:' + type, { detail }));
  }

  function request(operation, data = {}) {
    const native = window.StillsealAndroid;
    if (!native || typeof native.request !== 'function') {
      return Promise.reject(
        new Error('Open Stillseal from its Android application.'),
      );
    }
    const id = documentId + '-' + (++nextId).toString(36);
    return new Promise((resolve, reject) => {
      inFlight.set(id, { operation, resolve, reject });
      try {
        native.request(id, operation, JSON.stringify(data));
      } catch {
        inFlight.delete(id);
        reject(
          new Error('The Android application could not complete the request.'),
        );
      }
    });
  }

  window.addEventListener('pagehide', () => {
    for (const [id, request] of [...inFlight.entries()]) {
      if (request.operation === 'encrypt' || request.operation === 'decrypt') continue;
      inFlight.delete(id);
      request.reject(new Error('The application closed.'));
    }
  });
  function setTheme(styles) {
    const rgb = name => parseInt(styles.getPropertyValue('--' + name).trim().slice(1), 16);
    window.StillsealAndroid?.setThemeColors?.(rgb('paper'), rgb('card'), rgb('ink'), rgb('accent'));
  }

  Object.defineProperties(window, {
    stillseal: { value: Object.freeze({ request, setTheme }) },
    stillsealReceive: { value: receive },
    stillsealEvent: { value: notify },
  });
})();
