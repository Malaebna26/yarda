const assert = require('assert');
const S = require('../www/js/security.js');

// روابط مقبولة
assert.ok(S.isSafeSyncUrl('https://sync.example.dz'));
assert.ok(S.isSafeSyncUrl('https://sync.example.dz:8443/base'));
assert.ok(S.isSafeSyncUrl('http://localhost:8000'));
assert.ok(S.isSafeSyncUrl('http://127.0.0.1:8000'));

// روابط مرفوضة: غير مشفرة، أو بروتوكولات خطرة، أو بيانات اعتماد داخلية
for (const bad of [
  'http://sync.example.dz', 'http://192.168.1.10:8000', 'ftp://x.dz', 'javascript:alert(1)',
  'data:text/html,hi', 'https://user:pass@sync.example.dz', 'sync.example.dz', '', null, undefined,
]) assert.strictEqual(S.isSafeSyncUrl(bad), false, 'يجب رفض: ' + bad);

// مفاتيح
assert.ok(S.isPlausibleKey('a'.repeat(32)));
assert.strictEqual(S.isPlausibleKey('short'), false);
assert.strictEqual(S.isPlausibleKey('a'.repeat(30) + ' b'), false);   // لا مسافات
assert.strictEqual(S.isPlausibleKey('a'.repeat(30) + '\n'), false);   // لا محارف تحكم
assert.strictEqual(S.isPlausibleKey(12345678901234567890123456), false);

console.log('✔ اختبارات الأمان للعناوين والمفاتيح نجحت');
