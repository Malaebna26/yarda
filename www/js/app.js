/* ChronoSprint - منطق التطبيق الرئيسي */
(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const K = { classes: 'cs.classes.v2', races: 'cs.races.v2', session: 'cs.session.v2', settings: 'cs.settings.v2' };
  const load = (k, d) => { try { const v = JSON.parse(localStorage.getItem(k)); return v ?? d; } catch (_) { return d; } };
  const put = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (_) { toast('مساحة التخزين ممتلئة'); } };
  const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  let classes = load(K.classes, []);
  let races = load(K.races, []);
  let settings = Object.assign({ distance: 50, lineX: 50, sens: 5, lang: 'fr-FR' }, load(K.settings, {}));
  let session = load(K.session, null);       // {ci, distance, times{si:t}, inHeat{si:bool}, arrivals[{id,t}], selected}
  const arrPhoto = new Map();                 // id وصول -> صورة (ذاكرة فقط)
  const athPhoto = new Map();                 // رقم التلميذ (si) -> صورة (ذاكرة فقط)
  const race = { running: false, start: 0, raf: 0, lastStop: -1e9 };

  const saveSession = () => put(K.session, session);
  const saveSettings = () => put(K.settings, settings);
  const K_SYNCED = 'cs.synced.v1';

  /* ---------- المزامنة مع خادم المؤسسة ---------- */
  async function syncPending(manual) {
    const cfg = settings.sync || {};
    if (!cfg.url || !cfg.key) { if (manual) toast('أدخل عنوان الخادم والمفتاح أولا'); return; }
    if (!Security.isSafeSyncUrl(cfg.url)) { if (manual) toast('الرابط يجب أن يبدأ بـ https://'); return; }
    const base = cfg.url.replace(/\/+$/, '');
    const synced = new Set(load(K_SYNCED, []));
    let ok = 0, fail = 0;
    for (const rec of races) {
      if (synced.has(rec.id)) continue;
      try {
        const r = await fetch(base + '/api/races', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Api-Key': cfg.key },
          body: JSON.stringify(rec),
        });
        if (r.ok) { synced.add(rec.id); ok++; } else fail++;
      } catch (_) { fail++; break; }
    }
    put(K_SYNCED, [...synced]);
    const msg = fail ? `تمت مزامنة ${ok}، وفشل ${fail} (تحقق من الاتصال والمفتاح)` : `تمت مزامنة ${ok} سباق ✔`;
    if (manual || ok || fail) toast(msg, 3500);
    $('syncState').textContent = fail ? '⚠ مزامنة جزئية' : 'آخر مزامنة: ' + new Date().toLocaleTimeString('fr-FR');
    return { ok, fail };
  }

  /* ---------- أدوات واجهة ---------- */
  function toast(msg, ms = 2600) {
    const t = $('toast'); t.textContent = msg; t.classList.add('show');
    clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('show'), ms);
  }
  let AC = null;
  function beep(f = 880, ms = 180) {
    try {
      AC = AC || new (window.AudioContext || window.webkitAudioContext)();
      const o = AC.createOscillator(), g = AC.createGain();
      o.frequency.value = f; g.gain.value = 0.25;
      o.connect(g); g.connect(AC.destination); o.start(); o.stop(AC.currentTime + ms / 1000);
    } catch (_) {}
  }
  const vibrate = ms => { if (navigator.vibrate) navigator.vibrate(ms); };
  function flash() { const f = $('flash'); f.classList.add('on'); setTimeout(() => f.classList.remove('on'), 220); }
  function setStatus(txt, cls) { const s = $('raceStatus'); s.textContent = txt; s.className = 'pill ' + (cls || ''); }
  function show(id) {
    document.querySelectorAll('.screen').forEach(s => s.classList.toggle('active', s.id === id));
    window.scrollTo(0, 0);
  }

  /* ---------- الرئيسية ---------- */
  function renderHome() {
    const list = $('classList'); list.innerHTML = '';
    $('noClasses').style.display = classes.length ? 'none' : 'block';
    classes.forEach((c, ci) => {
      const boys = c.students.filter(s => s.gender === 'ذكر').length;
      const girls = c.students.filter(s => s.gender === 'أنثى').length;
      const b = document.createElement('button');
      b.className = 'class-card';
      b.innerHTML = `<div class="cc-name">${esc(c.name)}</div>
        <div class="cc-meta">${c.students.length} تلميذ · ${boys} ذكور · ${girls} إناث</div>
        <div class="cc-go">ابدأ السباق ←</div>`;
      b.onclick = () => openClass(ci);
      list.appendChild(b);
    });

    const hist = $('history'); hist.innerHTML = '';
    if (!races.length) hist.innerHTML = '<div class="empty">لم تُحفظ أي سباقات بعد</div>';
    races.slice(0, 30).forEach((r, i) => {
      const d = document.createElement('div'); d.className = 'hist-item';
      const top = r.results.slice(0, 3).map(x => `${x.rank}. ${esc(x.name)} (${x.time.toFixed(2)})`).join(' · ');
      d.innerHTML = `<div><b>${esc(r.className)}</b> · ${r.distance} م · <small>${new Date(r.date).toLocaleDateString('fr-FR')}</small></div>
        <div class="muted">${top}</div>
        <div class="row"><button class="btn small" data-x>📤 تصدير</button><button class="btn small ghost-d" data-d>حذف</button></div>`;
      d.querySelector('[data-x]').onclick = () => exportRecord(r);
      d.querySelector('[data-d]').onclick = () => {
        if (!confirm('حذف هذا السباق من السجل؟')) return;
        races.splice(i, 1); put(K.races, races); renderHome();
      };
      hist.appendChild(d);
    });
  }

  async function importFile(file) {
    if (typeof XLSX === 'undefined') throw new Error('مكتبة Excel غير محملة');
    const wb = XLSX.read(await file.arrayBuffer(), { type: 'array' });
    let found = [], warns = [];
    wb.SheetNames.forEach(n => {
      const rows = XLSX.utils.sheet_to_json(wb.Sheets[n], { header: 1, defval: '', raw: true });
      const r = RosterParser.parse(rows);
      found = found.concat(r.classes); warns = warns.concat(r.warnings);
    });
    if (!found.length) { alert('لم نجد تلاميذ في الملف.\nتأكد من وجود عمود "اللقب و الاسم" في الجدول.'); return; }
    found.forEach(nc => {
      const i = classes.findIndex(c => c.name === nc.name);
      if (i >= 0) classes[i] = nc; else classes.push(nc);
    });
    put(K.classes, classes);
    session = null; put(K.session, null);
    renderHome();
    toast(`تم استيراد ${found.length} قسم · ${found.reduce((a, c) => a + c.students.length, 0)} تلميذ ✔`, 3500);
    if (warns.length) setTimeout(() => alert('تنبيهات أثناء الاستيراد:\n' + warns.join('\n')), 400);
  }

  function downloadTemplate() {
    const rows = [
      ['قوائم تلاميذ قسم 1 متوسط1'], [],
      ['معيد', 'الجنس', 'تاريخ الميلاد', 'اللقب و الاسم', 'الرقم'],
      ['لا', 'ذكر', '01/01/2013', 'مثال أحمد', 1],
      ['لا', 'أنثى', '01/02/2013', 'مثال فاطمة', 2],
    ];
    const ws = XLSX.utils.aoa_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Liste');
    saveWorkbook(wb, 'template_eleves.xlsx');
  }

  /* ---------- الحصص والسباق ---------- */
  function newSession(ci) {
    const inHeat = {};
    classes[ci].students.forEach((_, si) => inHeat[si] = true);
    return { ci, distance: settings.distance, times: {}, inHeat, arrivals: [], selected: null, filter: 'all' };
  }
  function openClass(ci) {
    if (!session || session.ci !== ci) session = newSession(ci);
    session.distance = settings.distance;
    saveSession();
    show('race');
    renderRace();
    setStatus('جاهز');
    $('clock').textContent = '0.00';
  }
  function leaveRace() {
    stopRace();
    VoiceCommander.stop();
    FinishCamera.stop();
    $('btnCam').textContent = '📷 تشغيل الكاميرا';
    $('camMsg').style.display = 'flex';
    show('home');
    renderHome();
  }

  function matchesFilter(s, f) {
    if (f === 'boys') return s.gender === 'ذكر';
    if (f === 'girls') return s.gender === 'أنثى';
    if (f === 'repeat') return !!s.repeat;
    return true;
  }

  function printHtml(rec) {
    const rows = rec.results.map(r => `<tr><td>${r.rank}</td><td>${r.num}</td><td>${esc(r.name)}</td>
      <td>${esc(r.gender)}</td><td>${esc(r.birth)}</td><td>${r.time.toFixed(2)}</td></tr>`).join('');
    return `<h1>نتائج سباق ${rec.distance} م — ${esc(rec.className)}</h1>
      <p>التاريخ: ${new Date(rec.date).toLocaleDateString('fr-FR')}</p>
      <table><thead><tr><th>الترتيب</th><th>الرقم</th><th>اللقب و الاسم</th><th>الجنس</th><th>الميلاد</th><th>الزمن (ث)</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
  }

  function ranks() {
    const arr = Object.entries(session.times).map(([si, t]) => ({ si: +si, t })).sort((a, b) => a.t - b.t);
    const m = {};
    arr.forEach((x, i) => { m[x.si] = (i > 0 && arr[i - 1].t === x.t) ? m[arr[i - 1].si] : i + 1; });
    return m;
  }

  function renderRace() {
    const cls = classes[session.ci];
    if (!cls) return show('home');
    $('raceTitle').textContent = cls.name;
    $('raceSub').textContent = `${cls.students.length} تلميذ`;
    $('distance').value = session.distance;
    const rk = ranks();
    const tb = $('athletes'); tb.innerHTML = '';
    const filter = session.filter || 'all';
    $('filter').value = filter;
    cls.students.forEach((s, si) => {
      if (!matchesFilter(s, filter)) return;
      const t = session.times[si];
      const tr = document.createElement('tr');
      tr.dataset.si = si;
      if (t != null) tr.classList.add('done');
      else if (session.selected != null) tr.classList.add('armed');
      tr.innerHTML = `
        <td><input type="checkbox" ${session.inHeat[si] ? 'checked' : ''}></td>
        <td>${s.num}</td>
        <td class="nm">${esc(s.name)}${s.repeat ? ' <span class="tag">معيد</span>' : ''}</td>
        <td>${esc(s.gender)}</td><td>${esc(s.birth)}</td>
        <td class="tm">${t == null ? '—' : t.toFixed(2)}</td>
        <td class="rk">${rk[si] ?? '—'}</td>
        <td class="acts">${athPhoto.has(si) ? `<a href="${athPhoto.get(si)}" target="_blank">📷</a>` : ''}<button class="x" title="مسح الزمن">✖</button></td>`;
      tb.appendChild(tr);
    });
    const inHeat = Object.values(session.inHeat).filter(Boolean).length;
    $('countInfo').textContent = `(${inHeat} في الجولة · ${Object.keys(session.times).length} مسجّل)`;
    renderArrivals();
  }

  function renderArrivals() {
    const box = $('arrivals'); box.innerHTML = '';
    if (!session.arrivals.length) box.innerHTML = '<div class="empty small">لا توجد أزمنة وصول بعد</div>';
    session.arrivals.forEach((a, i) => {
      const d = document.createElement('div');
      d.className = 'arr' + (session.selected === a.id ? ' sel' : '');
      const ph = arrPhoto.get(a.id);
      d.innerHTML = `${ph ? `<img src="${ph}" alt="">` : '<div class="noimg">⏱</div>'}
        <div><b>${a.t.toFixed(2)} s</b><small>وصول #${i + 1}${session.selected === a.id ? ' · محدد' : ''}</small></div>`;
      d.onclick = () => { session.selected = session.selected === a.id ? null : a.id; saveSession(); renderRace(); };
      box.appendChild(d);
    });
    $('arrHint').textContent = session.selected != null
      ? 'اضغط الآن على اسم التلميذ لتعيين هذا الزمن'
      : 'اختر زمنا ثم اضغط اسم التلميذ، أو اضغط الاسم مباشرة لأقدم زمن';
  }

  function assign(si) {
    const arr = session.selected != null
      ? session.arrivals.find(a => a.id === session.selected)
      : session.arrivals[0];
    if (!arr) { vibrate(60); toast('لا توجد أزمنة وصول. سجّل الوصول أولا'); return; }
    session.times[si] = arr.t;
    if (arrPhoto.has(arr.id)) athPhoto.set(si, arrPhoto.get(arr.id));
    session.arrivals = session.arrivals.filter(a => a !== arr);
    session.selected = null;
    saveSession(); renderRace();
  }

  function startRace() {
    if (!session) return toast('اختر قسما أولا');
    if (race.running) return;
    if (!Object.values(session.inHeat).some(Boolean)) return toast('حدد التلاميذ المشاركين (✔)');
    race.running = true; race.start = performance.now();
    session.arrivals = []; session.selected = null; saveSession();
    setStatus('🏁 السباق جارٍ', 'run');
    beep(1000, 450); vibrate(200);
    $('btnGo').disabled = true; $('btnStop').disabled = false;
    tick(); renderArrivals();
  }
  function tick() {
    if (!race.running) return;
    $('clock').textContent = ((performance.now() - race.start) / 1000).toFixed(2);
    race.raf = requestAnimationFrame(tick);
  }
  function stopRace() {
    if (!race.running) return;
    race.running = false; race.lastStop = performance.now();
    cancelAnimationFrame(race.raf);
    beep(520, 300);
    setStatus('⏹ انتهى السباق · عيّن الأزمنة');
    $('btnGo').disabled = false; $('btnStop').disabled = true;
  }
  function registerArrival(now, photo) {
    if (!race.running) return;
    const a = { id: uid(), t: (now - race.start) / 1000 };
    session.arrivals.push(a);
    if (photo) arrPhoto.set(a.id, photo);
    flash(); beep(1400, 120); vibrate(120);
    saveSession(); renderArrivals();
  }

  /* ---------- السجل والتصدير ---------- */
  function buildRecord() {
    const cls = classes[session.ci], rk = ranks();
    const results = Object.entries(session.times).map(([si, t]) => ({ si: +si, t }))
      .sort((a, b) => a.t - b.t)
      .map(x => {
        const s = cls.students[x.si];
        return { rank: rk[x.si], num: s.num, name: s.name, gender: s.gender, birth: s.birth, time: x.t };
      });
    return { id: uid(), date: new Date().toISOString(), className: cls.name, distance: session.distance, results };
  }
  function saveRace() {
    const rec = buildRecord();
    if (!rec.results.length) return toast('لا توجد نتائج لحفظها');
    races.unshift(rec); races = races.slice(0, 100); put(K.races, races);
    toast('تم حفظ السباق في السجل ✔');
    syncPending(false);
  }

  function exportRecord(rec) {
    const rows = [
      ['نتائج سباق'],
      ['القسم', rec.className],
      ['المسافة (م)', rec.distance],
      ['التاريخ', new Date(rec.date).toLocaleDateString('fr-FR')],
      [],
      ['الترتيب', 'الرقم', 'اللقب و الاسم', 'الجنس', 'تاريخ الميلاد', 'الزمن (ث)'],
    ];
    rec.results.forEach(r => rows.push([r.rank, r.num, r.name, r.gender, r.birth, Number(r.time.toFixed(2))]));
    const ws = XLSX.utils.aoa_to_sheet(rows);
    ws['!cols'] = [{ wch: 10 }, { wch: 8 }, { wch: 30 }, { wch: 10 }, { wch: 14 }, { wch: 12 }];
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'النتائج');
    saveWorkbook(wb, `results_${rec.distance}m_${rec.date.slice(0, 10)}.xlsx`);
  }

  // على الهاتف: حفظ مؤقت ثم مشاركة (واتساب/بريد/Drive)، وفي المتصفح: تنزيل مباشر
  async function saveWorkbook(wb, filename) {
    try {
      const cap = window.Capacitor;
      const P = cap && cap.Plugins;
      if (cap && cap.isNativePlatform && cap.isNativePlatform() && P && P.Filesystem && P.Share) {
        const data = XLSX.write(wb, { bookType: 'xlsx', type: 'base64' });
        const r = await P.Filesystem.writeFile({ path: filename, data, directory: 'CACHE', recursive: true });
        await P.Share.share({ title: filename, url: r.uri, dialogTitle: 'مشاركة النتائج' });
      } else {
        XLSX.writeFile(wb, filename);
      }
    } catch (e) { alert('تعذر حفظ الملف: ' + (e.message || e)); }
  }

  /* ---------- ربط الأحداث ---------- */
  function bind() {
    $('fileInput').onchange = e => {
      const f = e.target.files[0]; e.target.value = '';
      if (f) importFile(f).catch(err => alert('تعذر قراءة الملف: ' + err.message));
    };
    $('btnTemplate').onclick = downloadTemplate;
    $('btnBack').onclick = leaveRace;
    $('syncUrl').value = (settings.sync || {}).url || '';
    $('syncKey').value = (settings.sync || {}).key || '';
    $('btnSaveSync').onclick = () => {
      const url = $('syncUrl').value.trim(), key = $('syncKey').value.trim();
      if (url && !Security.isSafeSyncUrl(url)) return toast('الرابط يجب أن يبدأ بـ https:// (أو localhost للتجربة)', 4000);
      if (key && !Security.isPlausibleKey(key)) return toast('المفتاح قصير جدا أو يحتوي محارف غير مسموحة', 4000);
      settings.sync = { url, key };
      saveSettings(); toast('تم حفظ إعدادات المزامنة ✔');
    };
    $('btnSyncNow').onclick = () => syncPending(true);

    $('distance').onchange = e => {
      settings.distance = +e.target.value; saveSettings();
      if (session) { session.distance = settings.distance; saveSession(); }
    };
    $('btnGo').onclick = startRace;
    $('btnStop').onclick = stopRace;
    $('btnManual').onclick = () => {
      if (!race.running) return toast('ابدأ السباق أولا');
      registerArrival(performance.now(), FinishCamera.snapshot());
    };

    $('btnVoice').onclick = async () => {
      if (VoiceCommander.isOn()) return VoiceCommander.stop();
      try { await VoiceCommander.start(settings.lang); }
      catch (e) { alert(e.message); }
    };
    $('lang').onchange = async e => {
      settings.lang = e.target.value; saveSettings();
      if (VoiceCommander.isOn()) { await VoiceCommander.stop(); VoiceCommander.start(settings.lang).catch(err => alert(err.message)); }
    };
    VoiceCommander.onState = on => {
      $('btnVoice').textContent = on ? '🎙 إيقاف الصوت' : '🎙 تشغيل الصوت';
      $('voiceState').textContent = on ? 'الأوامر الصوتية تعمل: Avant · Prêt · Partez' : 'الأوامر الصوتية متوقفة';
    };
    VoiceCommander.onError = msg => { $('voiceState').textContent = '⚠ ' + msg; };
    VoiceCommander.onCommand = cmd => {
      if (cmd === 'go') {
        if (!race.running && performance.now() - race.lastStop > 4000) { startRace(); $('voiceState').textContent = '🏁 انطلاق بالأمر الصوتي'; }
      } else if (!race.running) {
        setStatus(cmd === 'set' ? '⏳ على علاماتكم' : '✅ جاهز', 'idle');
      }
    };

    $('btnCam').onclick = async () => {
      if (FinishCamera.isRunning()) {
        FinishCamera.stop();
        $('btnCam').textContent = '📷 تشغيل الكاميرا'; $('camMsg').style.display = 'flex';
        return;
      }
      try {
        await FinishCamera.start($('video'));
        $('btnCam').textContent = '📷 إيقاف الكاميرا'; $('camMsg').style.display = 'none';
      } catch (e) { alert(e.message); }
    };
    FinishCamera.onFinish = (now, photo) => registerArrival(now, photo);
    FinishCamera.onMeter = (m, thr) => { $('motion').textContent = m.toFixed(1); $('thr').textContent = thr.toFixed(1); };
    $('lineX').oninput = e => {
      settings.lineX = +e.target.value; FinishCamera.setLine(settings.lineX);
      $('lineMark').style.left = settings.lineX + '%'; saveSettings();
    };
    $('sens').oninput = e => {
      settings.sens = +e.target.value; FinishCamera.setSensitivity(settings.sens); saveSettings();
    };

    $('athletes').onclick = e => {
      const tr = e.target.closest('tr'); if (!tr) return;
      const si = +tr.dataset.si;
      if (e.target.matches('input[type=checkbox]')) { session.inHeat[si] = e.target.checked; saveSession(); renderRace(); return; }
      if (e.target.closest('a')) return;
      if (e.target.closest('.x')) {
        delete session.times[si]; athPhoto.delete(si); saveSession(); renderRace(); return;
      }
      assign(si);
    };
    $('btnAll').onclick = () => {
      const cls = classes[session.ci];
      const vis = cls.students.map((s, si) => si).filter(si => matchesFilter(cls.students[si], session.filter || 'all'));
      const on = vis.some(si => !session.inHeat[si]);
      vis.forEach(si => session.inHeat[si] = on);
      saveSession(); renderRace();
    };
    $('filter').onchange = e => { session.filter = e.target.value; saveSession(); renderRace(); };
    $('btnPrint').onclick = () => {
      const rec = buildRecord();
      if (!rec.results.length) return toast('لا توجد نتائج للطباعة بعد');
      $('printArea').innerHTML = printHtml(rec);
      window.print();
    };
    $('btnClearArr').onclick = () => { session.arrivals = []; session.selected = null; saveSession(); renderArrivals(); };
    $('btnReset').onclick = () => {
      if (!confirm('مسح كل الأزمنة المسجلة لهذا القسم؟')) return;
      session.times = {}; athPhoto.clear(); saveSession(); renderRace();
    };
    $('btnSave').onclick = saveRace;
    $('btnExport').onclick = () => {
      const rec = buildRecord();
      if (!rec.results.length) return toast('لا توجد نتائج لتصديرها');
      exportRecord(rec);
    };

    document.addEventListener('keydown', e => {
      if (e.target.closest && e.target.closest('input,select,textarea')) return;
      if (!$('race').classList.contains('active')) return;
      if (e.key === 'Enter') startRace();
      else if (e.key === 'Escape') stopRace();
      else if (e.key === 'f' || e.key === 'F') $('btnManual').click();
    });

    // زر الرجوع في أندرويد
    const App = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.App;
    if (App) App.addListener('backButton', () => {
      if ($('race').classList.contains('active')) leaveRace();
      else App.exitApp();
    });
  }

  function boot() {
    $('lineX').value = settings.lineX; $('lineMark').style.left = settings.lineX + '%';
    FinishCamera.setLine(settings.lineX);
    $('sens').value = settings.sens; FinishCamera.setSensitivity(settings.sens);
    $('distance').value = settings.distance; $('lang').value = settings.lang;
    bind();
    renderHome();
    show('home');
  }
  document.addEventListener('DOMContentLoaded', boot);
})();
