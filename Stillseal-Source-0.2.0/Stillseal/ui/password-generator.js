/* Loaded by the locally packaged UI. No storage or network access. */
(() => {
  'use strict';

  const characters = Object.freeze({
    lowercase: 'abcdefghijklmnopqrstuvwxyz',
    uppercase: 'ABCDEFGHIJKLMNOPQRSTUVWXYZ',
    digits: '0123456789',
    symbols: '!@#$%^&*()-_=+[]{};:,.?/',
  });

  function generate(length, groups) {
    if (!Number.isInteger(length) || length < 12 || length > 128)
      throw new RangeError('Choose a password length from 12 to 128.');
    if (!Array.isArray(groups) || !groups.length || groups.length > 4 ||
        new Set(groups).size !== groups.length ||
        groups.some(key => typeof key !== 'string' || !Object.prototype.hasOwnProperty.call(characters, key)))
      throw new RangeError('Choose at least one valid character type.');
    if (!globalThis.crypto || typeof globalThis.crypto.getRandomValues !== 'function')
      throw new Error('Secure random generation is unavailable on this device.');

    const alphabets = groups.map(key => characters[key]);
    const alphabet = alphabets.join('');
    const limit = 256 - (256 % alphabet.length);
    const random = new Uint8Array(128);
    let pos = random.length;
    try {
      // Reject incomplete ranges and candidates missing a selected character type.
      // Every valid password of the requested length has equal probability.
      for (;;) {
        let password = '';
        while (password.length < length) {
          if (pos === random.length) {
            globalThis.crypto.getRandomValues(random);
            pos = 0;
          }
          const value = random[pos++];
          if (value < limit) password += alphabet[value % alphabet.length];
        }
        if (alphabets.every(set => Array.from(password).some(c => set.includes(c))))
          return password;
      }
    } finally {
      random.fill(0);
    }
  }

  Object.defineProperty(globalThis, 'StillsealPasswordGenerator', {
    value: Object.freeze({generate}),
  });
})();
