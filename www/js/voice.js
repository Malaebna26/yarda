/*
 * VoiceCommander: الأوامر الصوتية للانطلاق.
 *  - داخل التطبيق المثبت (Android): إضافة @capacitor-community/speech-recognition (تعمل دون متصفح)
 *  - داخل المتصفح: Web Speech API (Chrome/Edge)
 * الأوامر: Avant (على علاماتكم) · Prêt (جاهز) · Partez (انطلق)
 */
const VoiceCommander = (() => {
  const CMD = [
    { id: 'set',   re: /avant|marque|علامات|استعدوا/i },
    { id: 'ready', re: /pr[eéê]t\b|pr[eé]t|جاهز/i },
    { id: 'go',    re: /partez|parte[sz]|انطلق|انطلاق/i },
  ];
  const st = { on: false, rec: null, native: false, lastGo: -1e9, lang: 'fr-FR' };
  const api = { onCommand: () => {}, onState: () => {}, onError: () => {} };

  const isNative = () => !!(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform());
  const plugin = () => window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.SpeechRecognition;
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  function handle(text) {
    const t = String(text || '');
    for (const c of CMD) {
      if (!c.re.test(t)) continue;
      if (c.id === 'go') {
        const now = performance.now();
        if (now - st.lastGo < 3000) return;   // منع التكرار
        st.lastGo = now;
      }
      api.onCommand(c.id, t);
      return;
    }
  }

  async function startNative() {
    const SR = plugin();
    if (!SR) throw new Error('إضافة الصوت غير مثبتة في التطبيق');
    const avail = await SR.available();
    if (!avail || !avail.available) throw new Error('خدمة التعرف على الصوت غير متوفرة على هذا الهاتف');
    const perm = await SR.requestPermissions();
    if (!perm || perm.speechRecognition !== 'granted') throw new Error('لم تُمنح إذن الميكروفون');
    await SR.removeAllListeners();
    await SR.addListener('partialResults', d => { if (d && d.matches && d.matches[0]) handle(d.matches[0]); });
    st.native = true;
    (async function listen() {
      while (st.on) {
        try {
          const res = await SR.start({ language: st.lang, maxResults: 3, partialResults: true, popup: false });
          if (res && res.matches && res.matches[0]) handle(res.matches[0]);
        } catch (e) {
          api.onError(e.message || String(e));
          await sleep(600);
        }
        await sleep(150);
      }
    })();
  }

  function startWeb() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) throw new Error('المتصفح لا يدعم التعرف على الصوت. استعمل Chrome أو Edge.');
    const rec = new SR();
    rec.lang = st.lang; rec.continuous = true; rec.interimResults = true;
    rec.onresult = e => {
      for (let i = e.resultIndex; i < e.results.length; i++) handle(e.results[i][0].transcript);
    };
    rec.onerror = e => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { st.on = false; api.onError('إذن الميكروفون مرفوض'); }
    };
    rec.onend = () => { if (st.on) setTimeout(() => { try { rec.start(); } catch (_) {} }, 300); };
    rec.start();
    st.rec = rec;
  }

  async function start(lang) {
    st.lang = lang || 'fr-FR';
    st.on = true;
    try {
      if (isNative()) await startNative();
      else startWeb();
      api.onState(true);
    } catch (e) {
      st.on = false;
      api.onState(false);
      throw e;
    }
  }

  async function stop() {
    st.on = false;
    try { if (st.native && plugin()) await plugin().stop(); } catch (_) {}
    try { if (st.rec) st.rec.stop(); } catch (_) {}
    st.rec = null;
    api.onState(false);
  }

  return Object.assign(api, { start, stop, handle, isOn: () => st.on });
})();
