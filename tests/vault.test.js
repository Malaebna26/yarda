const assert = require('assert');
const V = require('../www/js/vault.js');

class MemStore {
  constructor() { this.m = new Map(); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
  removeItem(k) { this.m.delete(k); }
}

(async () => {
  const s = new MemStore();
  assert.strictEqual(V.hasVault(s), false);
  assert.strictEqual(V.isValidPin('12'), false);
  assert.strictEqual(V.isValidPin('1234'), false, '4 أرقام لا تكفي');
  assert.strictEqual(V.isValidPin('123456'), true);
  assert.strictEqual(V.isValidPin('12a4'), false);

  // إنشاء قفل وكتابة بيانات
  const key = await V.setup(s, '246813');
  const secret = { classes: [{ name: '1 متوسط1', students: [{ name: 'أحمد علي' }] }] };
  await V.writeBundle(s, key, secret);
  // البيانات في التخزين مشفرة: لا يظهر فيها اسم التلميذ
  assert.ok(!s.getItem(V.BLOB).includes('أحمد'), 'الاسم يجب ألا يظهر بنص واضح');

  // فتح بالرمز الصحيح واسترجاع البيانات
  const k2 = await V.unlock(s, '246813', 0);
  assert.deepStrictEqual(await V.readBundle(s, k2), secret);

  // رمز خاطئ: رسالة خطأ ثم تأخير بعد 5 محاولات
  let now = 1000;
  for (let i = 0; i < 4; i++) {
    await assert.rejects(V.unlock(s, '0000', now), /غير صحيح/);
  }
  await assert.rejects(V.unlock(s, '0000', now), /غير صحيح/);      // المحاولة الخامسة
  await assert.rejects(V.unlock(s, '246813', now + 1000), /محاولات كثيرة/); // حتى الرمز الصحيح محجوب أثناء التأخير
  const k3 = await V.unlock(s, '246813', now + 31000);                   // بعد 30 ثانية يُسمح
  assert.ok(k3);

  // المحاولات الخاطئة لا تكشف البيانات
  const other = new MemStore();
  const kOther = await V.setup(other, '111111');
  await V.writeBundle(other, kOther, { x: 1 });
  other.setItem(V.META, s.getItem(V.META));                            // خلط الرمز مع بيانات أخرى
  await assert.rejects(V.unlock(other, '111111', 0));

  // نسيان الرمز: الحذف يترك البيانات غير قابلة للقراءة
  V.wipe(s);
  assert.strictEqual(V.hasVault(s), false);
  console.log('✔ اختبارات التشفير والقفل نجحت');
})().catch(e => { console.error('✖', e); process.exit(1); });
