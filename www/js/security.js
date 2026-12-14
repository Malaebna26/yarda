/* وحدة أمنية صغيرة قابلة للاختبار */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.Security = api;
})(typeof self !== 'undefined' ? self : globalThis, function () {
  'use strict';

  /*
   * عنوان الخادم يُرسَل إليه مفتاح API، لذلك لا يُقبل إلا:
   *  - https:// لأي مضيف
   *  - http:// فقط للمضيف المحلي (للتجربة على الحاسوب)
   * ويُرفض أي شيء آخر (بما فيه javascript: و data: و عناوين بلا بروتوكول).
   */
  function isSafeSyncUrl(raw) {
    let u;
    try { u = new URL(String(raw || '').trim()); } catch (_) { return false; }
    if (u.username || u.password) return false;           // لا بيانات اعتماد داخل الرابط
    if (u.protocol === 'https:') return true;
    if (u.protocol === 'http:' && /^(localhost|127\.0\.0\.1)$/.test(u.hostname)) return true;
    return false;
  }

  // تحقق من مفتاح API: طول معقول وبلا مسافات أو محارف تحكم
  function isPlausibleKey(k) {
    return typeof k === 'string' && k.length >= 24 && k.length <= 256 && /^[\x21-\x7E]+$/.test(k);
  }

  return { isSafeSyncUrl, isPlausibleKey };
});
