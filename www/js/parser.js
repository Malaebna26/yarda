/*
 * RosterParser: يقرأ قوائم التلاميذ من ملفات Excel الرسمية (بصيغة وزارة التربية)
 * ويدعم: عدة أقسام في ورقة واحدة، وجدولين متجاوران في كل قسم، وتواريخ Excel التسلسلية.
 * الدالة النقية parse(rows) تستقبل مصفوفة صفوف (من SheetJS sheet_to_json header:1)
 * وتعيد { classes: [{ name, students: [{num, name, gender, birth, repeat}] }], warnings: [] }
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.RosterParser = api;
})(typeof self !== 'undefined' ? self : globalThis, function () {
  'use strict';

  const clean = v => String(v ?? '').replace(/\s+/g, ' ').trim();
  const isInt = v => /^\d+$/.test(clean(v));

  const RE = {
    name:    /(اللقب.*الاسم|الاسم.*اللقب|^الاسم$|^اسم$|nom.*pr[eé]nom|nom et pr[eé]nom)/i,
    num:     /^(الرقم|رقم|n°|n|no)$/i,
    gender:  /^(الجنس|sexe)$/i,
    birth:   /(تاريخ الميلاد|date de naissance)/i,
    repeat:  /^(معيد|معيدة|redoublant)$/i,
    classT:  /قسم\s*(.+)$/,
    classHint: /قوائم|قسم|classe/,
    skipRow: /^(جدد|معيدين|الذكور|الإناث|مجموع|المجموع|total)$/i,
  };

  // تحويل رقم Excel التسلسلي إلى dd/mm/yyyy
  function excelDate(v) {
    const txt = clean(v);
    const n = Number(txt);
    if (txt && isFinite(n) && n > 20000 && n < 80000) {
      const d = new Date(Math.round((n - 25569) * 86400000));
      const p = x => String(x).padStart(2, '0');
      return `${p(d.getUTCDate())}/${p(d.getUTCMonth() + 1)}/${d.getUTCFullYear()}`;
    }
    return txt;
  }

  // أقرب عمود يحتوي على الترويسة المطلوبة (dir = -1 يساراً، +1 يميناً)
  function findNear(row, c, re, dir) {
    for (let k = 1; k <= 12; k++) {
      const i = c + dir * k;
      if (i < 0) break;
      if (re.test(clean(row[i]))) return i;
    }
    return -1;
  }

  // اسم القسم: نبحث عن عنوان "قوائم تلاميذ قسم ..." فوق الترويسة
  function findClassName(grid, r) {
    for (let rr = r; rr >= Math.max(0, r - 8); rr--) {
      for (const cell of grid[rr] || []) {
        const t = clean(cell);
        if (!RE.classHint.test(t)) continue;
        const m = t.match(RE.classT);
        if (m && clean(m[1])) return clean(m[1]);
      }
    }
    return null;
  }

  function parseBlocks(grid) {
    const headers = [];
    grid.forEach((row, r) => (row || []).forEach((v, c) => {
      const t = clean(v);
      if (t && t.length <= 30 && RE.name.test(t)) headers.push({ r, c });
    }));

    const classes = new Map();
    const warnings = [];

    headers.forEach(({ r, c }) => {
      const row = grid[r];
      const numC    = findNear(row, c, RE.num, +1);
      const genderC = findNear(row, c, RE.gender, -1);
      const birthC  = findNear(row, c, RE.birth, -1);
      const repC    = findNear(row, c, RE.repeat, -1);

      const endRow = headers.filter(h => h.r > r).map(h => h.r)[0] ?? grid.length;
      const className = findClassName(grid, r) || 'قسم غير مسمّى';
      if (!classes.has(className)) classes.set(className, { name: className, students: [] });
      const cls = classes.get(className);

      for (let rr = r + 1; rr < endRow; rr++) {
        const rowR = grid[rr] || [];
        const name = clean(rowR[c]);
        if (!name || isInt(name) || RE.skipRow.test(name)) continue;
        const numTxt = numC >= 0 ? clean(rowR[numC]) : '';
        if (numC >= 0 && !isInt(numTxt)) continue;
        cls.students.push({
          num: numC >= 0 ? Number(numTxt) : cls.students.length + 1,
          name,
          gender: genderC >= 0 ? clean(rowR[genderC]) : '',
          birth: birthC >= 0 ? excelDate(rowR[birthC]) : '',
          repeat: repC >= 0 ? clean(rowR[repC]) === 'نعم' : false,
        });
      }
    });

    return { classes, warnings };
  }

  // احتياط: ملف بسيط بعمود للأسماء دون ترويسة
  function parseSimple(grid) {
    const students = [];
    grid.forEach(row => {
      const name = clean((row || [])[0]);
      if (name && !isInt(name) && !RE.skipRow.test(name) && name.length > 1) {
        students.push({ num: students.length + 1, name, gender: '', birth: '', repeat: false });
      }
    });
    return students.length ? [{ name: 'قائمة عامة', students }] : [];
  }

  function parse(rows) {
    const grid = (rows || []).map(r => Array.from(r || []));
    const warnings = [];
    let { classes } = parseBlocks(grid);
    let list = Array.from(classes.values());

    if (!list.length) list = parseSimple(grid);
    if (!list.length) return { classes: [], warnings: ['لم يتم العثور على أي تلاميذ في الورقة'] };

    list.forEach(cls => {
      cls.students.sort((a, b) => a.num - b.num);
      const nums = cls.students.map(s => s.num);
      const dup = nums.filter((n, i) => nums.indexOf(n) !== i);
      if (dup.length) warnings.push(`${cls.name}: أرقام مكررة ${[...new Set(dup)].join(', ')}`);
      const max = Math.max(0, ...nums);
      const missing = [];
      for (let i = 1; i <= max; i++) if (!nums.includes(i)) missing.push(i);
      if (missing.length) warnings.push(`${cls.name}: أرقام غير موجودة ${missing.join(', ')}`);
    });

    return { classes: list, warnings };
  }

  return { parse, excelDate };
});
