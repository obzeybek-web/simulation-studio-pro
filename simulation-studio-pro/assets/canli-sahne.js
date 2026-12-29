(function () {
  'use strict';
  function turNo(x) {
    return x == null ? 0 : typeof x === 'number' ? 1 : typeof x === 'string' ? 2 : Array.isArray(x) ? 3 : 4;
  }
  function noKiyas(a, b) {
    if (a === b) return 0;
    var ta = turNo(a), tb = turNo(b);
    if (ta !== tb) return ta - tb;
    if (ta === 3) {
      var n = a.length < b.length ? a.length : b.length;
      for (var i = 0; i < n; i++) { var c = noKiyas(a[i], b[i]); if (c !== 0) return c; }
      return a.length - b.length;
    }
    if (ta === 1 || ta === 2) return a < b ? -1 : a > b ? 1 : 0;
    var sa = String(a), sb = String(b);
    return sa < sb ? -1 : sa > sb ? 1 : 0;
  }
  function ara(arr, t, hi, gelisMi) {
    var l = 0, r = hi;
    while (l < r) { var m = (l + r) >>> 1; if ((gelisMi ? arr[m].gelis : arr[m]) <= t) l = m + 1; else r = m; }
    return l;
  }
  window.canliDurum = function (model, acik) {
    void acik;
    var asList = (model && model.asamalar) || [], kyList = (model && model.kaynaklar) || [];
    var asSay = asList.length, kySay = kyList.length;
    var kyIdx = new Map(), kyAd = new Array(kySay), varsAdet = new Array(kySay);
    var satirlar = [], onekMax = new Float64Array(0), kapatlar = new Array(kySay), ekBloklar = new Array(kySay);
    var etkin = [], imlec = 0, sonT = NaN, i;
    for (i = 0; i < kySay; i++) {
      var ky = kyList[i], ka = typeof ky === 'string' ? ky : ky.ad;
      kyAd[i] = ka; kyIdx.set(ka, i); kapatlar[i] = []; ekBloklar[i] = [];
      varsAdet[i] = ky && typeof ky === 'object' && ky.adet != null ? ky.adet : 0;
    }
    var tabanAdet = varsAdet.slice();
    function bul(v, map, ust) {
      if (typeof v === 'number') return v >= 0 && v < ust ? v : -1;
      var x = map.get(v); return x !== undefined ? x : -1;
    }
    function yukle(iz, mudahale, adetler) {
      var k, ml = mudahale || [], liste = iz || [];
      tabanAdet = new Array(kySay); kapatlar = new Array(kySay); ekBloklar = new Array(kySay);
      for (k = 0; k < kySay; k++) {
        var ad = Array.isArray(adetler) ? adetler[k] : (adetler && typeof adetler === 'object' ? adetler[kyAd[k]] : null);
        tabanAdet[k] = ad != null ? ad : varsAdet[k];
        kapatlar[k] = []; ekBloklar[k] = [];
      }
      var sonBirim = tabanAdet.slice();
      for (k = 0; k < ml.length; k++) {
        var m = ml[k], ki = bul(m.kaynak, kyIdx, kySay);
        if (ki < 0) continue;
        var t0 = m.an, t1 = m.sure == null ? Infinity : t0 + m.sure;
        if (m.tur === 'kapat') kapatlar[ki].push([t0, t1]);
        else if (m.tur === 'ekle' && m.adet > 0) {
          ekBloklar[ki].push({ ilk: sonBirim[ki] + 1, adet: m.adet, t0: t0, t1: t1 });
          sonBirim[ki] += m.adet;
        }
      }
      satirlar = [];
      for (k = 0; k < liste.length; k++) {
        var r = liste[k], g = r.gelis, sBas = r.baslangic != null ? r.baslangic : null;
        var qBit = sBas !== null ? sBas : g + (r.bekleme || 0);
        var sBit = sBas !== null ? (r.bitis != null ? r.bitis : Infinity) : null;
        var son = sBit !== null && sBit > qBit ? sBit : qBit;
        if (son <= g) continue;
        satirlar.push({ r: r, ai: r.asama - 1, ki: bul(r.kaynak, kyIdx, kySay), birim: r.birim, gelis: g, qBit: qBit, sBas: sBas, sBit: sBit, son: son });
      }
      satirlar.sort(function (a, b) { return a.gelis !== b.gelis ? a.gelis - b.gelis : noKiyas(a.r.no, b.r.no); });
      onekMax = new Float64Array(satirlar.length);
      for (var mx = -Infinity, j = 0; j < satirlar.length; j++) { if (satirlar[j].son > mx) mx = satirlar[j].son; onekMax[j] = mx; }
      etkin = []; imlec = 0; sonT = NaN;
    }
    function bak(t) {
      var j, k, o;
      if (t !== sonT) {
        var hi = ara(satirlar, t, satirlar.length, true);
        if (t > sonT && hi - imlec <= 512) {
          var w = 0;
          for (j = 0; j < etkin.length; j++) if (etkin[j].son > t) etkin[w++] = etkin[j];
          etkin.length = w;
          for (j = imlec; j < hi; j++) if (satirlar[j].son > t) etkin.push(satirlar[j]);
        } else {
          etkin = [];
          for (j = ara(onekMax, t, hi, false); j < hi; j++) if (satirlar[j].son > t) etkin.push(satirlar[j]);
        }
        imlec = hi; sonT = t;
      }
      var kuyruk = new Array(asSay), kalan = new Array(asSay), dolu = new Array(kySay);
      for (j = 0; j < asSay; j++) { kuyruk[j] = []; kalan[j] = 0; }
      for (j = 0; j < etkin.length; j++) {
        o = etkin[j];
        if (t < o.qBit && o.ai >= 0) { if (kuyruk[o.ai].length < 24) kuyruk[o.ai].push(o.r); else kalan[o.ai]++; }
        if (o.sBas !== null && o.sBas <= t && t < o.sBit && o.ki >= 0 && o.birim != null) (dolu[o.ki] || (dolu[o.ki] = new Map())).set(o.birim, o.r);
      }
      var birimler = new Array(kySay), gizli = new Array(kySay), kapali = new Array(kySay);
      for (k = 0; k < kySay; k++) {
        var kp = kapatlar[k], kap = false, taban = tabanAdet[k], dm = dolu[k], bList = [], gorDolu = 0, tGor = taban < 8 ? taban : 8;
        for (j = 0; j < kp.length; j++) if (kp[j][0] <= t && t < kp[j][1]) { kap = true; break; }
        kapali[k] = kap;
        for (var b = 1; b <= tGor; b++) { var s = dm ? (dm.get(b) || null) : null; if (s) gorDolu++; bList.push({ birim: b, satir: s, ek: false }); }
        var aktifEk = 0, bloklar = ekBloklar[k];
        if (bloklar.length > 0) {
          var doluEk = [], di = 0;
          if (dm) { dm.forEach(function (_, bn) { if (bn > taban) doluEk.push(bn); }); doluEk.sort(function (x, y) { return x - y; }); }
          for (j = 0; j < bloklar.length; j++) {
            var bl = bloklar[j], sonB = bl.ilk + bl.adet - 1;
            if (bl.t0 <= t && t < bl.t1) {
              aktifEk += bl.adet;
              var al = Math.min(bl.adet, 8 - bList.length);
              for (var e = 0; e < al; e++) { var eb = bl.ilk + e, es = dm ? (dm.get(eb) || null) : null; if (es) gorDolu++; bList.push({ birim: eb, satir: es, ek: true }); }
              while (di < doluEk.length && doluEk[di] <= sonB) di++;
            } else while (di < doluEk.length && doluEk[di] <= sonB) {
              var eb2 = doluEk[di++]; if (eb2 < bl.ilk) continue; aktifEk++;
              if (bList.length < 8) { gorDolu++; bList.push({ birim: eb2, satir: dm.get(eb2), ek: true }); }
            }
          }
        }
        var topB = taban + aktifEk;
        birimler[k] = bList; gizli[k] = { birim: topB > 8 ? topB - 8 : 0, dolu: (dm ? dm.size : 0) - gorDolu };
      }
      return { kuyruk: kuyruk, kalan: kalan, birimler: birimler, gizli: gizli, kapali: kapali };
    }
    return { yukle: yukle, bak: bak };
  };
})();
;(function () {
  'use strict';
  const YAPI = ['bina', 'kopru', 'vinc', 'raf'];
  const ARAC = ['lokomotif', 'vagon'];
  const PALET = [0x2563eb, 0xd97706, 0x0d9488, 0x7c3aed, 0x4338ca, 0xb45309, 0xa21caf, 0x475569];
  const ekRenk = new Map(); // Sekizden sonraki türler de ayrı renk alır.
  function turRenk(i) {
    if (i < PALET.length) return PALET[i];
    if (!ekRenk.has(i)) ekRenk.set(i, new THREE.Color().setHSL((i * 0.381966) % 1, 0.75, i % 4 < 2 ? 0.3 : 0.55).getHex());
    return ekRenk.get(i);
  }
  const STIL = { kapali: 'background:#b91c1c;color:#fff', ek: 'background:#15803d;color:#fff', kalan: 'background:#1e293b;color:#fff', yerad: 'background:#fff;color:#17222b' };
  const YON = [0, -1, 0, 1, 1, 0, -1, 0, 1, -1, -1, -1, 1, 1, -1, 1];
  const clamp = function (v, a, b) { return v < a ? a : (v > b ? b : v); };
  function adetAl(adetler, k, i) {
    if (Array.isArray(adetler) && adetler[i] != null) return Math.max(0, Number(adetler[i]) || 0);
    if (adetler && typeof adetler === 'object' && adetler[k.ad] != null) return Math.max(0, Number(adetler[k.ad]) || 0);
    return Math.max(0, Number(k && k.adet) || 1);
  }
  function ekToplam(mudahale, ad) {
    let s = 0;
    for (let i = 0; Array.isArray(mudahale) && i < mudahale.length; i++) {
      const m = mudahale[i];
      if (m && m.tur === 'ekle' && m.kaynak === ad) s += Math.max(0, Number(m.adet) || 0);
    }
    return s;
  }
  function kutuOlc(ad) {
    const p = window.SSP3B.model(ad);
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    for (let i = 0; i < p.length; i++) {
      const pos = p[i].geometry.getAttribute('position');
      if (!pos) continue;
      const a = pos.array;
      for (let j = 0; j < a.length; j += 3) {
        if (a[j] < x0) x0 = a[j]; if (a[j] > x1) x1 = a[j];
        if (a[j + 1] < y0) y0 = a[j + 1]; if (a[j + 1] > y1) y1 = a[j + 1];
        if (a[j + 2] < z0) z0 = a[j + 2]; if (a[j + 2] > z1) z1 = a[j + 2];
      }
    }
    return x0 < x1 ? { dx: x1 - x0, dy: y1 - y0, dz: z1 - z0 } : { dx: 6, dy: 3, dz: 3 };
  }
  function asamaBul(model, kaynaklar, kIdx) {
    let A = Array.isArray(model.asamalar) ? model.asamalar.length : (typeof model.asamalar === 'number' ? model.asamalar : 0);
    const kAsama = new Array(kaynaklar.length).fill(-1), aAd = new Map();
    if (Array.isArray(model.asamalar)) {
      for (let i = 0; i < model.asamalar.length; i++) {
        const a = model.asamalar[i];
        aAd.set(typeof a === 'string' ? a : (a && a.ad), i);
        const ks = a && (Array.isArray(a.kaynaklar) ? a.kaynaklar : (Array.isArray(a.kaynak) ? a.kaynak : (a.kaynak ? [a.kaynak] : [])));
        for (let j = 0; ks && j < ks.length; j++) { const ki = kIdx.get(ks[j]); if (ki !== undefined && kAsama[ki] < 0) kAsama[ki] = i; }
      }
    }
    const tar = (model.turler || []).concat(model.liste || model.isler || []);
    for (let i = 0; i < tar.length; i++) {
      const arr = tar[i] && (tar[i].asamalar || tar[i].adimlar || tar[i].rota);
      if (!Array.isArray(arr)) continue;
      if (arr.length > A) A = arr.length;
      for (let j = 0; j < arr.length; j++) {
        const e = arr[j];
        if (!e || typeof e !== 'object') continue;
        const ai = Number.isInteger(e.asama) ? Math.max(0, e.asama - 1) : j;
        if (ai + 1 > A) A = ai + 1;
        const ks = Array.isArray(e.kaynaklar) ? e.kaynaklar : (Array.isArray(e.kaynak) ? e.kaynak : (Array.isArray(e.havuz) ? e.havuz : (e.kaynak ? [e.kaynak] : [])));
        for (let m = 0; m < ks.length; m++) { const ki = kIdx.get(ks[m]); if (ki !== undefined && kAsama[ki] < 0) kAsama[ki] = ai; }
      }
    }
    for (let i = 0; i < kaynaklar.length; i++) {
      const v = kaynaklar[i] && kaynaklar[i].asama;
      if (kAsama[i] >= 0 || v == null) continue;
      if (typeof v === 'number') { const ai = Math.max(0, v - 1); kAsama[i] = ai; if (ai + 1 > A) A = ai + 1; }
      else if (aAd.has(v)) kAsama[i] = aAd.get(v);
    }
    A = Math.max(1, A);
    for (let i = 0; i < kAsama.length; i++) if (kAsama[i] < 0 || kAsama[i] >= A) kAsama[i] = Math.floor((i * A) / Math.max(1, kAsama.length));
    return { A: A, kAsama: kAsama };
  }
  window.canliSahne = function (tuval, etiketKabi, model, acik) {
    const T = window.THREE, B = window.SSP3B, kutular = Object.create(null);
    for (let i = 0; i < 8; i++) { const ad = i < 4 ? YAPI[i] : (i < 6 ? ARAC[i - 4] : (i === 6 ? 'hat' : 'usta')); kutular[ad] = kutuOlc(ad); }
    const kaynaklar = Array.isArray(model && model.kaynaklar) ? model.kaynaklar : [];
    const K = kaynaklar.length, kIdx = new Map(), turSira = new Map();
    for (let i = 0; i < K; i++) kIdx.set(kaynaklar[i].ad, i);
    const turler = Array.isArray(model && model.turler) ? model.turler : [];
    for (let i = 0; i < turler.length; i++) turSira.set(typeof turler[i] === 'string' ? turler[i] : turler[i].ad, i);
    function turIndeks(t) { if (turSira.has(t)) return turSira.get(t); const n = turSira.size; turSira.set(t, n); return n; }
    const dSol = window.canliDurum(model, acik), dSag = window.canliDurum(model, acik);
    const ab = asamaBul(model || {}, kaynaklar, kIdx);
    let A = ab.A; const kAsama = ab.kAsama;
    try { const on = dSol.bak(0); if (on && Array.isArray(on.kuyruk) && on.kuyruk.length > A) A = on.kuyruk.length; } catch (_e) {}
    const aracX = Math.max(kutular.lokomotif.dx, kutular.vagon.dx, 4), aracZ = Math.max(kutular.lokomotif.dz, kutular.vagon.dz, 2);
    const aracY = Math.max(kutular.lokomotif.dy, kutular.vagon.dy, 2), rayY = Math.min(kutular.hat.dy * 0.85, 0.35);
    const hatSx = Math.max(1, (aracX * 1.06) / Math.max(0.5, kutular.hat.dx));
    const uStepX = Math.max(aracX * 1.25, kutular.hat.dx * hatSx * 1.08), uStepZ = Math.max(aracZ * 1.75 + kutular.usta.dz, kutular.hat.dz * 1.35);
    const qStepX = aracX * 1.18, qStepZ = aracZ * 1.45, qW = 3 * qStepX, qH = 8 * qStepZ;
    const R = B.cizici({ canvas: tuval, antialias: true, preserveDrawingBuffer: true });
    R.shadowMap.enabled = true; R.shadowMap.type = T.PCFShadowMap; R.setClearColor(0xdfe5e6, 1); R.toneMapping = T.ACESFilmicToneMapping; R.toneMappingExposure = 1.12;
    const kam = new T.PerspectiveCamera(38, 1, 0.5, 1000);
    const zeminGeo = new T.PlaneGeometry(1, 1), zeminMat = new T.MeshStandardMaterial({ color: 0xb9b5ab, roughness: 0.95 });
    const pedGeo = new T.PlaneGeometry(1, 1), pedMat = new T.MeshStandardMaterial({ color: 0xffffff, roughness: 0.92 });
    const barGeo = new T.BoxGeometry(1, 1, 1), barMat = new T.MeshStandardMaterial({ color: 0xdc2626, roughness: 0.45, metalness: 0.1 });
    const o3 = new T.Object3D(), mat4 = new T.Matrix4(), v3 = new T.Vector3(), hitV3 = new T.Vector3();
    const ndc2 = new T.Vector2(), ray = new T.Raycaster(), cizilenNo = new Set(), pedRenkQ = new T.Color(0x9c9a92), pedRenkR = new T.Color(0xd8d3c6);
    if (etiketKabi && window.getComputedStyle && getComputedStyle(etiketKabi).position === 'static') etiketKabi.style.position = 'relative';
    const eksikStil = Object.create(null);
    function etYap(sinif, tarafAd) {
      const el = document.createElement('span');
      el.className = sinif; el.dataset.taraf = tarafAd;
      el.style.cssText = 'position:absolute;left:0;top:0;pointer-events:none;white-space:nowrap;display:none';
      el.hidden = true;
      if (etiketKabi) {
        etiketKabi.appendChild(el);
        if (eksikStil[sinif] === undefined && window.getComputedStyle) {
          const bg = getComputedStyle(el).backgroundColor;
          eksikStil[sinif] = !bg || bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent';
        }
        if (eksikStil[sinif]) el.style.cssText += ';' + STIL[sinif] + ';padding:1px 5px;border-radius:4px;font:600 11px/1.25 system-ui,sans-serif';
      }
      return { el: el, metin: '', gorunur: false, w: 0, h: 0, px: -9999, py: -9999, wx: 0, wy: 0, wz: 0 };
    }
    let aracKap = Math.max(A, 4) * 24 + K * 8 + 32, pedKap = Math.max(1, A + K);
    function tarafKur(ad, d) {
      const s = new T.Scene(); s.background = new T.Color(0xdfe5e6); s.fog = new T.Fog(0xdfe5e6, 1, 1000);
      const gun = new T.DirectionalLight(0xfff1dc, 2.9); gun.castShadow = true; gun.shadow.mapSize.set(2048, 2048);
      s.add(gun, new T.HemisphereLight(0xe8f1ff, 0xb9ad98, 1.5));
      const zemin = new T.Mesh(zeminGeo, zeminMat); zemin.rotation.x = -Math.PI / 2; zemin.receiveShadow = true; s.add(zemin);
      const ped = new T.InstancedMesh(pedGeo, pedMat, pedKap); ped.receiveShadow = true; ped.frustumCulled = false; ped.count = 0; s.add(ped);
      const bar = new T.InstancedMesh(barGeo, barMat, Math.max(1, K)); bar.castShadow = bar.receiveShadow = true; bar.frustumCulled = false; bar.count = 0; s.add(bar);
      const yapilar = Object.create(null);
      for (let i = 0; i < 4; i++) { const n = Math.ceil(Math.max(0, K - i) / 4); if (n > 0) { yapilar[YAPI[i]] = B.kopyala(YAPI[i], n, { golge: true }); s.add(yapilar[YAPI[i]].grup); } }
      const hat = B.kopyala('hat', Math.max(1, K * 8), { golge: false }), usta = B.kopyala('usta', Math.max(1, K * 8), { golge: true });
      const hatK = B.kopyala('hat', A * 40, { golge: false }); s.add(hatK.grup); // Kuyruk yolları: aşama başına sekiz sabit hat, beşer parça.
      const lok = B.kopyala('lokomotif', aracKap, { golge: true }), vag = B.kopyala('vagon', aracKap, { golge: true });
      s.add(hat.grup, usta.grup, lok.grup, vag.grup);
      const etKuy = [], etGiz = [], etKap = [], etEk = [], aracKayit = [];
      for (let i = 0; i < A; i++) etKuy.push(etYap('kalan', ad));
      for (let i = 0; i < K; i++) { const kp = etYap('kapali', ad); kp.el.dataset.kaynak = kaynaklar[i].ad; etGiz.push(etYap('kalan', ad)); etKap.push(kp); }
      for (let i = 0; i < Math.min(K * 8, 64); i++) etEk.push(etYap('ek', ad));
      for (let i = 0; i < aracKap; i++) aracKayit.push({ mesh: null, idx: 0, tur: '', asama: 0, yer: '', kaynak: null, birim: null });
      const etAd = []; // Yer adları: az öğeli sahnede yazılır, kalabalıkta öbür etiketlere yer bırakır.
      if (A + K <= 14) { for (let i = 0; i < A; i++) etAd.push([etYap('yerad', ad), (model.asamalar[i] || {}).ad + ' kuyruğu', true, i]); for (let i = 0; i < K; i++) etAd.push([etYap('yerad', ad), kaynaklar[i].ad, false, i]); }
      return { ad: ad, etAd: etAd, sahne: s, gun: gun, zemin: zemin, ped: ped, bar: bar, yapilar: yapilar, hat: hat, hatK: hatK, usta: usta, arac: [lok, vag], d: d, yuklu: false, adetler: null, mudahale: [], bitenler: [], etKuy: etKuy, etGiz: etGiz, etKap: etKap, etEk: etEk, aktifEt: [], lx: [], ly: [], lw: [], lh: [], aracKayit: aracKayit, aracN: 0 };
    }
    const sol = tarafKur('sol', dSol), sag = tarafKur('sag', dSag), taraflar = [sol, sag];
    const kap = kaynaklar.map(function (k, i) { return clamp(adetAl(null, k, i), 1, 8); });
    const kaynakKutu = kaynaklar.map(function () { return new T.Box3(); });
    let yer = null, spanX = 40, spanZ = 30, maxY = 6, sonW = 0, sonH = 0, sonT = null, sonOyn = false;
    let vpSol = { x: 0, y: 0, w: 400, h: 300, gy: 0 }, vpSag = { x: 400, y: 0, w: 400, h: 300, gy: 0 };
    function asamaGenislet(yeniA) {
      for (let t = 0; t < 2; t++) {
        const tf = taraflar[t];
        for (let i = A; i < yeniA; i++) tf.etKuy.push(etYap('kalan', tf.ad));
        tf.sahne.remove(tf.hatK.grup); tf.hatK.bitir(); tf.hatK = B.kopyala('hat', yeniA * 40, { golge: false }); tf.sahne.add(tf.hatK.grup);
        if (yeniA * 24 + K * 8 + 32 > aracKap) {
          const nk = yeniA * 24 + K * 8 + 32;
          tf.arac[0].bitir(); tf.arac[1].bitir();
          tf.arac[0] = B.kopyala('lokomotif', nk, { golge: true }); tf.arac[1] = B.kopyala('vagon', nk, { golge: true });
          tf.sahne.add(tf.arac[0].grup, tf.arac[1].grup);
          while (tf.aracKayit.length < nk) tf.aracKayit.push({ mesh: null, idx: 0, tur: '', asama: 0, yer: '', kaynak: null, birim: null });
        }
        if (yeniA + K > pedKap) { tf.sahne.remove(tf.ped); tf.ped.dispose(); tf.ped = new T.InstancedMesh(pedGeo, pedMat, yeniA + K); tf.ped.receiveShadow = true; tf.ped.frustumCulled = false; tf.sahne.add(tf.ped); }
      }
      aracKap = Math.max(aracKap, yeniA * 24 + K * 8 + 32); pedKap = Math.max(pedKap, yeniA + K); A = yeniA;
    }
    function kameraGuncelle() {
      const sinA = Math.sin(0.82), cosA = Math.cos(0.82), asp = Math.max(0.2, vpSol.w / Math.max(1, vpSol.h));
      const tV = Math.tan((kam.fov * Math.PI) / 360), tH = tV * asp, hx = spanX * 0.5, hz = spanZ * 0.5, topY = maxY + 2;
      function olc(d, lz) {
        let minY = Infinity, maxYn = -Infinity, minD = Infinity, ok = true;
        for (let i = 0; i < 8; i++) {
          const px = (i & 1) ? hx : -hx, py = (i & 2) ? topY : 0, pz = (i & 4) ? hz : -hz;
          const depth = d - py * sinA - (pz - lz) * cosA;
          if (depth < minD) minD = depth;
          if (depth <= 0.5) { ok = false; continue; }
          const nx = px / (depth * tH), ny = (py * cosA - (pz - lz) * sinA) / (depth * tV);
          if (ny < minY) minY = ny;
          if (ny > maxYn) maxYn = ny;
          if (Math.abs(nx) > 0.96 || Math.abs(ny) > 0.96) ok = false;
        }
        return { ok: ok, minY: minY, maxY: maxYn, minD: minD };
      }
      let lookZ = 0, dist = 20, son = null;
      for (let tur = 0; tur < 2; tur++) {
        let lo = 1, hi = Math.max(40, (spanX + spanZ + topY) * 4);
        while (!olc(hi, lookZ).ok && hi < 1e6) hi *= 2;
        for (let k = 0; k < 28; k++) {
          const mid = (lo + hi) * 0.5;
          if (olc(mid, lookZ).ok) hi = mid; else lo = mid;
        }
        dist = hi; son = olc(dist, lookZ);
        if (tur === 0 && son.minY < Infinity) {
          const ortY = (son.minY + son.maxY) * 0.5;
          lookZ = clamp(lookZ - (ortY * dist * tV) / sinA, -hz - topY, hz + topY);
        }
      }
      kam.aspect = asp;
      kam.near = Math.max(0.5, Math.min(dist * 0.02, son.minD * 0.5));
      kam.far = Math.max(600, dist * 4 + spanX + spanZ + Math.abs(lookZ));
      kam.position.set(0, dist * sinA, lookZ + dist * cosA);
      kam.lookAt(0, 0, lookZ);
      for (let i = 0; i < 2; i++) { const f = taraflar[i].sahne.fog; f.near = dist * 1.25; f.far = dist * 2.6; }
      kam.updateProjectionMatrix();
      kam.updateMatrixWorld();
    }
    function yerlesimKur() {
      const kuySlot = [], kuyCik = [], kuyEt = [], pedVeri = [], slot = new Array(K), yapi = new Array(K), kBilgi = new Array(K);
      let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity, enY = aracY + 2;
      const gapQ = aracX * 0.55, gapS = aracX * 0.9, gapZ = aracZ * 1.6, qPadD = qH + aracZ * 0.4;
      const asp = Math.max(0.2, vpSol.w / Math.max(1, vpSol.h));
      const hucre = [];
      for (let a = 0; a < A; a++) {
        const list = [];
        for (let k = 0; k < K; k++) if (kAsama[k] === a) list.push(k);
        const M = list.length;
        if (M > 0) {
          const rCols = M <= 6 ? 1 : Math.ceil(Math.sqrt(M * 0.6)), rRows = Math.ceil(M / rCols);
          let cW = 0, cD = 0;
          const olcu = list.map(function (k) {
            const uN = kap[k], uC = uN > 4 ? 2 : 1, uR = Math.ceil(uN / uC), sb = kutular[YAPI[k % 4]];
            const sc = clamp(Math.min((uStepX * 0.85) / Math.max(0.5, sb.dx), (uR * uStepZ * 0.85) / Math.max(0.5, sb.dz)), 0.45, 1.25);
            const sW = sb.dx * sc, sD = sb.dz * sc, sH = sb.dy * sc, bW = uC * uStepX + sW + aracX * 0.4, bD = Math.max(uR * uStepZ, sD) + aracZ * 0.7;
            if (bW > cW) cW = bW; if (bD > cD) cD = bD;
            return { k: k, uN: uN, uC: uC, uR: uR, sc: sc, sW: sW, sH: sH, bW: bW, bD: bD };
          });
          cW += aracX * 0.45; cD += aracZ * 0.85;
          hucre.push({ rCols: rCols, rRows: rRows, cW: cW, cD: cD, olcu: olcu, w: qW + gapQ + rCols * cW, d: Math.max(qPadD, rRows * cD) });
        } else hucre.push({ rCols: 0, rRows: 0, cW: 0, cD: 0, olcu: [], w: qW, d: qPadD });
      }
      let enSut = 1, enSat = A, enColW = null, enRowD = null, enSkor = Infinity;
      for (let sut = 1; sut <= A; sut++) {
        const sat = Math.ceil(A / sut), colW = new Array(sut).fill(0), rowD = new Array(sat).fill(0);
        for (let a = 0; a < A; a++) {
          const c = a % sut, r = Math.floor(a / sut);
          if (hucre[a].w > colW[c]) colW[c] = hucre[a].w;
          if (hucre[a].d > rowD[r]) rowD[r] = hucre[a].d;
        }
        let totW = (sut - 1) * gapS, totD = (sat - 1) * gapZ;
        for (let c = 0; c < sut; c++) totW += colW[c];
        for (let r = 0; r < sat; r++) totD += rowD[r];
        const skor = Math.max(totW / (asp * 1.0), totD * 0.78);
        if (skor < enSkor) { enSkor = skor; enSut = sut; enSat = sat; enColW = colW; enRowD = rowD; }
      }
      const colX = new Array(enSut), rowZ = new Array(enSat);
      for (let c = 0, x = 0; c < enSut; c++) { colX[c] = x; x += enColW[c] + gapS; }
      for (let r = 0, z = 0; r < enSat; r++) { rowZ[r] = z + enRowD[r] * 0.5; z += enRowD[r] + gapZ; }
      for (let a = 0; a < A; a++) {
        const h = hucre[a], c = a % enSut, r = Math.floor(a / enSut);
        const qX0 = colX[c], qX1 = qX0 + qW, cz0 = rowZ[r], qSl = [];
        for (let q = 0; q < 24; q++) qSl.push({ x: qX1 - (Math.floor(q / 8) + 0.5) * qStepX, z: cz0 + (q % 8 - 3.5) * qStepZ });
        kuySlot.push(qSl); kuyCik.push({ x: qX1 + gapQ * 0.25, z: cz0 }); kuyEt.push({ x: qX0 + qW * 0.5, z: cz0 - qH * 0.5 - 0.8 });
        pedVeri.push({ x: qX0 + qW * 0.5, z: cz0, w: qW + aracX * 0.2, d: qPadD, q: true });
        minX = Math.min(minX, qX0 - aracX * 0.1); maxX = Math.max(maxX, qX1 + aracX * 0.1);
        minZ = Math.min(minZ, cz0 - qPadD * 0.5); maxZ = Math.max(maxZ, cz0 + qPadD * 0.5);
        for (let i = 0; i < h.olcu.length; i++) {
          const d = h.olcu[i], rc = Math.floor(i / h.rRows), rr = i % h.rRows;
          const cx = qX1 + gapQ + (rc + 0.5) * h.cW, cz = cz0 + (rr - (h.rRows - 1) * 0.5) * h.cD, bx0 = cx - d.bW * 0.5;
          const sl = [];
          for (let u = 0; u < d.uN; u++) sl.push({ x: bx0 + aracX * 0.15 + (Math.floor(u / d.uR) + 0.5) * uStepX, z: cz + (u % d.uR - (d.uR - 1) * 0.5) * uStepZ });
          slot[d.k] = sl; yapi[d.k] = { ad: YAPI[d.k % 4], x: bx0 + aracX * 0.3 + d.uC * uStepX + d.sW * 0.5, z: cz, sc: d.sc };
          const yH = Math.max(aracY, d.sH, 3.5); if (yH > enY) enY = yH;
          kBilgi[d.k] = { x0: cx - d.bW * 0.5, x1: cx + d.bW * 0.5, z0: cz - d.bD * 0.5, z1: cz + d.bD * 0.5, cx: cx, cz: cz, w: d.bW, d: d.bD, h: yH };
          pedVeri.push({ x: cx, z: cz, w: d.bW, d: d.bD, q: false });
          minX = Math.min(minX, cx - d.bW * 0.5); maxX = Math.max(maxX, cx + d.bW * 0.5);
          minZ = Math.min(minZ, cz - d.bD * 0.5); maxZ = Math.max(maxZ, cz + d.bD * 0.5);
        }
      }
      const ox = minX < maxX ? (minX + maxX) * 0.5 : 0, oz = minZ < maxZ ? (minZ + maxZ) * 0.5 : 0;
      for (let a = 0; a < A; a++) {
        for (let q = 0; q < 24; q++) { kuySlot[a][q].x -= ox; kuySlot[a][q].z -= oz; }
        kuyCik[a].x -= ox; kuyCik[a].z -= oz; kuyEt[a].x -= ox; kuyEt[a].z -= oz;
      }
      for (let k = 0; k < K; k++) {
        for (let u = 0; u < slot[k].length; u++) { slot[k][u].x -= ox; slot[k][u].z -= oz; }
        yapi[k].x -= ox; yapi[k].z -= oz;
        const kb = kBilgi[k]; kb.x0 -= ox; kb.x1 -= ox; kb.z0 -= oz; kb.z1 -= oz; kb.cx -= ox; kb.cz -= oz;
        kaynakKutu[k].min.set(kb.x0, 0, kb.z0); kaynakKutu[k].max.set(kb.x1, kb.h, kb.z1);
      }
      for (let i = 0; i < pedVeri.length; i++) { pedVeri[i].x -= ox; pedVeri[i].z -= oz; }
      spanX = Math.max(24, maxX - minX); spanZ = Math.max(18, maxZ - minZ); maxY = enY;
      yer = { kuySlot: kuySlot, kuyCik: kuyCik, kuyEt: kuyEt, slot: slot, yapi: yapi, kBilgi: kBilgi, asp: asp };
      const sr = Math.hypot(spanX, spanZ) * 0.5 + 6;
      for (let t = 0; t < 2; t++) {
        const tf = taraflar[t], say = { bina: 0, kopru: 0, vinc: 0, raf: 0 };
        tf.zemin.scale.set(spanX * 2.5 + 160, spanZ * 2.5 + 160, 1);
        tf.gun.position.set(-sr * 0.55, sr * 1.25, sr * 0.65);
        Object.assign(tf.gun.shadow.camera, { left: -sr, right: sr, top: sr, bottom: -sr, near: 1, far: sr * 4 });
        tf.gun.shadow.camera.updateProjectionMatrix();
        for (let k = 0; k < K; k++) {
          const y = yapi[k], h = tf.yapilar[y.ad]; if (!h) continue;
          o3.position.set(y.x, 0, y.z); o3.rotation.set(0, 0, 0); o3.scale.setScalar(y.sc); o3.updateMatrix();
          h.yer(say[y.ad]++, o3.matrix);
        }
        for (let a = 0; a < A; a++) for (let q = 0; q < 40; q++) {
          const sl = kuySlot[a][8 + (q & 7)];
          o3.position.set(sl.x + ((q >> 3) - 2) * qW * 0.2, 0, sl.z); o3.rotation.set(0, 0, 0); o3.scale.set((qW * 0.2) / kutular.hat.dx, 1, 1); o3.updateMatrix(); tf.hatK.yer(a * 40 + q, o3.matrix);
        }
        tf.hatK.adet(A * 40);
        for (let i = 0; i < 4; i++) if (tf.yapilar[YAPI[i]]) tf.yapilar[YAPI[i]].adet(say[YAPI[i]]);
        for (let i = 0; i < pedVeri.length; i++) {
          const p = pedVeri[i]; o3.position.set(p.x, 0.02, p.z); o3.rotation.set(-Math.PI / 2, 0, 0); o3.scale.set(p.w, p.d, 1); o3.updateMatrix();
          tf.ped.setMatrixAt(i, o3.matrix); tf.ped.setColorAt(i, p.q ? pedRenkQ : pedRenkR);
        }
        tf.ped.count = pedVeri.length; tf.ped.instanceMatrix.needsUpdate = true; if (tf.ped.instanceColor) tf.ped.instanceColor.needsUpdate = true;
      }
      kameraGuncelle();
    }
    function boyutAl(tekrar) {
      const w = Math.max(1, Math.round(tuval.clientWidth || (tuval.parentElement && tuval.parentElement.clientWidth) || tuval.width || 800));
      const dar = w < 680, h = Math.max(1, Math.round(tuval.clientHeight || (dar ? Math.round(w * 1.15) : Math.round(w * 0.42))));
      if (w !== sonW || h !== sonH) {
        sonW = w; sonH = h; R.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); R.setSize(w, h, false);
        if (dar) { const hh = Math.max(1, Math.floor(h / 2)); vpSol = { x: 0, y: 0, w: w, h: hh, gy: h - hh }; vpSag = { x: 0, y: h - hh, w: w, h: hh, gy: 0 }; }
        else { const hw = Math.max(1, Math.floor(w / 2)); vpSol = { x: 0, y: 0, w: hw, h: h, gy: 0 }; vpSag = { x: hw, y: 0, w: hw, h: h, gy: 0 }; }
        const yeniAsp = Math.max(0.2, vpSol.w / Math.max(1, vpSol.h));
        if (!yer || Math.abs(yeniAsp - yer.asp) > 1e-3) yerlesimKur();
        else kameraGuncelle();
      }
      if (tekrar && sonT !== null) ciz(sonT, sonOyn);
    }
    function etiketYerlestir(tf, n, vp) {
      if (!n || !etiketKabi) return;
      const akt = tf.aktifEt, lx = tf.lx, ly = tf.ly, lw = tf.lw, lh = tf.lh;
      for (let i = 0; i < n; i++) { const it = akt[i]; if (!it.w) { const r = it.el.getBoundingClientRect(); it.w = Math.ceil(r.width) || Math.max(24, it.metin.length * 7 + 12); it.h = Math.ceil(r.height) || 18; } }
      const sx = (etiketKabi.clientWidth || sonW) / sonW, sy = (etiketKabi.clientHeight || sonH) / sonH;
      const vx = vp.x * sx, vy = vp.y * sy, vw = vp.w * sx, vh = vp.h * sy;
      function bos(x, y, w, h, cnt) { for (let j = 0; j < cnt; j++) if (x + w + 2 > lx[j] && lx[j] + lw[j] + 2 > x && y + h + 2 > ly[j] && ly[j] + lh[j] + 2 > y) return false; return true; }
      for (let i = 0; i < n; i++) {
        const it = akt[i], w = it.w, h = it.h; v3.set(it.wx, it.wy, it.wz).project(kam);
        const minX = Math.ceil(vx + 2), maxX = Math.max(minX, Math.floor(vx + vw - 2 - w));
        const minY = Math.ceil(vy + 2), maxY = Math.max(minY, Math.floor(vy + vh - 2 - h));
        const bx = clamp(Math.round(vx + (v3.x * 0.5 + 0.5) * vw - w * 0.5), minX, maxX);
        const by = clamp(Math.round(vy + (-v3.y * 0.5 + 0.5) * vh - h * 0.5), minY, maxY);
        let fx = bx, fy = by, ok = bos(bx, by, w, h, i);
        for (let r = 1; !ok && r <= 8; r++) {
          const dx = Math.max(16, Math.round(w * 0.55)) * r, dy = (h + 3) * r;
          for (let d = 0; d < 8; d++) { const cx = clamp(bx + YON[d * 2] * dx, minX, maxX), cy = clamp(by + YON[d * 2 + 1] * dy, minY, maxY); if (bos(cx, cy, w, h, i)) { fx = cx; fy = cy; ok = true; break; } }
        }
        if (!ok) {
          const ax = Math.max(12, Math.floor(w * 0.5)), ay = h + 2;
          for (let cy = minY; !ok && cy <= maxY; cy += ay) for (let cx = minX; cx <= maxX; cx += ax) if (bos(cx, cy, w, h, i)) { fx = cx; fy = cy; ok = true; break; }
        }
        lx[i] = fx; ly[i] = fy; lw[i] = w; lh[i] = h;
        if (fx !== it.px || fy !== it.py) { it.px = fx; it.py = fy; it.el.style.transform = 'translate(' + fx + 'px,' + fy + 'px)'; }
      }
    }
    function etGizle(it) { if (it.gorunur) { it.el.hidden = true; it.el.style.display = 'none'; it.gorunur = false; } }
    function tarafCiz(tf, t, oyn, vp) {
      tf.aracN = 0; let aktN = 0, hatN = 0, ustaN = 0, barN = 0, ekN = 0;
      const aSay = [0, 0]; cizilenNo.clear();
      function etEkle(it, metin, wx, wy, wz) {
        if (it.metin !== metin) { it.el.textContent = metin; it.metin = metin; it.w = 0; }
        if (!it.gorunur) { it.el.hidden = false; it.el.style.display = ''; it.gorunur = true; }
        it.wx = wx; it.wy = wy; it.wz = wz; tf.aktifEt[aktN++] = it;
      }
      function aracEkle(s, gx, gz, yerAd, kAd, birim, kaydet) {
        const ti = turIndeks(s.tur), mTip = ti & 1, idx = aSay[mTip]; if (idx >= aracKap) return;
        aSay[mTip] = idx + 1; o3.position.set(gx, rayY, gz); o3.rotation.set(0, 0, 0); o3.scale.set(1, 1, 1); o3.updateMatrix();
        const hv = tf.arac[mTip]; hv.yer(idx, o3.matrix); hv.renk(idx, turRenk(ti));
        if (kaydet && tf.aracN < tf.aracKayit.length) {
          const r = tf.aracKayit[tf.aracN++]; r.mesh = hv.grup.children[0]; r.idx = idx; r.tur = s.tur; r.asama = s.asama; r.yer = yerAd; r.kaynak = kAd; r.birim = birim;
        }
      }
      if (!tf.yuklu) {
        for (let i = 0; i < tf.etKuy.length; i++) etGizle(tf.etKuy[i]);
        for (let i = 0; i < K; i++) { etGizle(tf.etGiz[i]); etGizle(tf.etKap[i]); }
        for (let i = 0; i < tf.etEk.length; i++) etGizle(tf.etEk[i]);
        tf.arac[0].adet(0); tf.arac[1].adet(0); tf.hat.adet(0); tf.usta.adet(0); tf.bar.count = 0; return;
      }
      const dur = tf.d.bak(t);
      for (let a = 0; a < A; a++) {
        const qList = (dur.kuyruk && dur.kuyruk[a]) || [], lim = Math.min(24, qList.length);
        for (let q = 0; q < lim; q++) { cizilenNo.add(qList[q].no); const sl = yer.kuySlot[a][q]; aracEkle(qList[q], sl.x, sl.z, 'kuyruk', null, null, true); }
        const kal = (dur.kalan && dur.kalan[a]) || 0;
        if (kal > 0) etEkle(tf.etKuy[a], '+' + kal, yer.kuyEt[a].x, aracY + 1.2, yer.kuyEt[a].z); else etGizle(tf.etKuy[a]);
      }
      for (let k = 0; k < K; k++) {
        const bList = (dur.birimler && dur.birimler[k]) || [], kb = yer.kBilgi[k], uLim = Math.min(8, bList.length);
        // Yer iki tarafta aynıdır; hattın kaç biriminin olduğu yer adında yazar.
        for (const sl of yer.slot[k]) { o3.position.set(sl.x, 0, sl.z); o3.rotation.set(0, 0, 0); o3.scale.set(hatSx, 1, 1); o3.updateMatrix(); tf.hat.yer(hatN++, o3.matrix); }
        for (let u = 0; u < uLim; u++) {
          const b = bList[u], sl = yer.slot[k][Math.min(u, yer.slot[k].length - 1)];
          if (b.ek) {
            if (ekN >= tf.etEk.length) tf.etEk.push(etYap('ek', tf.ad));
            const ee = tf.etEk[ekN++]; ee.el.dataset.kaynak = kaynaklar[k].ad; ee.el.dataset.birim = String(b.birim);
            etEkle(ee, 'Ek', sl.x, aracY + 0.9, sl.z);
          }
          if (b.satir) {
            o3.position.set(sl.x + aracX * 0.25, 0, sl.z + aracZ * 0.5 + kutular.usta.dz * 0.65); o3.rotation.set(0, 0, 0); o3.scale.set(1, 1, 1); o3.updateMatrix();
            tf.usta.yer(ustaN, o3.matrix); tf.usta.renk(ustaN++, b.ek ? 0x16a34a : 0xffffff);
            const s = b.satir; cizilenNo.add(s.no); let gx = sl.x, gz = sl.z;
            if (oyn && s.baslangic != null) {
              const dt = t - s.baslangic, gs = s.bitis != null ? Math.min(1.5, Math.max(0.05, (s.bitis - s.baslangic) * 0.5)) : 1.5;
              if (dt >= 0 && dt < gs) { const p = dt / gs, sm = p * p * (3 - 2 * p), ai = Number.isInteger(s.asama) && s.asama >= 1 && s.asama <= A ? s.asama - 1 : kAsama[k]; gx = yer.kuyCik[ai].x + (sl.x - yer.kuyCik[ai].x) * sm; gz = yer.kuyCik[ai].z + (sl.z - yer.kuyCik[ai].z) * sm; }
            }
            aracEkle(s, gx, gz, 'is', kaynaklar[k].ad, b.birim, true);
          }
        }
        const gz = dur.gizli && dur.gizli[k];
        if (gz && gz.birim > 0) etEkle(tf.etGiz[k], '+' + gz.birim + ' birim, ' + gz.dolu + ' dolu', kb.cx, kb.h + 1.2, kb.z1 + 0.5); else etGizle(tf.etGiz[k]);
        if (dur.kapali && dur.kapali[k]) {
          o3.position.set(kb.x0 + 0.4, aracY * 0.48, kb.cz); o3.rotation.set(0, 0, 0); o3.scale.set(0.55, aracY * 0.28, kb.d * 0.88); o3.updateMatrix();
          tf.bar.setMatrixAt(barN++, o3.matrix); etEkle(tf.etKap[k], 'Kapalı', kb.x0 + 0.4, aracY + 1.3, kb.cz);
        } else etGizle(tf.etKap[k]);
      }
      for (let i = ekN; i < tf.etEk.length; i++) etGizle(tf.etEk[i]);
      if (oyn && tf.bitenler.length) {
        let lo = 0, hi = tf.bitenler.length;
        while (lo < hi) { const mid = (lo + hi) >> 1; if (tf.bitenler[mid].bitis <= t - 1.5) lo = mid + 1; else hi = mid; }
        for (let i = lo; i < tf.bitenler.length && tf.bitenler[i].bitis <= t; i++) {
          const r = tf.bitenler[i]; if (cizilenNo.has(r.no)) continue;
          const k = kIdx.get(r.kaynak); if (k === undefined) continue;
          const sls = yer.slot[k], sl = sls[clamp((Number(r.birim) || 1) - 1, 0, sls.length - 1)], p = (t - r.bitis) / 1.5, sm = p * p * (3 - 2 * p);
          aracEkle(r, sl.x + aracX * 1.4 * sm, sl.z, 'is', r.kaynak, r.birim, false);
        }
      }
      tf.arac[0].adet(aSay[0]); tf.arac[1].adet(aSay[1]); tf.hat.adet(hatN); tf.usta.adet(ustaN);
      tf.bar.count = barN; if (barN > 0) tf.bar.instanceMatrix.needsUpdate = true;
      for (let i = 0; i < tf.etAd.length; i++) {
        const [et, ad, kuy, no] = tf.etAd[i], yazi = kuy ? ad : ad + ' · ' + adetAl(tf.adetler, kaynaklar[no], no) + ' adet', y = kuy ? yer.kuyEt[no] : yer.kBilgi[no];
        if (kuy) etEkle(et, yazi, y.x, 0, y.z + qH + 3); else etEkle(et, yazi, y.cx, 0, y.z1 + 1.2);
      }
      etiketYerlestir(tf, aktN, vp);
    }
    function yukle(taraf, iz, mudahale, adetler) {
      const tf = taraf === 'sag' ? sag : sol;
      tf.yuklu = true; tf.adetler = adetler; tf.mudahale = Array.isArray(mudahale) ? mudahale : [];
      tf.d.yukle(iz || [], tf.mudahale, adetler);
      const bit = [];
      for (let i = 0; Array.isArray(iz) && i < iz.length; i++) if (iz[i] && iz[i].bitis != null) bit.push(iz[i]);
      bit.sort(function (a, b) { return a.bitis - b.bitis; }); tf.bitenler = bit;
      let deg = false;
      try { const on = tf.d.bak(0); if (on && Array.isArray(on.kuyruk) && on.kuyruk.length > A) { asamaGenislet(on.kuyruk.length); deg = true; } } catch (_e) {}
      for (let k = 0; k < K; k++) {
        const ad = kaynaklar[k].ad;
        const s1 = sol.yuklu ? adetAl(sol.adetler, kaynaklar[k], k) + ekToplam(sol.mudahale, ad) : 0;
        const s2 = sag.yuklu ? adetAl(sag.adetler, kaynaklar[k], k) + ekToplam(sag.mudahale, ad) : 0;
        const y = clamp(Math.max(1, s1, s2), 1, 8); if (y !== kap[k]) { kap[k] = y; deg = true; }
      }
      if (deg) yerlesimKur();
    }
    function ciz(t, oynuyor) {
      sonT = t; sonOyn = Boolean(oynuyor); boyutAl(false);
      R.setScissorTest(false); R.setViewport(0, 0, sonW, sonH); R.clear(); R.setScissorTest(true);
      tarafCiz(sol, t, sonOyn, vpSol); R.setViewport(vpSol.x, vpSol.gy, vpSol.w, vpSol.h); R.setScissor(vpSol.x, vpSol.gy, vpSol.w, vpSol.h); R.render(sol.sahne, kam);
      tarafCiz(sag, t, sonOyn, vpSag); R.setViewport(vpSag.x, vpSag.gy, vpSag.w, vpSag.h); R.setScissor(vpSag.x, vpSag.gy, vpSag.w, vpSag.h); R.render(sag.sahne, kam);
      R.setScissorTest(false);
    }
    function sec(x, y) {
      const vp = x >= vpSol.x && x < vpSol.x + vpSol.w && y >= vpSol.y && y < vpSol.y + vpSol.h ? vpSol : (x >= vpSag.x && x < vpSag.x + vpSag.w && y >= vpSag.y && y < vpSag.y + vpSag.h ? vpSag : null);
      if (!vp) return null;
      ndc2.set(((x - vp.x) / vp.w) * 2 - 1, -(((y - vp.y) / vp.h) * 2 - 1)); ray.setFromCamera(ndc2, kam);
      let en = null, enD = Infinity;
      for (let k = 0; k < K; k++) if (ray.ray.intersectBox(kaynakKutu[k], hitV3)) { const d2 = hitV3.distanceToSquared(kam.position); if (d2 < enD) { enD = d2; en = kaynaklar[k].ad; } }
      return en;
    }
    function sahne(taraf) {
      const tf = taraf === 'sag' ? sag : sol, araclar = [], kalan = [], gizli = [], kapali = [], ek = [];
      for (let i = 0; i < tf.aracN; i++) {
        const r = tf.aracKayit[i]; if (!r.mesh || r.idx >= r.mesh.count) continue;
        r.mesh.getMatrixAt(r.idx, mat4);
        araclar.push({ tur: r.tur, asama: r.asama, yer: r.yer, kaynak: r.kaynak, birim: r.birim, x: mat4.elements[12], z: mat4.elements[14] });
      }
      for (let a = 0; a < A; a++) { const e = tf.etKuy[a], m = e && !e.el.hidden && /^\+(\d+)$/.exec(e.el.textContent); kalan.push(m ? Number(m[1]) : 0); }
      for (let k = 0; k < K; k++) {
        const e = tf.etGiz[k], m = e && !e.el.hidden && /^\+(\d+)\s+birim,\s*(\d+)\s+dolu$/.exec(e.el.textContent);
        gizli.push(m ? { birim: Number(m[1]), dolu: Number(m[2]) } : { birim: 0, dolu: 0 });
        const kp = tf.etKap[k]; if (kp && !kp.el.hidden && kp.el.textContent === 'Kapalı') kapali.push(kp.el.dataset.kaynak);
      }
      for (let i = 0; i < tf.etEk.length; i++) { const e = tf.etEk[i]; if (!e.el.hidden && e.el.textContent === 'Ek') ek.push({ kaynak: e.el.dataset.kaynak, birim: Number(e.el.dataset.birim) }); }
      return { araclar: araclar, kalan: kalan, gizli: gizli, kapali: kapali, ek: ek };
    }
    function gpu() {
      const gl = R.getContext(); if (!gl) return '';
      const dbg = gl.getExtension('WEBGL_debug_renderer_info');
      return String((dbg && gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL)) || gl.getParameter(gl.RENDERER) || '');
    }
    yerlesimKur(); boyutAl(false);
    return { yukle: yukle, ciz: ciz, boyut: function () { boyutAl(true); }, sec: sec, sahne: sahne, gpu: gpu };
  };
})();
