(() => {
  'use strict';

  const fragment =
    /^Stillseal-Public\/1\/([0-9A-F]{64})\/([1-9][0-9]?)\/([1-9][0-9]?)\/([A-Za-z0-9_-]+)$/u;
  const stopTracks = (stream) => stream?.getTracks().forEach((track) => track.stop());

  class Parts {
    fingerprint = null;
    total = 0;
    frames = new Map();

    add(text) {
      const match = typeof text === 'string' && text.length <= 1200 && fragment.exec(text);
      if (!match) return 'invalid';
      const [, fingerprint, index, count] = match;
      const part = Number(index), total = Number(count);
      if (total > 20 || part > total) return 'invalid';
      if (this.fingerprint && (this.fingerprint !== fingerprint || this.total !== total))
        return 'different';
      if (this.frames.has(part))
        return this.frames.get(part) === text ? 'duplicate' : 'conflict';
      this.fingerprint = fingerprint;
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
      this.canvas = document.createElement('canvas');
      this.context = this.canvas.getContext('2d', { willReadFrequently: true });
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
      this.counter.textContent = frames.size + ' / ' + (total || '?') + ' scanned';
      this.progress.max = total || 1;
      this.progress.value = frames.size;
      this.camera.textContent = this.active ? 'Stop camera' : 'Start camera';
      this.camera.disabled = Boolean(this.parts.completed());
      this.reset.disabled = frames.size === 0;
    }

    async start() {
      if (!navigator.mediaDevices?.getUserMedia || !this.context || typeof window.jsQR !== 'function') {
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
        this.readFrame(request);
      } catch (error) {
        if (this.active !== request) return;
        const denied = error?.name === 'NotAllowedError' || error?.name === 'SecurityError';
        this.stop(denied
          ? 'Camera permission denied. Allow camera access or use pasted QR parts.'
          : 'Could not open the camera. Try again or use pasted QR parts.');
      }
    }

    readFrame(request) {
      if (this.active !== request) return;
      const { videoWidth: width, videoHeight: height } = this.video;
      if (width && height && this.video.readyState >= 2) {
        try {
          const scale = Math.min(1, 960 / Math.max(width, height));
          const w = Math.max(1, Math.round(width * scale));
          const h = Math.max(1, Math.round(height * scale));
          if (w !== this.canvas.width || h !== this.canvas.height) {
            this.canvas.width = w;
            this.canvas.height = h;
          }
          this.context.drawImage(this.video, 0, 0, w, h);
          const image = this.context.getImageData(0, 0, w, h);
          const qr = window.jsQR(image.data, w, h, { inversionAttempts: 'dontInvert' });
          if (qr && this.accept(qr.data)) return;
        } catch {
          this.stop('Could not read the camera. Try again or use pasted QR parts.');
          return;
        }
      }
      request.timer = setTimeout(() => this.readFrame(request), 160);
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
          this.say('Two frames have the same part number. Reset the scan and try again.');
          break;
        case 'invalid':
          this.say('Point the camera at a Stillseal public key QR code.');
          break;
      }
      return false;
    }

    stop(message) {
      const request = this.active;
      this.active = null;
      if (request) {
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
