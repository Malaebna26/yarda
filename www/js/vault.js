/*
 * Vault: تشفير بيانات التلاميذ محليا برمز PIN.
 *  - المفتاح يُشتق من PIN بـ PBKDF2-SHA256 (310000 تكرار) وملح عشوائي.
 *  - البيانات تُشفّر بـ AES-256-GCM، ولا يُخزَّن المفتاح أبدا.
 *  - محاولات خاطئة متكررة تفرض تأخيرا متزايدا (ضد التخمين).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.Vault = api;
})(typeof self !== 'undefined' ? self : globalThis, function () {
  'use strict';

  const META = 'cs.vault.v1';
  const BLOB = 'cs.data.enc.v1';
  const ITER = 310000;
  const MAX_FREE_TRIES = 5;
  const enc = new TextEncoder(), dec = new TextDecoder();
  const crypto_ = (typeof crypto !== 'undefined' && crypto.subtle) ? crypto : globalThis.crypto;

  const b64 = u8 => { let s = ''; for (let i = 0; i < u8.length; i++) s += String.fromCharCode(u8[i]); return btoa(s); };
  const unb64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const rand = n => crypto_.getRandomValues(new Uint8Array(n));

  const isValidPin = pin => /^\d{6,8}$/.test(String(pin || ""));

  async function deriveKey(pin, salt, iter) {
    const base = await crypto_.subtle.importKey('raw', enc.encode(String(pin)), 'PBKDF2', false, ['deriveKey']);
    return crypto_.subtle.deriveKey(
      { name: 'PBKDF2', salt, iterations: iter, hash: 'SHA-256' },
      base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  }

  async function encryptJson(key, obj) {
    const iv = rand(12);
    const ct = await crypto_.subtle.encrypt({ name: 'AES-GCM', iv }, key, enc.encode(JSON.stringify(obj)));
    return { iv: b64(iv), ct: b64(new Uint8Array(ct)) };
  }
  async function decryptJson(key, blob) {
    const pt = await crypto_.subtle.decrypt({ name: 'AES-GCM', iv: unb64(blob.iv) }, key, unb64(blob.ct));
    return JSON.parse(dec.decode(pt));
  }

  const hasVault = store => !!store.getItem(META);
  const readMeta = store => JSON.parse(store.getItem(META));

  // إنشاء قفل جديد: يعيد المفتاح ليُستعمل في الجلسة الحالية
  async function setup(store, pin) {
    if (!isValidPin(pin)) throw new Error('الرمز يجب أن يكون من 6 إلى 8 أرقام');
    const salt = rand(16);
    const key = await deriveKey(pin, salt, ITER);
    const check = await encryptJson(key, { check: 'chronosprint' });
    store.setItem(META, JSON.stringify({ v: 1, iter: ITER, salt: b64(salt), fails: 0, until: 0, check }));
    return key;
  }

  // فتح القفل: يعيد المفتاح أو يرمي خطأ مع مدة الانتظار عند المحاولات الخاطئة
  async function unlock(store, pin, now = Date.now()) {
    const meta = readMeta(store);
    if (!meta) throw new Error('لا يوجد قفل مفعّل');
    if (meta.until && now < meta.until) {
      const sec = Math.ceil((meta.until - now) / 1000);
      throw new Error(`محاولات كثيرة. انتظر ${sec} ثانية`);
    }
    const key = await deriveKey(pin, unb64(meta.salt), meta.iter);
    try {
      const chk = await decryptJson(key, meta.check);
      if (chk.check !== 'chronosprint') throw new Error('bad');
    } catch (_) {
      const fails = (meta.fails || 0) + 1;
      const penalty = fails >= MAX_FREE_TRIES ? Math.min(30000 * 2 ** (fails - MAX_FREE_TRIES), 3600000) : 0;
      meta.fails = fails; meta.until = penalty ? now + penalty : 0;
      store.setItem(META, JSON.stringify(meta));
      throw new Error('الرمز غير صحيح');
    }
    meta.fails = 0; meta.until = 0;
    store.setItem(META, JSON.stringify(meta));
    return key;
  }

  async function writeBundle(store, key, obj) {
    store.setItem(BLOB, JSON.stringify(await encryptJson(key, obj)));
  }
  async function readBundle(store, key) {
    const raw = store.getItem(BLOB);
    return raw ? decryptJson(key, JSON.parse(raw)) : {};
  }

  // حذف كل شيء (نسيان الرمز): البيانات المشفرة تصبح غير قابلة للاسترجاع
  function wipe(store) {
    store.removeItem(META); store.removeItem(BLOB);
  }

  return { isValidPin, hasVault, setup, unlock, writeBundle, readBundle, wipe, META, BLOB };
});
