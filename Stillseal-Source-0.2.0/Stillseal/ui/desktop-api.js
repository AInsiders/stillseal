(() => {
  'use strict';
  let nextId = 0;
  const pending = new Map();
  const ready = new Promise(resolve => {
    new QWebChannel(qt.webChannelTransport, channel => {
      const native = channel.objects.native;
      native.reply.connect((id, ok, raw) => {
        const request = pending.get(id);
        if (!request) return;
        pending.delete(id);
        try {
          const value = JSON.parse(raw);
          if (ok) request.resolve(value);
          else request.reject(new Error(value));
        } catch {
          request.reject(new Error('Stillseal received an unreadable response.'));
        }
      });
      native.notify.connect((type, raw) => {
        if (type === 'lock') {
          for (const request of pending.values()) {
            if (request.operation === 'lockVault') request.resolve(true);
            else request.reject(new Error('The vault was locked.'));
          }
          pending.clear();
          window.dispatchEvent(new Event('stillseal:lock'));
        } else {
          window.dispatchEvent(new CustomEvent('stillseal:' + type, {detail: JSON.parse(raw)}));
        }
      });
      resolve(native);
    });
  });
  window.stillseal = Object.freeze({
    async setTheme(styles) {
      const native = await ready;
      const color = name => styles.getPropertyValue('--' + name).trim();
      native.setThemeColors(color('paper'), color('card'), color('field'), color('ink'), color('accent'));
    },
    async request(operation, data = {}) {
      const native = await ready;
      const id = String(++nextId);
      return new Promise((resolve, reject) => {
        pending.set(id, {resolve, reject, operation});
        native.request(id, operation, JSON.stringify(data));
      });
    },
  });
})();
