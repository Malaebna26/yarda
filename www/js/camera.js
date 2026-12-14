/*
 * FinishCamera: كاميرا خط النهاية.
 * تراقب شريطا عموديا ضيقا عند الخط، وتكتشف مرور المتسابق بالحركة المفاجئة.
 * العتبة تكيّفية: تُقاس ضوضاء المشهد باستمرار، فلا تحتاج معايرة يدوية.
 */
const FinishCamera = (() => {
  const DW = 160, DH = 120, STRIP = 6, COOLDOWN_MS = 800;
  const cfg = { lineX: 50, k: 5 };
  const st = {
    stream: null, video: null, ctx: null, canvas: null, raf: 0,
    prev: null, wasAbove: false, lastTrig: 0, baseline: 2,
  };
  const api = { onFinish: () => {}, onMeter: () => {}, isRunning: () => !!st.stream };

  function explain(err) {
    const n = err && err.name;
    if (n === 'NotAllowedError' || n === 'SecurityError')
      return 'لم تُمنح إذن الكاميرا. افتح إعدادات التطبيق في الهاتف وفعّل الكاميرا.';
    if (n === 'NotFoundError' || n === 'OverconstrainedError')
      return 'لم يتم العثور على كاميرا في هذا الجهاز.';
    if (n === 'NotReadableError')
      return 'الكاميرا مستعملة من تطبيق آخر. أغلقه ثم أعد المحاولة.';
    return 'تعذر تشغيل الكاميرا: ' + (err && err.message ? err.message : n);
  }

  async function start(videoEl) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error('هذا المتصفح لا يدعم الكاميرا. استعمل التطبيق المثبت أو Chrome.');
    }
    try {
      st.stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
    } catch (e) {
      throw new Error(explain(e));
    }
    st.video = videoEl;
    videoEl.setAttribute('playsinline', '');
    videoEl.muted = true;
    videoEl.srcObject = st.stream;
    await videoEl.play();
    st.canvas = document.createElement('canvas');
    st.canvas.width = DW; st.canvas.height = DH;
    st.ctx = st.canvas.getContext('2d', { willReadFrequently: true });
    st.prev = null; st.baseline = 2; st.wasAbove = false;
    loop();
  }

  function stop() {
    cancelAnimationFrame(st.raf);
    if (st.stream) st.stream.getTracks().forEach(t => t.stop());
    if (st.video) st.video.srcObject = null;
    st.stream = null; st.prev = null;
  }

  function loop() {
    if (!st.stream) return;
    try { detect(); } catch (e) { /* لا نوقف الحلقة بسبب إطار واحد */ }
    st.raf = requestAnimationFrame(loop);
  }

  function detect() {
    const v = st.video;
    if (!v || v.readyState < 2 || !v.videoWidth) return;
    st.ctx.drawImage(v, 0, 0, DW, DH);
    const cx = Math.min(DW - STRIP / 2, Math.max(STRIP / 2, Math.round(cfg.lineX / 100 * DW)));
    const img = st.ctx.getImageData(cx - STRIP / 2, 0, STRIP, DH).data;
    const g = new Float32Array(STRIP * DH);
    for (let i = 0, j = 0; i < img.length; i += 4, j++) {
      g[j] = img[i] * 0.3 + img[i + 1] * 0.59 + img[i + 2] * 0.11;
    }
    if (st.prev) {
      let sum = 0;
      for (let k = 0; k < g.length; k++) sum += Math.abs(g[k] - st.prev[k]);
      const m = sum / g.length;
      const thr = Math.max(8, st.baseline * cfg.k);
      const above = m > thr;
      api.onMeter(m, thr);
      if (!above) st.baseline = st.baseline * 0.97 + m * 0.03;   // نتعلم ضوضاء المشهد
      const now = performance.now();
      if (above && !st.wasAbove && now - st.lastTrig > COOLDOWN_MS) {
        st.lastTrig = now;
        api.onFinish(now, snapshot());
      }
      st.wasAbove = above;
    }
    st.prev = g;
  }

  function snapshot() {
    const v = st.video;
    if (!v || !v.videoWidth) return null;
    const w = 480, h = Math.round(480 * v.videoHeight / v.videoWidth);
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    c.getContext('2d').drawImage(v, 0, 0, w, h);
    return c.toDataURL('image/jpeg', 0.7);
  }

  return Object.assign(api, {
    start, stop, snapshot,
    setLine(x) { cfg.lineX = x; },
    setSensitivity(k) { cfg.k = k; },
  });
})();
