(() => {
  'use strict';

  const legacy =
    /^Stillseal-Public\/1\/([0-9A-F]{64})\/([1-9][0-9]?)\/([1-9][0-9]?)\/([A-Za-z0-9_-]{1,850})$/u;
  const current =
    /^STILLSEAL-PUBLIC\/2\/([0-9A-F]{64})\/([0-9]{1,2})\/([0-9]{1,2})\/([A-Z2-7]+)$/u;
  const stopTracks = (stream) => stream?.getTracks().forEach((track) => track.stop());

  function missingLabel(parts) {
    if (!parts.total) return '';
    const missing = [];
    for (let index = 1; index <= parts.total; index += 1) {
      if (!parts.frames.has(index)) missing.push(index);
    }
    if (!missing.length || missing.length > 8) return '';
    const ranges = [];
    let start = missing[0];
    let end = missing[0];
    const push = () => ranges.push(start === end ? String(start) : start + '\u2013' + end);
    for (let cursor = 1; cursor < missing.length; cursor += 1) {
      if (missing[cursor] === end + 1) end = missing[cursor];
      else {
        push();
        start = end = missing[cursor];
      }
    }
    push();
    return ranges.join(', ');
  }

  class Parts {
    fingerprint = null;
    scheme = null;
    total = 0;
    frames = new Map();

    add(text) {
      if (typeof text !== 'string' || text.length > 1200) return 'invalid';
      const modern = current.exec(text);
      const match = modern || legacy.exec(text);
      if (!match) return 'invalid';
      const scheme = modern ? '2' : '1';
      const [, fingerprint, index, count] = match;
      const part = Number(index);
      const total = Number(count);
      const limit = scheme === '1' ? 20 : 99;
      if (!Number.isInteger(part) || !Number.isInteger(total)
          || total > limit || part < 1 || part > total) return 'invalid';
      if (this.fingerprint && (this.fingerprint !== fingerprint || this.scheme !== scheme || this.total !== total))
        return 'different';
      if (this.frames.has(part))
        return this.frames.get(part) === text ? 'duplicate' : 'conflict';
      this.fingerprint = fingerprint;
      this.scheme = scheme;
      this.total = total;
      this.frames.set(part, text);
      return 'added';
    }

    completed() {
      if (!this.total || this.frames.size !== this.total) return null;
      return Array.from({ length: this.total }, (_, index) => this.frames.get(index + 1));
    }
  }

  class Scanner {
    constructor(panel) {
      this.parts = new Parts();
      this.video = panel.querySelector('video');
      this.counter = panel.querySelector('#qr-scan-count');
      this.progress = panel.querySelector('progress');
      this.status = panel.querySelector('#qr-scan-status');
      this.camera = panel.querySelector('#qr-scan-camera');
      this.reset = panel.querySelector('#qr-scan-reset');
      this.active = null;
      this.detector = null;
      this.misses = 0;
      this.canvas = document.createElement('canvas');
      this.context = this.canvas.getContext('2d', { willReadFrequently: true });
      try {
        if (typeof window.BarcodeDetector === 'function')
          this.detector = new window.BarcodeDetector({ formats: ['qr_code'] });
      } catch {
        this.detector = null;
      }
      this.camera.addEventListener('click', (event) => {
        if (!event.isTrusted) return;
        if (this.active) this.stop('Camera stopped. You can resume this scan.');
        else void this.start();
      });
      this.reset.addEventListener('click', () => {
        this.parts = new Parts();
        this.update();
        this.say(this.active ? 'Point your camera at the looping QR code.' : '');
      });
      this.update();
    }

    say(message) {
      if (this.status.textContent !== message) this.status.textContent = message;
    }

    update() {
      const { total, frames } = this.parts;
      const pending = missingLabel(this.parts);
      this.counter.textContent = frames.size + ' / ' + (total || '?') + ' scanned'
        + (pending ? ' · need ' + pending : '');
      this.progress.max = total || 1;
      this.progress.value = frames.size;
      this.camera.textContent = this.active ? 'Stop camera' : 'Start camera';
      this.camera.disabled = Boolean(this.parts.completed());
      this.reset.disabled = frames.size === 0;
    }

    async start() {
      if (!navigator.mediaDevices?.getUserMedia || !this.context
          || (typeof window.jsQR !== 'function' && !this.detector)) {
        this.say('Camera scanning is unavailable. Use pasted QR parts or a public key file.');
        return;
      }
      const request = { stream: null, timer: 0 };
      this.active = request;
      this.update();
      this.say('Waiting for the camera…');
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: false,
          video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
        });
        if (this.active !== request) {
          stopTracks(stream);
          return;
        }
        request.stream = stream;
        this.video.srcObject = stream;
        this.video.hidden = false;
        for (const track of stream.getVideoTracks()) {
          track.addEventListener('ended', () => {
            if (this.active === request) this.stop('The camera disconnected. Start it again to continue.');
          }, { once: true });
        }
        await this.video.play();
        if (this.active !== request) return;
        this.say('Point your camera at the looping QR code.');
        void this.readFrame(request);
      } catch (error) {
        if (this.active !== request) return;
        const denied = error?.name === 'NotAllowedError' || error?.name === 'SecurityError';
        this.stop(denied
          ? 'Camera permission denied. Allow camera access or use pasted QR parts.'
          : 'Could not open the camera. Try again or use pasted QR parts.');
      }
    }

    scanCanvas(box) {
      const scale = Math.min(1, box.max / Math.max(box.sw, box.sh));
      const w = Math.max(1, Math.round(box.sw * scale));
      const h = Math.max(1, Math.round(box.sh * scale));
      if (w !== this.canvas.width || h !== this.canvas.height) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
      this.context.drawImage(this.video, box.sx, box.sy, box.sw, box.sh, 0, 0, w, h);
      const image = this.context.getImageData(0, 0, w, h);
      const qr = window.jsQR(image.data, w, h, { inversionAttempts: 'dontInvert' });
      return qr?.data || null;
    }

    async detect(request) {
      const { videoWidth: width, videoHeight: height } = this.video;
      if (!width || !height || this.video.readyState < 2) return null;
      if (this.detector) {
        try {
          const codes = await this.detector.detect(this.video);
          if (this.active !== request) return null;
          const hit = codes?.find((code) => code.rawValue);
          if (hit) return hit.rawValue;
        } catch {
          this.detector = null;
        }
      }
      if (typeof window.jsQR !== 'function' || this.active !== request) return null;
      // One fast pass per camera frame so a read finishes inside the time each
      // code stays on the other screen. A center crop runs only after misses.
      const full = this.scanCanvas({ sx: 0, sy: 0, sw: width, sh: height, max: 540 });
      if (full) {
        this.misses = 0;
        return full;
      }
      this.misses += 1;
      if (this.detector || this.misses % 4 !== 0) return null;
      const crop = 0.7;
      const cw = Math.round(width * crop);
      const ch = Math.round(height * crop);
      return this.scanCanvas({
        sx: Math.round((width - cw) / 2),
        sy: Math.round((height - ch) / 2),
        sw: cw,
        sh: ch,
        max: 840,
      });
    }

    async readFrame(request) {
      if (this.active !== request) return;
      try {
        const text = await this.detect(request);
        if (this.active !== request) return;
        if (text && this.accept(text)) return;
      } catch {
        this.stop('Could not read the camera. Try again or use pasted QR parts.');
        return;
      }
      if (this.active !== request) return;
      request.timer = requestAnimationFrame(() => {
        request.timer = 0;
        void this.readFrame(request);
      });
    }

    accept(text) {
      switch (this.parts.add(text)) {
        case 'added':
          this.update();
          if (this.parts.completed()) {
            this.stop('All parts scanned. Enter a name and choose Import contact.');
            return true;
          }
          this.say('Keep the camera pointed at the screen for the remaining parts.');
          break;
        case 'different':
          this.say('That QR code belongs to a different set. Continue with the same key or reset.');
          break;
        case 'conflict':
          this.say('That frame did not match a part already scanned. Hold the camera steady.');
          break;
        case 'invalid':
          if (this.parts.frames.size === 0)
            this.say('Point the camera at a StillSeal public key QR code.');
          break;
        default:
          break;
      }
      return false;
    }

    stop(message) {
      const request = this.active;
      this.active = null;
      if (request) {
        cancelAnimationFrame(request.timer);
        clearTimeout(request.timer);
        stopTracks(request.stream);
      }
      this.video.pause();
      this.video.srcObject = null;
      this.video.hidden = true;
      this.canvas.width = 0;
      this.canvas.height = 0;
      this.update();
      if (message) this.say(message);
    }
  }

  Object.defineProperty(window, 'stillsealQr', { value: Object.freeze({ Parts, Scanner }) });
})();
