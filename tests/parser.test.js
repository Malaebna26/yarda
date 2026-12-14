// اختبارات المستورد: تشغّل بـ `npm test` (لا تحتاج مكتبات خارجية)
const assert = require('assert');
const P = require('../www/js/parser.js');

// 1) قالب فارغ بسيط
let r = P.parse([
  ['قوائم تلاميذ قسم 1 متوسط1'], [],
  ['معيد', 'الجنس', 'تاريخ الميلاد', 'اللقب و الاسم', 'الرقم'],
  ['لا', 'ذكر', '01/01/2013', 'أحمد علي', 1],
  ['نعم', 'أنثى', 41000, 'فاطمة زهراء', 2],
]);
assert.strictEqual(r.classes.length, 1);
assert.strictEqual(r.classes[0].name, '1 متوسط1');
assert.strictEqual(r.classes[0].students.length, 2);
assert.strictEqual(r.classes[0].students[1].repeat, true);
assert.strictEqual(r.classes[0].students[1].birth, P.excelDate(41000));

// 2) تخطيط جدولين متجاورين مع صفوف ملخص وتذييل (مثل الملف الرسمي)
const grid = [];
const W = 30;
const blank = () => Array(W).fill('');
const put = (row, col, v) => { grid[row] = grid[row] || blank(); grid[row][col] = v; };
put(0, 6, 'قوائم تلاميذ قسم  3 متوسط2');
put(2, 0, 'معيد'); put(2, 3, 'الجنس'); put(2, 4, 'تاريخ الميلاد'); put(2, 7, 'اللقب و الاسم'); put(2, 14, 'الرقم');
put(2, 18, 'معيد'); put(2, 19, 'الجنس'); put(2, 20, 'تاريخ الميلاد'); put(2, 25, 'اللقب و الاسم'); put(2, 27, 'الرقم');
put(3, 7, 'جدد'); put(3, 0, 'لا');           // صف ملخص يجب تجاهله
put(4, 7, 'سعيد يوسف'); put(4, 3, 'ذكر'); put(4, 14, '1');
put(4, 25, 'بن علي ليلى'); put(4, 19, 'أنثى'); put(4, 27, '2');
put(5, 7, 'خالد'); put(5, 14, '3');          // صف بدون تواريخ يجب أن يبقى
put(7, 1, 'تيارت في: 25-10-2026');          // تذييل
r = P.parse(grid);
assert.strictEqual(r.classes.length, 1, 'قسم واحد');
const names = r.classes[0].students.map(s => s.name);
assert.deepStrictEqual(names, ['سعيد يوسف', 'خالد', 'بن علي ليلى'].sort((a, b) => {
  const na = r.classes[0].students.find(s => s.name === a).num;
  const nb = r.classes[0].students.find(s => s.name === b).num;
  return na - nb;
}));
assert.strictEqual(r.classes[0].students.length, 3, 'تجاهل صفوف الملخص والتذييل');
assert.ok(r.classes[0].name.includes('3 متوسط2'));

// 3) ملف بلا ترويسة: يعيد قائمة عامة
r = P.parse([['محمد'], ['يوسف'], ['12'], ['']]);
assert.strictEqual(r.classes[0].students.length, 2);

// 4) ملف فارغ
r = P.parse([]);
assert.strictEqual(r.classes.length, 0);

console.log('✔ كل اختبارات المستورد نجحت');
