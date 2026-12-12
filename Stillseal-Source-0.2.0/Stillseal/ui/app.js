(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const esc = (value) =>
    String(value ?? '').replace(
      /[&<>"']/g,
      (c) =>
        ({
          '&': '&amp;',
          '<': '&lt;',
          '>': '&gt;',
          '"': '&quot;',
          "'": '&#39;',
        })[c],
    );
  const artwork = {
    encrypt:
      '<rect x="4.5" y="10" width="15" height="11" rx="2.5"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
    decrypt:
      '<rect x="4.5" y="10" width="15" height="11" rx="2.5"/><path d="M8 10V7a4 4 0 0 1 7.7-1.5M12 15v2"/>',
    vault:
      '<rect x="3" y="3" width="18" height="18" rx="3"/><rect x="6" y="6" width="12" height="12" rx="1.5"/><circle cx="12" cy="12" r="2.7"/><path d="m14 10 1.4-1.4M2 8h3m-3 8h3"/>',
    contacts:
      '<path d="M4 20V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v15a1 1 0 0 1-1 1H6a2 2 0 0 1-2-2m0-1h16"/><circle cx="12" cy="8" r="2"/><path d="M8.5 14c0-3.4 7-3.4 7 0"/>',
    workspace:
      '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    help: '<circle cx="12" cy="12" r="9"/><path d="M9.7 9a2.4 2.4 0 1 1 3.7 2.1c-1 .6-1.4 1-1.4 2.4m0 3v.1"/>',
    text: '<path d="M4 5h16m-8 0v14m-4 0h8M4 5v3m16-3v3"/>',
    file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8m-8 4h5"/>',
    folder:
      '<path d="M3 5h6l2 3h9a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a2 2 0 0 1-2-2V7a2 2 0 0 1 1-2Z"/>',
    layers: '<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5"/>',
    users:
      '<circle cx="9" cy="8" r="3"/><path d="M2.5 20v-1.5a6.5 6.5 0 0 1 13 0V20m.5-14a3.1 3.1 0 0 1 0 6m2 3a5 5 0 0 1 3.5 4.7"/>',
    down: '<path d="m6 9 6 6 6-6"/>',
    right: '<path d="m9 5 7 7-7 7"/>',
    arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
    external: '<path d="M7 17 17 7M8 7h9v9"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
    key: '<circle cx="8" cy="8" r="4.5"/><path d="m11.2 11.2 9.3 9.3M15 15l2.5-2.5m.5 5 2.5-2.5"/>',
    sign: '<path d="m15 4 5 5m-14 5L17 3a1.5 1.5 0 0 1 2 0l2 2a1.5 1.5 0 0 1 0 2L10 18l-5 1 1-5Zm8 7h7"/>',
    shield:
      '<path d="m12 2 8 3v6c0 5.5-3.6 8.6-8 11-4.4-2.4-8-5.5-8-11V5z"/><path d="m8.5 11.5 2.5 2.5 4.5-5"/>',
    cpu: '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 2v3m6-3v3m-6 14v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/><rect x="9" y="9" width="6" height="6" rx=".5"/>',
    fingerprint:
      '<path d="M4 12a8 8 0 1 1 16 0m-13 1a5 5 0 0 1 10 0c0 3-.6 6-2 8m-5-7a2 2 0 1 1 4 0c0 2-.4 5-1.5 7M7 16c0 1.4-.3 2.4-1 3.5m4-2.5a10 10 0 0 1-1 4"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    checkCircle: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
    upload:
      '<path d="M12 16V3m-5 5 5-5 5 5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    download:
      '<path d="M12 3v13m-5-5 5 5 5-5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    copy: '<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
    archive:
      '<rect x="3" y="3" width="18" height="5" rx="1"/><path d="M5 8v11a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8m-10 4h6"/>',
    plus: '<path d="M12 4v16M4 12h16"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 10.5V17m0-10v.2"/>',
    qr: '<path d="M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zM14 14h2v3h5v4h-4m-3-2v2m6-7h1"/>',
    rotate: '<path d="M3 5v5h5M4 10a8 8 0 1 1 1 7"/>',
    ban: '<circle cx="12" cy="12" r="9"/><path d="m7 7 10 10"/>',
    trash: '<path d="M4 7h16m-1 0-.8 12.1A2 2 0 0 1 16.2 21H7.8a2 2 0 0 1-2-1.9L5 7m5 0V4h4v3M10 11v6m4-6v6"/>',
    person:
      '<circle cx="12" cy="7" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',
    drive:
      '<path d="M5 5h14l3 10v3a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-3zM2 15h20m-6 2.5h.1m3 0h.1"/>',
    settings:
      '<circle cx="12" cy="12" r="3"/><path d="M12 3.5v2.2m0 12.6v2.2M5.6 5.6l1.6 1.6m9.6 9.6 1.6 1.6M3.5 12h2.2m12.6 0h2.2M5.6 18.4l1.6-1.6m9.6-9.6 1.6-1.6"/>',
  };
  const icon = (key, size = 18) =>
    '<svg class="icon" aria-hidden="true" width="' +
    size +
    '" height="' +
    size +
    '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">' +
    (artwork[key] || '') +
    '</svg>';
  const navs = {
    encrypt: 'Encrypt',
    decrypt: 'Decrypt',
    vault: 'Keys',
    contacts: 'Contacts',
    settings: 'Settings',
  };
  const THEMES = {
    blue: 'Blue',
    green: 'Green',
    red: 'Red',
    purple: 'Purple',
    pink: 'Pink',
    orange: 'Orange',
    yellow: 'Yellow',
  };
  const applyTheme = (name) => {
    const key = typeof THEMES[name] === 'string' ? name : 'blue';
    const root = document.documentElement;
    if (root.dataset.theme === key) return;
    root.dataset.theme = key;
    const styles = getComputedStyle(root);
    document.querySelector('meta[name="theme-color"]').content = styles.getPropertyValue('--paper').trim();
    window.stillseal.setTheme?.(styles);
  };
  const fresh = () => ({
    mode: 'text',
    text: '',
    input: null,
    recipients: [],
    privateKeyId: null,
    signed: false,
    signer: '',
    shredOriginal: false,
    result: null,
    error: '',
  });
  let page = 'encrypt',
    vault = {
      exists: false,
      unlocked: false,
      identities: [],
      contacts: [],
      hardware: {},
    },
    known = false,
    draft = { encrypt: fresh(), decrypt: fresh() };
  let job = null,
    qrPages = [],
    qrPage = 0,
    qrTimer = 0,
    qrInterval = 280,
    qrPlaying = false,
    qrScanner = null,
    detailId = '',
    contactSearch = '',
    toastTimer,
    lastTouch = 0,
    modalBusy = false,
    incomingShare = null,
    routed = false,
    pendingSetupId = '';
  const bridge = (op, data = {}) => window.stillseal.request(op, data);
  const needsVault = () => known && !vault.exists;
  const needsFirstKey = () =>
    vault.unlocked && !(vault.identities || []).length;
  const keyId = (value) =>
    typeof value === 'string' ? value : value && value.id;
  const onAndroid = () =>
    !!(window.StillsealAndroid && typeof window.StillsealAndroid.request === 'function');
  const allKeys = () => [
    ...(vault.identities || []),
    ...(vault.contacts || []),
  ];
  const keyById = (id) => allKeys().find((k) => k.id === id);
  const activeKeys = () =>
    (vault.identities || []).filter((k) => k.active !== false);
  const btn = (id, label, symbol, cls = 'secondary') =>
    '<button type="button" class="' +
    cls +
    '" id="' +
    id +
    '">' +
    (symbol ? icon(symbol, 16) : '') +
    esc(label) +
    '</button>';
  const initials = (name) =>
    (name || '?')
      .trim()
      .split(/\s+/u)
      .slice(0, 2)
      .map((s) => Array.from(s)[0])
      .join('')
      .toUpperCase();
  const sizeLabel = (size) => {
    if (size == null || !Number.isFinite(size)) return '';
    if (size < 1024) return size + ' B';
    if (size < 1048576) return (size / 1024).toFixed(1) + ' KiB';
    return (size / 1048576).toFixed(1) + ' MiB';
  };
  const toast = (message) => {
    const n = $('notice');
    n.textContent = message;
    n.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => n.classList.remove('show'), 4500);
  };
  function changePage(next, focus = true) {
    if (!navs[next] || (job && next !== page)) return;
    page = next;
    render();
    if (focus) {
      $('workspace').focus();
      window.scrollTo(0, 0);
    }
  }
  function setState(next) {
    if (
      !next ||
      !Array.isArray(next.identities) ||
      !Array.isArray(next.contacts)
    )
      return;
    const locked = vault.unlocked && !next.unlocked;
    if (locked) {
      draft = { encrypt: fresh(), decrypt: fresh() };
      closeModal();
      contactSearch = '';
      detailId = '';
      job = null;
    }
    if (next.unlocked) applyTheme(next.accent);
    else if (!next.exists || !document.documentElement.dataset.theme) applyTheme('blue');
    const changed = JSON.stringify(vault) !== JSON.stringify(next);
    vault = next;
    known = true;
    const from = page;
    if (!routed) {
      routed = true;
      if (needsVault() || needsFirstKey()) page = 'vault';
    }
    if (changed || locked || from !== page) {
      render();
    }
  }
  async function update() {
    setState(await bridge('state'));
  }

  function progressResult() {
    const d = draft[page],
      r = d.result;
    if (job) {
      return (
        '<div class="progress" role="status" aria-live="polite"><div class="progress-head"><span id="progress-message">' +
        esc(job.message) +
        '</span>' +
        btn('cancel-job', 'Cancel', null, 'link-btn') +
        '</div><progress id="job-progress" max="100" ' +
        (job.percent == null ? '' : 'value="' + esc(job.percent) + '"') +
        '></progress></div>'
      );
    }
    const error = d.error
      ? '<div class="inline-error" role="alert" id="operation-error">' +
        esc(d.error) +
        '</div>'
      : '';
    if (!r) return error;
    const encryption = page === 'encrypt',
      text = typeof r.text === 'string',
      signature = r.signature;
    return (
      error +
      '<section class="result"><div class="section-heading">' +
      icon('checkCircle', 19) +
      '<h2 id="result-heading" tabindex="-1">' +
      (encryption ? 'Encryption complete' : 'Decryption complete') +
      '</h2></div>' +
      (text
        ? '<textarea id="result-text" readonly aria-label="' +
          (encryption ? 'Encrypted' : 'Decrypted') +
          ' text" spellcheck="false"></textarea>'
        : '<p>Saved to ' +
          esc((r.path && !String(r.path).startsWith('content://') ? r.path : r.name) || 'your selected destination') +
          '</p>') +
      (encryption && r.shredded
        ? '<p class="field-hint">The original file was overwritten with the Gutmann 35-pass sequence and removed.</p>'
        : '') +
      (encryption && r.shredSkipped
        ? '<p class="field-hint">' + esc(r.shredSkipped) + '</p>'
        : '') +
      (encryption && r.shredWarning
        ? '<div class="inline-error" role="alert">' + esc(r.shredWarning) + '</div>'
        : '') +
      (!encryption && r.renamed > 0
        ? '<p class="field-hint">' + r.renamed + (r.renamed === 1 ? ' name was' : ' names were') +
          ' adjusted for this device. Original names are kept inside the archive.</p>'
        : '') +
      (!encryption
        ? '<p class="field-hint">' +
          (signature
            ? 'Verified sender · ' + esc(signature)
            : 'Unsigned archive.') +
          '</p>'
        : '') +
      (!encryption && signature && r.signerFingerprint
        ? '<details class="sender-proof"><summary>Verified sender fingerprint</summary><code class="fingerprint">' +
          esc(r.signerFingerprint) +
          '</code></details>'
        : '') +
      (text
        ? '<div class="btn-row">' +
          btn('copy-result', 'Copy text', 'copy') +
          btn('save-result', 'Save as…', 'download') +
          '</div>'
        : '') +
      '</section>'
    );
  }
  function picker(d) {
    const kind = page === 'decrypt' ? 'archive' : d.mode;
    const title = d.input?.name || (kind === 'archive' ? 'Choose an archive' : 'Choose a file');
    let hint;
    if (d.input) {
      hint = [sizeLabel(d.input.size), 'Choose again to replace'].filter(Boolean).join(' · ');
    } else {
      hint = onAndroid() ? 'Open the Android file picker' : 'or drop ' + (kind === 'archive' ? 'an .mla archive' : 'a file') + ' here';
    }
    return (
      '<button type="button" id="pick-input" class="drop-zone">' +
      icon(d.input ? kind : 'upload', 27) +
      '<b>' + esc(title) + '</b><small>' + esc(hint) + '</small></button>'
    );
  }
  function setupPanel() {
    if (needsVault()) return vaultGate();
    if (needsFirstKey()) {
      return (
        '<section class="panel empty-card"><div class="empty-icon">' +
        icon('key', 26) +
        '</div><h2>Make your first key</h2><p>You need a key to encrypt or receive messages.</p><div class="btn-row">' +
        btn('generate-key', 'Make my key', 'plus', 'primary') +
        '</div></section>'
      );
    }
    return '';
  }
  function workspace() {
    if (!known) {
      return (
        '<section class="panel empty-card"><div class="empty-icon">' +
        icon('vault', 26) +
        '</div><h2>Opening StillSeal…</h2></section>'
      );
    }
    const setup = setupPanel();
    if (setup) return setup;
    const d = draft[page],
      enc = page === 'encrypt',
      opts = ['text', 'file'];
    if (d.mode === 'folder') d.mode = 'file';
    const text = d.mode === 'text',
      label = enc ? 'Plaintext' : 'Encrypted text';
    const selected = d.recipients.map(keyById).filter(Boolean);
    const signerOpts = activeKeys()
      .map(
        (k) =>
          '<option value="' +
          esc(k.id) +
          '" ' +
          (d.signer === k.id ? 'selected' : '') +
          '>' +
          esc(k.name) +
          '</option>',
      )
      .join('');
    return (
      '<section class="panel work-panel" aria-label="' +
      navs[page] +
      ' content"><div class="form-sec"><div class="segmented" aria-label="Content type" role="group">' +
      opts
        .map(
          (k) =>
            '<button type="button" class="mode ' +
            (d.mode === k ? 'chosen' : '') +
            '" id="mode-' +
            k +
            '" data-mode="' +
            k +
            '" aria-pressed="' +
            (d.mode === k) +
            '">' +
            icon(k, 16) +
            (k === 'file' && !enc
              ? 'Archive'
              : k.charAt(0).toUpperCase() + k.slice(1)) +
            '</button>',
        )
        .join('') +
      '</div>' +
      (text
        ? '<div class="field-top"><label for="source-text">' +
          label +
          '</label><span class="count" id="char-count"></span></div><textarea id="source-text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="' +
          (enc
            ? 'Type or paste your message here…'
            : 'Paste encrypted text here…') +
          '"></textarea>'
        : picker(d)) +
      '</div>' +
      (enc
        ? '<div class="form-sec"><div class="section-heading"><h2>Who can open this</h2></div><button class="select-button" type="button" id="pick-recipients"><span>' +
          icon('person', 16) +
          (selected.length ? 'Change who can open this' : 'Choose who can open this') +
          '</span>' +
          icon('down', 15) +
          '</button>' +
          (selected.length
            ? '<div class="chip-list">' +
              selected
                .map(
                  (k) =>
                    '<button type="button" data-remove-recipient="' +
                    esc(k.id) +
                    '" class="chip" aria-label="Remove ' +
                    esc(k.name) +
                    '">' +
                    esc(k.name) +
                    icon('close', 11) +
                    '</button>',
                )
                .join('') +
              '</div>'
            : '') +
          '<div class="signature"><label for="sign-archive">' +
          icon('sign', 15) +
          'Sign with my key</label><input class="switch" type="checkbox" role="switch" id="sign-archive" ' +
          (d.signed ? 'checked' : '') +
          '></div>' +
          (d.signed
            ? '<div class="field-top"><label for="signer">Signing key</label></div><select id="signer">' +
              signerOpts +
              '</select>'
            : '') +
          (d.mode === 'file'
            ? '<div class="signature"><label for="shred-original">' +
              icon('drive', 15) +
              'Shred original after encryption (Gutmann, 35 passes)</label>' +
              '<input class="switch" type="checkbox" role="switch" id="shred-original"' +
              (d.shredOriginal ? ' checked' : '') +
              '></div><p class="field-hint">Off by default. This destroys the original file.</p>'
            : '') +
          '</div>'
        : '<div class="form-sec"><div class="section-heading"><h2>Open with</h2></div>' +
          '<button class="select-button" type="button" id="pick-private-key"><span>' +
          icon('key', 16) + esc(privateChoice(d.privateKeyId)) + '</span>' +
          icon('down', 15) + '</button></div>') +
      '<div class="form-footer">' +
      btn(
        'run-action',
        (enc ? 'Encrypt ' : 'Decrypt ') +
          (enc ? d.mode : text ? 'text' : 'archive'),
        enc ? 'encrypt' : 'decrypt',
        'primary',
      ) +
      '</div></section><div id="outcome">' +
      progressResult() +
      '</div>'
    );
  }
  const localState = () =>
    known
      ? vault.unlocked
        ? 'Unlocked'
        : vault.exists
          ? 'Locked'
          : 'Not set up'
      : 'Loading…';
  function vaultGate() {
    const exists = vault.exists;
    const title = exists ? 'Unlock your vault' : 'Set up StillSeal';
    return (
      '<section class="panel empty-card"><div class="empty-icon">' +
      icon('vault', 26) +
      '</div><h2>' +
      title +
      '</h2><div class="btn-row">' +
      (exists
        ? btn('unlock-vault', 'Unlock vault', 'decrypt', 'primary')
        : btn('create-vault', 'Create vault', 'plus', 'primary')) +
      (!exists
        ? btn('import-backup', 'Load a backup file', 'upload')
        : vault.hardware?.enrolled
          ? btn('unlock-hardware', 'Use biometrics', 'fingerprint')
          : '') +
      '</div></section>'
    );
  }
  function keyRow(k, contact = false) {
    const tag = !contact && k.active === false ? 'Revoked · ' : '';
    return (
      '<button class="key-row" type="button" data-detail="' +
      esc(k.id) +
      '"><span class="avatar">' +
      esc(initials(k.name)) +
      '</span><span class="row-label"><strong>' +
      esc(k.name) +
      '</strong><small>' +
      tag +
      esc((k.fingerprint || k.id).slice(0, 22)) +
      '…</small></span>' +
      icon('right', 15) +
      '</button>'
    );
  }
  function vaultSetting(id, label, body) {
    return (
      '<details class="panel vault-setting" id="' + id + '"' +
      ($(id)?.open ? ' open' : '') +
      '><summary>' + label + icon('down', 16) +
      '</summary><div class="setting-body">' + body + '</div></details>'
    );
  }
  function vaultPage() {
    if (!vault.unlocked) return vaultGate();
    const ids = vault.identities,
      h = vault.hardware || {};
    return (
      '<section class="panel list-card"><div class="list-head"><h2>My keys</h2><div class="btn-row">' +
      btn('generate-key', 'Make my key', 'plus', 'primary') +
      btn('import-private', 'Import key', 'upload') +
      '</div></div>' +
      (ids.length ? ids.map((k) => keyRow(k)).join('') :
        '<p>Make a key to encrypt or receive messages.</p>') +
      '</section><div class="vault-settings">' +
      vaultSetting(
        'vault-device-unlock',
        'Biometric unlock',
        '<p class="help-text">' +
        esc(
          h.enrolled
            ? 'Biometric unlock is on.'
            : h.available
              ? 'Unlock this vault with your fingerprint or face.'
              : h.reason || 'Not available on this device.',
        ) +
        '</p>' +
        (h.enrolled
          ? btn('disable-hardware', 'Remove biometric unlock', null)
          : h.available
            ? btn('enroll-hardware', 'Set up biometrics', 'plus')
            : btn('check-hardware', 'Check availability', 'rotate')),
      ) +
      '</div>'
    );
  }
  function settingsPage() {
    if (!vault.unlocked) return vaultGate();
    const current = document.documentElement.dataset.theme;
    const swatches = Object.entries(THEMES)
      .map(
        ([id, label]) =>
          '<button type="button" class="accent-choice" data-accent="' +
          esc(id) +
          '" aria-pressed="' +
          (id === current ? 'true' : 'false') +
          '"><span class="accent-swatch" data-theme="' +
          esc(id) +
          '"></span><span>' +
          esc(label) +
          '</span></button>',
      )
      .join('');
    return (
      '<section class="panel list-card"><div class="list-head"><h2>App color</h2></div>' +
      '<div class="accent-picker" role="group" aria-label="App color">' +
      swatches +
      '</div></section>' +
      '<section class="panel list-card backup-panel"><div class="list-head"><h2>Save or load a backup</h2></div>' +
      '<div class="btn-row">' +
      btn('export-backup', 'Save a backup file', 'download', 'primary') +
      btn('import-backup', 'Load a backup file', 'upload') +
      '</div></section>' +
      '<section class="panel list-card wipe-panel"><div class="list-head"><h2>Erase this device’s vault</h2></div>' +
      '<p>This cannot be undone.</p>' +
      btn('wipe-vault', 'Erase this device’s vault', null, 'danger') +
      '</section>'
    );
  }
  function contactsPage() {
    if (!vault.unlocked) return vaultGate();
    const contacts = vault.contacts;
    return (
      '<section class="panel list-card" aria-label="Address book">' +
      (contacts.length
        ? '<input id="contact-search" type="search" class="input search" placeholder="Search names or safety codes" aria-label="Search contacts"><div id="contact-list"></div>'
        : '<h2>No contacts yet</h2><p>Add someone to encrypt for them.</p>') +
      '</section>'
    );
  }
  function updateContactList() {
    const l = $('contact-list');
    if (!l) return;
    const q = contactSearch.trim().toLowerCase();
    const rows = vault.contacts.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        (c.fingerprint || c.id).toLowerCase().includes(q),
    );
    l.innerHTML = rows.length
      ? rows.map((k) => keyRow(k, true)).join('')
      : '<p class="help-text">No matching contacts.</p>';
  }
  function render() {
    document.title = 'StillSeal · ' + navs[page];
    $('page-title').textContent = navs[page];
    $('navigation').innerHTML = Object.entries(navs)
      .map(
        ([key, name]) =>
          '<button type="button" class="nav-item ' +
          (page === key ? 'active' : '') +
          '" id="nav-' +
          key +
          '" data-nav="' +
          key +
          '" ' +
          (page === key ? 'aria-current="page"' : '') +
          ' ' +
          (job && page !== key ? 'disabled' : '') +
          '>' +
          icon(key, 19) +
          esc(name) +
          '</button>',
      )
      .join('');
    $('vault-status').innerHTML =
      '<span class="status-icon">' +
      icon(vault.unlocked ? 'decrypt' : 'vault', 20) +
      '</span><span><strong>Vault</strong><small>' +
      localState() +
      '</small></span>' +
      icon('right', 14);
    $('page-actions').innerHTML = vault.unlocked && page === 'vault'
      ? btn('lock-vault', 'Lock now', 'encrypt')
      : vault.unlocked && page === 'contacts'
        ? btn('add-contact', 'Add someone', 'plus', 'primary')
        : '';
    $('page-content').innerHTML = page === 'vault'
      ? vaultPage()
      : page === 'contacts'
        ? contactsPage()
        : page === 'settings'
          ? settingsPage()
          : workspace();
    if ($('source-text')) {
      $('source-text').value = draft[page].text;
      setCount();
    }
    if ($('result-text'))
      $('result-text').value = draft[page].result?.text || '';
    if ($('contact-search')) {
      $('contact-search').value = contactSearch;
      updateContactList();
    }
    if (job)
      document
        .querySelectorAll(
          '.work-panel button,.work-panel textarea,.work-panel select,.work-panel input',
        )
        .forEach((e) => (e.disabled = true));
  }
  function setCount() {
    const el = $('char-count');
    if (el)
      el.textContent = draft[page].text
        ? new Intl.NumberFormat().format(draft[page].text.length) + ' chars'
        : '';
  }
  const dialog = $('dialog');
  function clearQr() {
    qrScanner?.stop();
    qrScanner = null;
    clearTimeout(qrTimer);
    qrPlaying = false;
    qrPages = [];
    qrPage = 0;
    qrInterval = 280;
  }
  const closeModal = () => {
    incomingShare = null;
    clearQr();
    if (dialog.open) dialog.close();
    dialog.textContent = '';
    modalBusy = false;
  };
  function modal({
    title,
    description = '',
    body = '',
    submit,
    confirm,
    cancelable = false,
    focus = '.input,.choice input',
    wide = false,
  }) {
    clearQr();
    if (dialog.open) dialog.close();
    modalBusy = false;
    dialog.classList.toggle('dialog-wide', wide === true);
    dialog.innerHTML =
      '<form id="dialog-form"><div class="dialog-inner"><div class="dialog-head"><h2 id="dialog-title">' +
      esc(title) +
      '</h2><button type="button" class="icon-btn" id="dialog-close" aria-label="Close dialog">' +
      icon('close', 19) +
      '</button></div>' +
      (description
        ? '<p class="dialog-description">' + esc(description) + '</p>'
        : '') +
      '<div class="dialog-body">' +
      body +
      '</div><p class="dialog-error" id="dialog-error" role="alert"></p></div>' +
      (confirm
        ? '<div class="dialog-foot">' +
          btn('dialog-cancel', 'Cancel', null) +
          '<button type="submit" id="dialog-submit" class="primary">' +
          esc(confirm) +
          '</button></div>'
        : '') +
      '</form>';
    dialog.showModal();
    const form = $('dialog-form');
    form.dataset.cancelable = String(cancelable);
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (modalBusy || !submit) return;
      const inputs = Object.fromEntries(new FormData(form).entries());
      modalBusy = true;
      for (const input of form.querySelectorAll(
        'input,textarea,select,button',
      )) {
        if (
          cancelable &&
          (input.id === 'dialog-close' || input.id === 'dialog-cancel')
        )
          continue;
        input.disabled = true;
      }
      $('dialog-error').textContent = '';
      try {
        await submit(inputs);
      } catch (e) {
        if (form === $('dialog-form')) {
          $('dialog-error').textContent = e.message;
          const pass = $('password');
          if (pass) {
            pass.value = '';
            pass.focus();
          }
          if ($('confirmPassword')) $('confirmPassword').value = '';
          if ($('pin')) $('pin').value = '';
        }
      } finally {
        modalBusy = false;
        if (form.isConnected) {
          for (const input of form.querySelectorAll(
            'input,textarea,select,button',
          ))
            input.disabled = false;
        }
        if (form === $('dialog-form')) {
          qrScanner?.update();
          const phrase = $('wipe-phrase');
          const submit = $('dialog-submit');
          if (phrase && submit) submit.disabled = phrase.value !== 'WIPE ME';
        }
      }
    };

    const first = form.querySelector(focus);
    if (first) first.focus();
  }
  async function cancelModal() {
    if (!modalBusy) {
      closeModal();
      return;
    }
    if ($('dialog-form')?.dataset.cancelable === 'true') {
      await bridge('cancel');
      const message = $('dialog-error');
      if (message) message.textContent = 'Canceling the authenticator request…';
    }
  }
  dialog.addEventListener('cancel', (event) => {
    event.preventDefault();
    void cancelModal().catch((error) => toast(error.message));
  });
  dialog.addEventListener('click', (e) => {
    if (e.target === dialog && !modalBusy) {
      const b = dialog.getBoundingClientRect();
      if (
        e.clientX < b.left ||
        e.clientX > b.right ||
        e.clientY < b.top ||
        e.clientY > b.bottom
      )
        closeModal();
    }
  });
  const field = (id, label, type = 'text', extra = '') =>
    '<label class="field-label" for="' +
    id +
    '">' +
    esc(label) +
    '</label><input class="input" id="' +
    id +
    '" name="' +
    id +
    '" type="' +
    type +
    '" ' +
    extra +
    '>';
  const passwordField = (id, label, extra = '') =>
    '<label class="field-label" for="' +
    id +
    '">' +
    esc(label) +
    '</label><div class="password-wrap"><input class="input" id="' +
    id +
    '" name="' +
    id +
    '" type="password" ' +
    extra +
    '><button type="button" class="password-toggle" data-password-toggle="' +
    id +
    '" aria-pressed="false" aria-label="Show password">Show</button></div>';
  const passwordFields = (isNew, label = 'Password') =>
    passwordField(
      'password',
      label,
      'required autocomplete="off" ' + (isNew ? 'minlength="12"' : ''),
    ) +
    (isNew
      ? passwordField(
          'confirmPassword',
          'Type it again',
          'required autocomplete="off" minlength="12"',
        )
      : '');
  function passwordsMatch(data) {
    if (data.password !== data.confirmPassword)
      throw Error('The passwords differ. Enter the same password twice.');
  }
  const safety = () =>
    modal({
      title: 'How to use StillSeal',
      description:
        'StillSeal encrypts on this device. It does not send anything over the internet.',
      body:
        '<ol class="how-to"><li>Create a vault password and write it down. StillSeal cannot reset it.</li><li>Make a key, then share your public key so others can encrypt for you.</li><li>Add someone by their public key file, pasted text, or QR code, and compare safety codes.</li><li>Encrypt text or a file for them. They open it in Decrypt.</li></ol><p class="help-text">The vault locks after ' +
        esc(vault.idleMinutes || 5) +
        ' minutes of inactivity.</p>' +
        '<details class="tech-details"><summary>Technical details</summary><dl class="definition"><dt>Content encryption</dt><dd>AES-256-GCM</dd><dt>Post-quantum exchange</dt><dd>ML-KEM-1024</dd><dt>Classical exchange</dt><dd>X25519</dd><dt>Hybrid derivation</dt><dd>HKDF-SHA-512</dd><dt>Optional signature</dt><dd>ML-DSA-87 + Ed25519</dd></dl><p class="help-text">Archives use ANSSI’s Multi Layer Archive format, version 2. Recipient count and archive size may be visible. Entry names and file data are encrypted.</p>' +
        (onAndroid()
          ? '<p class="help-text audit-note">Android controls clipboard access. Clipboard history and input methods are controlled by your device. The system file picker and biometric prompt retain the session until the five-minute timeout.</p>'
          : '<p class="help-text audit-note">StillSeal clears its own clipboard entry when the timer ends or the vault locks, and leaves another program’s replacement in place. On Windows, copies are excluded from clipboard history and cloud clipboard. This desktop build unlocks with the vault password. Its file chooser stays inside StillSeal.</p>') +
        '<p class="help-text audit-note">An independent application security audit is required before production use. MLA documents that its ML-KEM and ML-DSA libraries lack formal third-party audits.</p></details>' +
        (vault.version ? '<p class="help-text audit-note">Version ' + esc(vault.version) + '</p>' : ''),
    });
  function gate(then) {
    if (vault.unlocked) {
      then?.();
      return;
    }
    if (!known) {
      toast('The local vault is still opening.');
      return;
    }
    const create = !vault.exists;
    modal({
      title: create ? 'Create your vault' : 'Unlock your vault',
      description: create
        ? 'Write this password down. StillSeal cannot reset it. Use at least 12 characters.'
        : '',
      body:
        passwordFields(create) +
        (create
          ? btn(
              'restore-instead',
              'Load a backup file',
              'upload',
              'link-btn',
            )
          : vault.hardware?.enrolled
            ? btn(
                'hardware-instead',
                'Use biometrics',
                'fingerprint',
                'link-btn',
              )
            : ''),
      confirm: create ? 'Create vault' : 'Unlock',
      submit: async (data) => {
        if (create) passwordsMatch(data);
        await bridge(create ? 'createVault' : 'unlockVault', {
          password: data.password,
        });
        await update();
        closeModal();
        toast(create ? 'Vault created.' : 'Vault unlocked.');
        if (create && needsFirstKey()) {
          changePage('vault', false);
          generate();
          return;
        }
        then?.();
      },
    });
  }
  function afterFirstKey(id) {
    pendingSetupId = id || '';
    modal({
      title: 'Your key is ready',
      body:
        '<div class="btn-row">' +
        btn('setup-share-key', 'Share this key', 'qr', 'primary') +
        btn('setup-add-contact', 'Add someone', 'users') +
        btn('setup-goto-encrypt', 'Go to Encrypt', null, 'link-btn') +
        '</div>',
    });
  }
  function generate() {
    const first = needsFirstKey();
    modal({
      title: first ? 'Make your first key' : 'Make a key',
      body: field(
        'name',
        'Key name',
        'text',
        'required maxlength="100" autocomplete="off" placeholder="e.g. Personal"',
      ),
      confirm: 'Make my key',
      submit: async (data) => {
        const result = await bridge('generateKey', { name: data.name.trim() });
        await update();
        closeModal();
        toast('Key created.');
        if (first) afterFirstKey(keyId(result));
      },
    });
  }
  function pickRecipients() {
    gate(() => {
      const ids = activeKeys(),
        contacts = vault.contacts,
        d = draft.encrypt;
      const choices = (rows, heading) =>
        rows.length
          ? '<p class="mini-heading">' +
            heading +
            '</p>' +
            rows
              .map(
                (k) =>
                  '<label class="choice"><input type="checkbox" data-recipient="' +
                  esc(k.id) +
                  '" ' +
                  (d.recipients.includes(k.id) ? 'checked' : '') +
                  '><span class="avatar">' +
                  esc(initials(k.name)) +
                  '</span><span class="row-label"><strong>' +
                  esc(k.name) +
                  '</strong><small>' +
                  esc((k.fingerprint || k.id).slice(0, 24)) +
                  '…</small></span></label>',
              )
              .join('')
          : '';
      const any = ids.length + contacts.length > 0;
      modal({
        title: 'Choose who can open this',
        body: any
          ? '<div class="choices">' +
            choices(ids, 'My keys') +
            choices(contacts, 'Contacts') +
            '</div>' +
            btn('new-contact-from-picker', 'Add someone', 'plus', 'link-btn')
          : '<div class="btn-row">' +
            btn('new-contact-from-picker', 'Add someone', 'plus', 'primary') +
            btn('new-key-from-picker', 'Make my key', 'key') +
            '</div>',
        confirm: any ? 'Apply selection' : null,
        submit: async () => {
          d.recipients = Array.from(
            dialog.querySelectorAll('[data-recipient]:checked'),
          ).map((e) => e.dataset.recipient);
          d.error = '';
          d.result = null;
          closeModal();
          render();
        },
      });
    });
  }
  function privateChoice(id) {
    if (id === null) return 'Let StillSeal choose';
    const choice = vault.identities.find(row => row.id === id);
    return choice ? choice.name + (choice.active === false ? ' (revoked)' : '') : 'That key is not in this vault';
  }
  function pickPrivateKey() {
    gate(() => {
      const d = draft.decrypt;
      const options = [{ id: '', name: 'Let StillSeal choose' }, ...vault.identities];
      modal({
        title: 'Choose how to open this',
        body: '<div class="choices">' + options.map(key =>
          '<label class="choice"><input type="radio" name="privateKey" value="' +
          esc(key.id) + '" ' + (key.id === (d.privateKeyId ?? '') ? 'checked' : '') +
          '><span class="avatar">' + (key.id ? esc(initials(key.name)) : icon('key', 16)) +
          '</span><span class="row-label"><strong>' + esc(key.name) +
          '</strong><small>' + (key.id
            ? (key.active === false ? 'Revoked · ' : '') + esc(key.id.slice(0, 24)) + '…'
            : 'Try the keys in your vault.') + '</small></span></label>',
        ).join('') + '</div>',
        confirm: 'Apply selection',
        submit: async ({ privateKey }) => {
          if (d !== draft.decrypt || !vault.unlocked) throw Error('Unlock the vault and try again.');
          if (privateKey === undefined || (privateKey && !vault.identities.some(key => key.id === privateKey)))
            throw Error('Choose an available key or let StillSeal choose.');
          d.privateKeyId = privateKey || null;
          d.error = '';
          d.result = null;
          closeModal();
          render();
          $('pick-private-key')?.focus();
        },
      });
    });
  }
  function addContact(qr = false, name = '') {
    const contactName = field(
      'name',
      'Contact name',
      'text',
      'required autocomplete="off" maxlength="100" value="' + esc(name) + '"',
    );
    modal({
      title: qr ? 'Scan their public key' : 'Add someone',
      description: qr
        ? 'Point your camera at the looping QR code.'
        : 'Compare safety codes with them.',
      focus: qr ? '#qr-scan-camera' : '.input',
      body: qr
          ? '<section id="qr-scan" class="qr-scan" aria-label="Camera scanner"><video playsinline muted hidden aria-label="Camera preview"></video><div id="qr-scan-count" class="qr-scan-count" role="status"></div><progress max="1" value="0" aria-label="QR scan progress"></progress><p id="qr-scan-status" class="help-text" role="status"></p><div class="btn-row">' +
            btn('qr-scan-camera', 'Start camera', null) +
            btn('qr-scan-reset', 'Reset scan', null, 'link-btn') +
            '</div></section>' + contactName +
            '<details class="qr-paste"><summary>Paste QR parts</summary><label class="field-label" for="qr-parts">Scanned QR parts</label><textarea id="qr-parts" class="input" name="parts" maxlength="80000" spellcheck="false"></textarea></details>' +
            btn('add-contact-file', 'Use public key file', 'file', 'link-btn') +
            btn('add-contact-text', 'Paste public key', 'text', 'link-btn')
          : contactName +
            btn('add-contact-qr', 'Scan QR codes', 'qr', 'link-btn') +
            btn('add-contact-text', 'Paste public key', 'text', 'link-btn'),
      confirm: qr ? 'Import contact' : 'Choose public key…',
      submit: async (data) => {
        const name = data.name.trim();
        if (!name) throw Error('Enter a contact name.');
        let parts;
        if (qr) {
          qrScanner.stop();
          $('qr-scan-camera').disabled = true;
          const pasted = data.parts?.trim();
          parts = pasted
            ? pasted.split(/(?=Stillseal-Public\/1\/|STILLSEAL-PUBLIC\/2\/)/u).map((s) => s.trim()).filter(Boolean)
            : qrScanner.parts.completed();
          if (!parts) throw Error('Scan all parts or paste a complete QR set.');
        }
        const result = await bridge(
          qr ? 'importPublicQR' : 'importPublic',
          qr ? { name, parts } : { name },
        );
        if (result === null) return;
        await update();
        closeModal();
        toast('Contact added. Compare the safety code with them.');
      },
    });
    if (qr) qrScanner = new window.stillsealQr.Scanner($('qr-scan'));
  }
  function pastePublic(name = '') {
    modal({
      title: 'Paste their public key',
      description: 'Compare safety codes with them.',
      focus: '#public-key-text',
      body:
        field(
          'name',
          'Contact name',
          'text',
          'required autocomplete="off" maxlength="100" value="' + esc(name) + '"',
        ) +
        '<label class="field-label" for="public-key-text">Public key</label>' +
        '<textarea id="public-key-text" class="input key-text" name="text" maxlength="20000" spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="Public key"></textarea>' +
        btn('add-contact-file', 'Use public key file', 'file', 'link-btn') +
        btn('add-contact-qr', 'Scan QR codes', 'qr', 'link-btn'),
      confirm: 'Import public key',
      submit: async (data) => {
        const contact = data.name.trim();
        const text = (data.text || '').trim();
        if (!contact) throw Error('Enter a contact name.');
        if (!text) throw Error('Paste a StillSeal public key.');
        const result = await bridge('importPublicText', { name: contact, text });
        if (result === null) return;
        await update();
        closeModal();
        toast('Contact added. Compare the safety code with them.');
      },
    });
  }
  function importKey() {
    const first = needsFirstKey();
    modal({
      title: 'Import a key',
      description: 'Adds one key. Does not replace this vault.',
      body:
        field(
          'name',
          'Key name',
          'text',
          'required maxlength="100" autocomplete="off"',
        ) +
        btn(
          'import-identity-backup',
          'Load a key backup',
          'archive',
          'link-btn',
        ),
      confirm: 'Choose key file…',
      submit: async (data) => {
        const result = await bridge('importPrivate', {
          name: data.name.trim(),
        });
        if (result === null) return;
        await update();
        closeModal();
        toast('Key imported.');
        if (first) afterFirstKey(keyId(result));
      },
    });
  }
  function backup(op, id = null, confirmed = false) {
    const exp = op.startsWith('export'),
      single = op.includes('Identity'),
      restore = !exp;
    if (restore && !single && vault.exists && !confirmed) {
      modal({
        title: 'Load this backup file?',
        description:
          'The keys, contacts, and settings on this phone or computer will be removed. Then this device will have the keys, contacts, and settings from the backup file. The backup file itself is not deleted.',
        confirm: 'Load backup file',
        submit: async () => {
          closeModal();
          backup(op, id, true);
        },
      });
      const submit = $('dialog-submit');
      if (submit) {
        submit.classList.remove('primary');
        submit.classList.add('danger');
      }
      return;
    }
    const title = exp
      ? single
        ? 'Save a copy of this key'
        : 'Save a backup file'
      : single
        ? 'Load a key backup'
        : 'Load a backup file';
    modal({
      title,
      description: exp
        ? single
          ? 'Write this backup password down. StillSeal cannot reset it. Use at least 12 characters. This locked file holds a copy of this one key. It does not change the vault on this phone or computer.'
          : 'Write this backup password down. StillSeal cannot reset it. This locked file holds a copy of your keys, contacts, and settings. This phone or computer does not change.'
        : single
          ? 'Enter the password for that key backup file. This adds that key to the vault here. It does not remove the rest of the vault.'
          : 'Enter the password for that backup file.',
      body: passwordFields(exp, 'Backup password'),
      confirm: restore ? 'Choose backup file…' : 'Save backup file…',
      submit: async (data) => {
        if (exp) passwordsMatch(data);
        const payload = { password: data.password };
        if (id) payload.id = id;
        const result = await bridge(op, payload);
        if (result === null) return;
        await update();
        if (restore) {
          const allowed = new Set([
            ...(vault.identities || []).map((row) => row.id),
            ...(vault.contacts || []).map((row) => row.id),
          ]);
          draft.encrypt.recipients = draft.encrypt.recipients.filter((id) =>
            allowed.has(id),
          );
          if (
            draft.encrypt.signer &&
            !activeKeys().some((row) => row.id === draft.encrypt.signer)
          ) {
            draft.encrypt.signed = false;
            draft.encrypt.signer = '';
          }
        }
        closeModal();
        toast(
          exp
            ? single
              ? 'Copy of this key saved.'
              : 'Backup file saved.'
            : single
              ? 'Key backup loaded.'
              : 'Backup file loaded.',
        );
      },
    });
  }
  function wipeDatabase() {
    const revision = vault.revision || null;
    modal({
      title: 'Erase this device’s vault?',
      description:
        'This removes the vault on this device, including your keys, contacts, and settings. It cannot be undone unless you already saved a backup.',
      body: field(
        'wipe-phrase',
        'Type WIPE ME to confirm',
        'text',
        'required autocomplete="off" spellcheck="false" autocapitalize="off"',
      ),
      confirm: 'Erase vault',
      submit: async (data) => {
        if (data['wipe-phrase'] !== 'WIPE ME')
          throw Error('Type WIPE ME to confirm.');
        await bridge('wipeVault', { confirm: data['wipe-phrase'], revision });
        applyTheme('blue');
        await update();
        closeModal();
        changePage('vault');
        toast('Vault removed from this device.');
      },
    });
    const phrase = $('wipe-phrase');
    const submit = $('dialog-submit');
    if (submit) {
      submit.classList.remove('primary');
      submit.classList.add('danger');
      submit.disabled = true;
    }
    const sync = () => {
      if (submit && phrase) submit.disabled = phrase.value !== 'WIPE ME';
    };
    phrase?.addEventListener('input', sync);
  }
  function hardware(operation) {
    const removing = operation === 'disableHardware';
    const unlocking = operation === 'unlockHardware';
    modal({
      title: removing ? 'Remove biometric unlock' : unlocking ? 'Unlock with biometrics' : 'Set up biometric unlock',
      body: removing ? passwordFields(false) : '',
      confirm: removing ? 'Remove biometric unlock' : 'Verify with Android',
      submit: async (data) => {
        await bridge(operation, removing ? {password: data.password} : {});
        await update();
        closeModal();
        toast(removing ? 'Biometric unlock removed.' : unlocking ? 'Vault unlocked.' : 'Biometric unlock enabled.');
      },
    });
  }
  function keyDetails(id) {
    const k = keyById(id);
    if (!k) return;
    detailId = id;
    const own = vault.identities.some((i) => i.id === id);
    modal({
      title: k.name,
      description: own
        ? k.active === false
          ? 'Revoked. It can still open older files until you delete it.'
          : 'Compare this safety code with anyone who adds you.'
        : 'Compare this safety code with them.',
      body:
        '<span class="field-label">Safety code</span><code class="fingerprint">' +
        esc(k.fingerprint || k.id) +
        '</code><div id="detail-actions">' +
        btn('copy-fingerprint', 'Copy safety code', 'copy') +
        btn('show-qr', 'Share as QR', 'qr') +
        btn('share-text', 'Share as text', 'text') +
        btn('export-public', 'Save public key', 'download') +
        (own
          ? btn('backup-key', 'Save a copy of this key', 'archive') +
            (k.active !== false
              ? btn('rotate-key', 'Rotate key', 'rotate') +
                btn('revoke-key', 'Revoke key', 'ban')
              : '') +
            btn('delete-identity', 'Delete key', 'trash', 'danger')
          : btn('rename-contact', 'Rename contact', 'sign') +
            btn('remove-contact', 'Delete contact', 'trash', 'danger')) +
        '</div>',
    });
  }
  async function showQR() {
    const source = $('dialog-form');
    const value = await bridge('showQR', { id: detailId });
    if (source !== $('dialog-form') || !dialog.open || !vault.unlocked) return;
    const images = value?.images || [];
    if (
      !Array.isArray(images) ||
      !images.length ||
      !images.every(
        (s) =>
          typeof s === 'string' &&
          /^data:image\/(?:png|svg\+xml);base64,[\dA-Za-z+/=]+$/u.test(s),
      )
    )
      throw Error('Unable to display the public-key QR set.');
    await Promise.all(images.map((src) => new Promise((resolve) => {
      const image = new Image();
      image.onload = image.onerror = () => resolve();
      image.src = src;
    })));
    if (source !== $('dialog-form') || !dialog.open || !vault.unlocked) return;
    const interval = Number(value?.interval);
    modal({
      title: 'Public-key QR codes',
      description:
        images.length +
        (images.length === 1 ? ' code. ' : ' codes. ') +
        'Leave this playing until every code is read.',
      wide: true,
      body:
        '<div class="qr-frame"><img class="qr-image" id="qr-image" alt="Public key QR"></div>' +
        '<progress class="qr-progress" id="qr-progress" value="1" max="' +
        images.length +
        '" aria-label="QR playback"></progress><div class="qr-step">' +
        btn('qr-prev', 'Previous', null) +
        '<span id="qr-number"></span>' +
        btn('qr-next', 'Next', null) +
        '</div><div class="qr-playback">' + btn('qr-play', 'Pause', null, 'link-btn') + '</div>',
    });
    qrPages = images;
    qrInterval = interval >= 180 && interval <= 700 ? interval : 280;
    qrPlaying = qrPages.length > 1 && !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    drawQR();
    updateQrPlayback();
  }
  async function shareText() {
    const source = $('dialog-form');
    const value = await bridge('publicText', { id: detailId });
    if (source !== $('dialog-form') || !dialog.open || !vault.unlocked) return;
    const text = value && value.text;
    if (
      typeof text !== 'string' ||
      !text ||
      text.length > 16384 ||
      /[^\n\r\t\x20-\x7e]/u.test(text)
    )
      throw Error('Unable to show this public key.');
    modal({
      title: 'Public key text',
      wide: true,
      body:
        '<label class="field-label" for="public-key-text">Public key</label>' +
        '<textarea id="public-key-text" class="input key-text" readonly spellcheck="false" aria-label="Public key"></textarea>' +
        '<div class="btn-row key-text-actions">' +
        btn('copy-public-text', 'Copy public key', 'copy') +
        '</div>',
    });
    const box = $('public-key-text');
    if (box) box.value = text;
  }
  function drawQR() {
    if (!$('qr-image')) return;
    $('qr-image').src = qrPages[qrPage];
    $('qr-image').alt = 'Public key QR, part ' + (qrPage + 1) + ' of ' + qrPages.length;
    $('qr-number').textContent = qrPage + 1 + ' of ' + qrPages.length;
    $('qr-prev').disabled = qrPages.length < 2;
    $('qr-next').disabled = qrPages.length < 2;
    const bar = $('qr-progress');
    if (bar) {
      bar.max = qrPages.length;
      bar.value = qrPage + 1;
    }
  }
  function updateQrPlayback() {
    clearTimeout(qrTimer);
    qrTimer = 0;
    const play = $('qr-play');
    if (!play || !qrPages.length) return;
    play.disabled = qrPages.length < 2;
    play.textContent = qrPlaying ? 'Pause' : 'Play';
    play.setAttribute('aria-label', qrPlaying ? 'Pause QR sequence' : 'Play QR sequence');
    if (!(qrPlaying && !document.hidden && qrPages.length > 1)) return;
    const hold = qrInterval;
    qrTimer = setTimeout(() => {
      qrTimer = 0;
      if (!qrPlaying || document.hidden || !$('qr-image') || qrPages.length < 2) return;
      qrPage = (qrPage + 1) % qrPages.length;
      drawQR();
      updateQrPlayback();
    }, hold);
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && qrScanner?.active)
      qrScanner.stop('Camera paused. Start it again to continue.');
    updateQrPlayback();
  });
  window.addEventListener('pagehide', clearQr);
  function renameContact() {
    const k = keyById(detailId);
    if (!k) return;
    modal({
      title: 'Rename contact',
      body: field(
        'name',
        'Contact name',
        'text',
        'required maxlength="100" autocomplete="off" value="' +
          esc(k.name) +
          '"',
      ),
      confirm: 'Save name',
      submit: async (data) => {
        await bridge('renameContact', { id: k.id, name: data.name.trim() });
        await update();
        closeModal();
        toast('Contact renamed.');
      },
    });
  }
  function confirmKey(op) {
    const k = keyById(detailId);
    if (!k) return;
    const copy = {
      rotateKey: {
        title: 'Rotate this key?',
        description:
          'Make a new key for ' +
          k.name +
          '. The old key stays so you can still open older files. Share the new public key with your contacts.',
        confirm: 'Rotate key',
        toast: 'Key rotated. Share the new public key.',
      },
      revokeKey: {
        title: 'Revoke this key?',
        description:
          'Stop using ' +
          k.name +
          ' for new encryption. It stays in this vault so you can still open older files until you delete it.',
        confirm: 'Revoke key',
        toast: 'Key revoked.',
      },
      deleteIdentity: {
        title: 'Delete this key?',
        description:
          'Remove ' +
          k.name +
          ' from this vault. You will not be able to open files for this key here unless you import it again.',
        confirm: 'Delete key',
        toast: 'Key deleted.',
      },
      removeContact: {
        title: 'Delete this contact?',
        description: 'Remove ' + k.name + ' from your local address book.',
        confirm: 'Delete contact',
        toast: 'Contact deleted.',
      },
    };
    const spec = copy[op];
    if (!spec) return;
    modal({
      title: spec.title,
      description: spec.description,
      confirm: spec.confirm,
      submit: async () => {
        await bridge(op, { id: k.id });
        await update();
        const allowed = new Set([
          ...activeKeys().map((row) => row.id),
          ...vault.contacts.map((row) => row.id),
        ]);
        draft.encrypt.recipients = draft.encrypt.recipients.filter((id) =>
          allowed.has(id),
        );
        if (
          draft.encrypt.signer &&
          !activeKeys().some((row) => row.id === draft.encrypt.signer)
        ) {
          draft.encrypt.signed = false;
          draft.encrypt.signer = '';
        }
        closeModal();
        render();
        toast(spec.toast);
      },
    });
    if (op === 'deleteIdentity' || op === 'removeContact') {
      const submit = $('dialog-submit');
      if (submit) {
        submit.classList.remove('primary');
        submit.classList.add('danger');
      }
    }
  }
  function attachShared(which) {
    const source = incomingShare;
    incomingShare = null;
    closeModal();
    if (!source?.token || (which !== 'encrypt' && which !== 'decrypt')) return;
    page = which;
    const d = draft[which];
    d.mode = 'file';
    d.input = source;
    d.text = '';
    d.result = null;
    d.error = '';
    if (which === 'encrypt') d.shredOriginal = false;
    render();
    $('workspace')?.focus();
    window.scrollTo(0, 0);
  }
  function offerSharedFile(source) {
    if (!source?.token || source.kind === 'folder') {
      toast(
        source?.kind === 'folder'
          ? 'Choose a file or text. Folder encryption is not available.'
          : 'That shared file could not be opened.',
      );
      return;
    }
    incomingShare = source;
    const detail = [source.name || 'Shared file', sizeLabel(source.size)]
      .filter(Boolean)
      .join(' · ');
    modal({
      title: 'Encrypt or decrypt?',
      description: detail,
      body:
        '<div class="btn-row share-choice">' +
        btn('share-encrypt', 'Encrypt', 'encrypt', 'primary') +
        btn('share-decrypt', 'Decrypt', 'decrypt') +
        '</div>',
      focus: '#share-encrypt',
    });
  }
  async function pickSource() {
    const op = page, d = draft[op], mode = d.mode;
    const data = await bridge('pickInput', { mode: op === 'decrypt' ? 'archive' : mode });
    if (data && d === draft[op] && mode === d.mode) {
      d.input = data;
      d.error = '';
      d.result = null;
      if (op === 'encrypt') d.shredOriginal = false;
      render();
    }
  }
  async function run() {
    if (job) return;
    const op = page,
      enc = op === 'encrypt',
      d = draft[op];
    d.error = '';
    if (!vault.unlocked) {
      gate();
      return;
    }
    if (d.mode === 'text' && !d.text.length) {
      d.error = enc
        ? 'Enter a message to encrypt.'
        : 'Paste encrypted text to decrypt.';
      render();
      $('source-text').focus();
      return;
    }
    if (
      enc &&
      d.mode === 'text' &&
      (d.text.length > 1048576 ||
        new TextEncoder().encode(d.text).length > 1048576)
    ) {
      d.error =
        'Text supports up to 1 MiB. Choose File to encrypt larger content.';
      render();
      $('mode-file').focus();
      return;
    }
    if (d.mode !== 'text' && !d.input) {
      d.error = 'Choose a source ' + (enc ? d.mode : 'archive') + ' first.';
      render();
      $('pick-input').focus();
      return;
    }
    if (enc && !d.recipients.length) {
      pickRecipients();
      return;
    }
    if (enc && d.signed && !d.signer) {
      d.error = 'Choose a signing identity.';
      render();
      return;
    }
    d.result = null;
    job = {
      percent: null,
      message: enc ? 'Encrypting…' : 'Decrypting…',
    };
    render();
    $('outcome')?.scrollIntoView({ block: 'nearest' });
    try {
      const data = {
        mode: d.mode,
        text: d.mode === 'text' ? d.text : '',
        token: d.mode !== 'text' ? d.input?.token : null,
      };
      if (enc) {
        data.recipientIds = d.recipients;
        data.signerId = d.signed ? d.signer : null;
        data.shredOriginal = d.mode === 'file' && !!d.shredOriginal;
      } else {
        data.privateKeyId = d.privateKeyId;
      }
      const result = await bridge(op, data);
      if (d !== draft[op]) return;
      if (result) {
        d.result = result;
      } else toast('Operation canceled.');
    } catch (e) {
      if (d === draft[op]) d.error = e.message;
    } finally {
      if (enc && d === draft[op]) d.shredOriginal = false;
      job = null;
      render();
      if (d === draft[op]) {
        $('result-heading')?.focus({ preventScroll: true });
        $('outcome')?.scrollIntoView({ block: d.result ? 'start' : 'nearest' });
      }
    }
  }
  async function handleClick(e) {
    const target = e.target.closest('button');
    if (!target || target.disabled) return;
    const id = target.id,
      ds = target.dataset;
    if (job && target.closest('.work-panel')) return;
    if (ds.passwordToggle) {
      const input = $(ds.passwordToggle);
      if (!input) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      target.setAttribute('aria-pressed', show ? 'true' : 'false');
      target.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      target.textContent = show ? 'Hide' : 'Show';
      return;
    }
    if (ds.nav) {
      changePage(ds.nav);
      return;
    }
    if (ds.accent) {
      if (job || !vault.unlocked || ds.accent === vault.accent) return;
      const picker = target.closest('.accent-picker');
      if (picker.getAttribute('aria-busy') === 'true') return;
      picker.setAttribute('aria-busy', 'true');
      try {
        await bridge('setAccent', { accent: ds.accent });
        await update();
      } finally {
        picker.removeAttribute('aria-busy');
      }
      return;
    }
    if (ds.mode) {
      const d = draft[page];
      if (d.mode === ds.mode) return;
      d.mode = ds.mode;
      d.input = null;
      d.result = null;
      d.error = '';
      if (page === 'encrypt') d.shredOriginal = false;
      render();
      $('mode-' + ds.mode)?.focus();
      return;
    }
    if (ds.removeRecipient) {
      draft.encrypt.recipients = draft.encrypt.recipients.filter(
        (k) => k !== ds.removeRecipient,
      );
      draft.encrypt.result = null;
      render();
      return;
    }
    if (ds.detail) {
      keyDetails(ds.detail);
      return;
    }
    if (id === 'dialog-submit') return;
    switch (id) {
      case 'dialog-close':
      case 'dialog-cancel':
        await cancelModal();
        break;
      case 'help':
        safety();
        break;
      case 'vault-status':
        changePage('vault');
        break;
      case 'pick-private-key':
        pickPrivateKey();
        break;
      case 'pick-recipients':
        pickRecipients();
        break;
      case 'create-vault':
      case 'unlock-vault':
        gate();
        break;
      case 'generate-key':
        generate();
        break;
      case 'setup-share-key':
        closeModal();
        if (pendingSetupId) keyDetails(pendingSetupId);
        break;
      case 'setup-add-contact':
        closeModal();
        changePage('contacts');
        addContact();
        break;
      case 'setup-goto-encrypt':
        closeModal();
        changePage('encrypt');
        break;
      case 'new-key-from-picker':
        closeModal();
        changePage('vault');
        generate();
        break;
      case 'new-contact-from-picker':
        closeModal();
        changePage('contacts');
        addContact();
        break;
      case 'add-contact':
        addContact();
        break;
      case 'add-contact-qr':
        addContact(true, $('name')?.value);
        break;
      case 'add-contact-file':
        addContact(false, $('name')?.value);
        break;
      case 'add-contact-text':
        pastePublic($('name')?.value);
        break;
      case 'export-backup':
        backup('exportBackup');
        break;
      case 'import-backup':
      case 'restore-instead':
        backup('importBackup');
        break;
      case 'import-identity-backup':
        backup('importIdentityBackup');
        break;
      case 'import-private':
        importKey();
        break;
      case 'backup-key':
        backup('exportIdentityBackup', detailId);
        break;
      case 'check-hardware':
        target.disabled = true;
        try {
          await update();
          toast(
            vault.hardware?.available
              ? 'Biometric unlock is available.'
              : vault.hardware?.reason ||
                  'Biometric unlock is unavailable.',
          );
        } finally {
          if (target.isConnected) target.disabled = false;
        }
        break;
      case 'enroll-hardware':
        hardware('enrollHardware');
        break;
      case 'unlock-hardware':
      case 'hardware-instead':
        hardware('unlockHardware');
        break;
      case 'disable-hardware':
        hardware('disableHardware');
        break;
      case 'lock-vault':
        await bridge('lockVault');
        await update();
        toast('Vault locked.');
        break;
      case 'wipe-vault':
        wipeDatabase();
        break;
      case 'pick-input':
        await pickSource();
        break;
      case 'share-encrypt':
        attachShared('encrypt');
        break;
      case 'share-decrypt':
        attachShared('decrypt');
        break;
      case 'run-action':
        await run();
        break;
      case 'cancel-job':
        await bridge('cancel');
        break;
      case 'copy-result':
        await bridge('copy', { text: draft[page].result.text });
        toast('Copied. Clears after 45 seconds.');
        break;
      case 'save-result': {
        const saved = await bridge('saveText', {
          text: draft[page].result.text,
          encrypted: page === 'encrypt',
        });
        if (saved !== null) toast('Text saved.');
        break;
      }
      case 'copy-fingerprint': {
        const k = keyById(detailId);
        if (k) {
          await bridge('copy', { text: k.fingerprint || k.id });
          toast('Safety code copied.');
        }
        break;
      }
      case 'show-qr':
        await showQR();
        break;
      case 'share-text':
        await shareText();
        break;
      case 'copy-public-text': {
        const text = $('public-key-text')?.value;
        if (!text) throw Error('Unable to copy this public key.');
        await bridge('copy', { text });
        toast('Public key copied.');
        break;
      }
      case 'qr-prev':
        qrPlaying = false;
        qrPage = (qrPage + qrPages.length - 1) % qrPages.length;
        drawQR();
        updateQrPlayback();
        break;
      case 'qr-next':
        qrPlaying = false;
        qrPage = (qrPage + 1) % qrPages.length;
        drawQR();
        updateQrPlayback();
        break;
      case 'qr-play':
        qrPlaying = !qrPlaying;
        updateQrPlayback();
        break;
      case 'export-public':
        if ((await bridge('exportPublic', { id: detailId })) !== null)
          toast('Public key exported.');
        break;
      case 'rename-contact':
        renameContact();
        break;
      case 'rotate-key':
        confirmKey('rotateKey');
        break;
      case 'revoke-key':
        confirmKey('revokeKey');
        break;
      case 'delete-identity':
        confirmKey('deleteIdentity');
        break;
      case 'remove-contact':
        confirmKey('removeContact');
        break;
    }
  }
  document.addEventListener('click', (e) => {
    void handleClick(e).catch((err) => {
      if (dialog.open && $('dialog-error'))
        $('dialog-error').textContent = err.message;
      else if (draft[page]) {
        draft[page].error = err.message;
        render();
      } else toast(err.message);
    });
  });
  document.addEventListener('input', (e) => {
    if (job) return;
    if (e.target.id === 'source-text') {
      const d = draft[page];
      d.text = e.target.value;
      setCount();
      if (d.result || d.error) {
        d.result = null;
        d.error = '';
        $('outcome').textContent = '';
      }
    }
    if (e.target.id === 'contact-search') {
      contactSearch = e.target.value;
      updateContactList();
    }
  });
  document.addEventListener('change', (e) => {
    if (job) return;
    if (e.target.id === 'sign-archive') {
      const d = draft.encrypt;
      if (!e.target.checked) {
        d.signed = false;
        d.result = null;
        render();
        return;
      }
      if (!vault.unlocked) {
        e.target.checked = false;
        gate();
        return;
      }
      if (!activeKeys().length) {
        e.target.checked = false;
        modal({
          title: 'Make a signing key',
          body: btn('new-key-from-picker', 'Make my key', 'key', 'primary'),
        });
        return;
      }
      d.signed = true;
      d.signer =
        activeKeys().find((k) => k.id === d.signer)?.id || activeKeys()[0].id;
      d.result = null;
      render();
    }
    if (e.target.id === 'signer') {
      draft.encrypt.signer = e.target.value;
      draft.encrypt.result = null;
      $('outcome').textContent = '';
    }
    if (e.target.id === 'shred-original') {
      draft.encrypt.shredOriginal = !!e.target.checked;
      draft.encrypt.result = null;
    }
  });
  // Keyboard copy and cut use the same expiring native clipboard as the Copy button.
  function copySelection(event) {
    if (!event.isTrusted) return;
    event.preventDefault();
    const el = document.activeElement;
    const edit =
      el instanceof HTMLTextAreaElement || el instanceof HTMLInputElement;
    if (edit && el.type === 'password') return;
    const start = edit ? el.selectionStart : null,
      end = edit ? el.selectionEnd : null;
    const value = edit ? el.value : '';
    const selected =
      edit && start !== null
        ? value.slice(start, end)
        : String(window.getSelection() || '');
    if (!selected) return;
    bridge('copy', { text: selected })
      .then(() => {
        if (
          event.type === 'cut' &&
          edit &&
          !el.readOnly &&
          !el.disabled &&
          el.isConnected &&
          el.value === value &&
          el.selectionStart === start &&
          el.selectionEnd === end
        ) {
          el.setRangeText('', start, end, 'start');
          el.dispatchEvent(new Event('input', { bubbles: true }));
        }
        toast('Copied. Clears after 45 seconds.');
      })
      .catch((error) => toast(error.message));
  }
  document.addEventListener('copy', copySelection);
  document.addEventListener('cut', copySelection);
  const touch = (e) => {
    if (!e.isTrusted || !vault.unlocked || Date.now() - lastTouch < 2000)
      return;
    lastTouch = Date.now();
    void bridge('touch').catch(() => {});
  };
  document.addEventListener('keydown', touch, true);
  document.addEventListener('pointerdown', touch, true);
  window.addEventListener('stillseal:lock', () => {
    draft = { encrypt: fresh(), decrypt: fresh() };
    closeModal();
    contactSearch = '';
    detailId = '';
    job = null;
    clearTimeout(toastTimer);
    $('notice').textContent = '';
    $('notice').classList.remove('show');
    window.getSelection()?.removeAllRanges();
    setState({ ...vault, locked: true, unlocked: false, contacts: [], identities: [] });
    render();
  });

  window.stillsealBack = () => {
    if (dialog.open) {
      void cancelModal().catch(error => toast(error.message));
      return true;
    }
    if (job) {
      toast('Use Cancel to stop the current operation.');
      return true;
    }
    if (page !== 'encrypt') {
      changePage('encrypt');
      return true;
    }
    return false;
  };
  window.addEventListener('stillseal:state', (e) => setState(e.detail));
  window.addEventListener('stillseal:progress', (e) => {
    if (!job) return;
    const { message, percent } = e.detail;
    job.message = message || job.message;
    if (percent === null || percent === undefined || percent < 0) {
      job.percent = null;
    } else if (Number.isFinite(percent)) {
      job.percent = Math.max(0, Math.min(100, percent));
    }
    const p = $('job-progress'),
      m = $('progress-message');
    if (p) {
      if (job.percent === null) p.removeAttribute('value');
      else p.value = job.percent;
    }
    if (m) m.textContent = job.message;
  });
  window.addEventListener('stillseal:drop', (e) => {
    const source = e.detail;
    const shared = window.StillsealAndroid?.takeShareMark?.() === true;
    if (source?.error) {
      toast(source.error);
      return;
    }
    if (!source?.token) return;
    if (shared) {
      if (job) {
        toast('Finish the current operation before opening a shared file.');
        return;
      }
      offerSharedFile(source);
      return;
    }
    if (job || dialog.open) return;
    const isArchive =
      source.kind === 'archive' ||
      String(source.name).toLowerCase().endsWith('.mla');
    if (page !== 'encrypt' && page !== 'decrypt')
      page = isArchive ? 'decrypt' : 'encrypt';
    const d = draft[page];
    if (source.kind === 'folder') {
      toast('Choose a file or text. Folder encryption is not available.');
      return;
    }
    d.mode = 'file';
    d.input = source;
    d.result = null;
    d.error = '';
    if (page === 'encrypt') d.shredOriginal = false;
    render();
  });
  render();
  window.StillsealAndroid?.consumeShare?.();
  update().catch((e) => {
    if (draft[page]) {
      draft[page].error = e.message;
      render();
    } else toast(e.message);
  });
})();
