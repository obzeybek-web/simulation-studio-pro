(function(kok){
'use strict';

const OLCU_AD = {
  bekleme_ort: "ortalama bekleme",
  bekleme_en_uzun: "en uzun bekleme",
  asan_pay: "beklemesi eşiği aşanların payı",
  sistem_ort: "gelişten çıkışa ortalama süre",
  biten: "biten iş sayısı",
  red_pay: "geri çevrilenlerin payı",
  terk_pay: "beklemekten vazgeçenlerin payı",
  kuyruk_ort: "kuyrukta bekleyen ortalama iş sayısı",
  doluluk: "doluluk oranı",
  son_bitis: "son işin bitiş anı",
  kaynak_adedi: "kaynak adedi",
}; // dil.OLCULER
const KURAL_AD = {
  sira: "önce gelen önce",
  kisa: "kısa iş önce",
}; // dil.KURALLAR
const PAY_OLCU = new Set(['asan_pay', 'red_pay', 'terk_pay', 'doluluk']);
const SURE_OLCU = new Set(['bekleme_ort', 'bekleme_en_uzun', 'sistem_ort', 'son_bitis']);
const FARK_ALAN = ['kaynak', 'birim', 'baslangic', 'bitis', 'bekleme', 'durum'];
const HATA_METNI = 'Sayfa kendi denetiminden geçmedi. Sonuç gösterilmiyor.';

const $ = id => document.getElementById(id);
const trOndalik = v => (Math.abs(v) < 1e-12 ? 0 : v).toFixed(1).replace('.', ',');
const trSayi = v => String(Number.isInteger(v) ? v : Number(v.toFixed(2))).replace('.', ',');
function bicimOlcu(v, o) {
  if (v === null || v === undefined || !Number.isFinite(v)) return 'ölçülemedi';
  if (PAY_OLCU.has(o.ad)) return '%' + trOndalik(v * 100);
  if (SURE_OLCU.has(o.ad)) return trOndalik(v) + ' dakika';
  return trOndalik(v);
}
function olcuAdi(o) {
  let s = OLCU_AD[o.ad] || o.ad;
  s = s.charAt(0).toLocaleUpperCase('tr') + s.slice(1);
  if (o.esik !== null && o.esik !== undefined) s += ' (eşik ' + String(o.esik).replace('.', ',') + ' dakika)';
  if (o.tur) s += ', yalnız ' + o.tur;
  return s;
}
function saatYaz(t) {
  const m = Math.max(0, Math.floor(t + 1e-9)), g = Math.floor(m / 1440) + 1, k = m % 1440;
  return 'Gün ' + g + ' · ' + String(Math.floor(k / 60)).padStart(2, '0') + '.' + String(k % 60).padStart(2, '0');
}
function ortala(l) {
  let top = 0, n = 0, ek = 0;
  for (let i = 0; i < l.length; i++) if (l[i] !== null && l[i] !== undefined && Number.isFinite(l[i])) {
    const x = l[i], y = top + x;  // Python 3.12 sum() ile aynı düzeltmeli toplam
    ek += Math.abs(top) >= Math.abs(x) ? (top - y) + x : (x - y) + top; top = y; n++;
  }
  return n ? (top + ek) / n : null;
}
function kiyasla(sagV, solV, yon) {
  if (sagV === null || sagV === undefined || solV === null || solV === undefined || !Number.isFinite(sagV) || !Number.isFinite(solV) || sagV === solV) return 0;
  return yon === 'buyult' ? (sagV > solV ? 1 : -1) : (sagV < solV ? 1 : -1);
}
function esitOlcu(a, b) {
  if (a === null || b === null) return a === b;
  if (typeof a !== 'number' || typeof b !== 'number' || !Number.isFinite(a) || !Number.isFinite(b)) return false;
  return Math.abs(a - b) <= 1e-9;
}
function ilkFarkBul(izA, izB) {
  const mA = new Map(), mB = new Map(), anahtarlar = new Set();
  for (const s of izA) { const k = s.no + ':' + s.asama; mA.set(k, s); anahtarlar.add(k); }
  for (const s of izB) { const k = s.no + ':' + s.asama; mB.set(k, s); anahtarlar.add(k); }
  let enKucuk = Infinity;
  for (const k of anahtarlar) {
    const a = mA.get(k), b = mB.get(k);
    let ayri = !a || !b;
    if (!ayri) for (let i = 0; i < FARK_ALAN.length; i++) if (a[FARK_ALAN[i]] !== b[FARK_ALAN[i]]) { ayri = true; break; }
    if (ayri) {
      if (a) enKucuk = Math.min(enKucuk, a.baslangic !== null ? a.baslangic : a.gelis);
      if (b) enKucuk = Math.min(enKucuk, b.baslangic !== null ? b.baslangic : b.gelis);
    }
  }
  if (enKucuk < Infinity) return enKucuk;
  for (const iz of [izA, izB]) for (const s of iz) if (s.baslangic !== null && s.baslangic < enKucuk) enKucuk = s.baslangic;
  return enKucuk < Infinity ? enKucuk : 0;
}

const kararEl = $('karar'), kararUyariEl = $('uyari'), hataEl = $('hata'), tuvalEl = $('sahne'), etiketEl = $('etiketler');
const solEl = $('sol'), sagEl = $('sag'), oynatEl = $('oynat'), saatEl = $('saat');
const dakikaEl = $('dakika'), ilkfarkEl = $('ilkfark'), sonucEl = $('sonuc');
const mTurEl = $('m-tur'), mKaynakEl = $('m-kaynak'), mSureEl = $('m-sure'), mAdetEl = $('m-adet');
const mUygulaEl = $('m-uygula'), mGeriEl = $('m-geri'), mListeEl = $('m-liste');
const secKutu = solEl ? solEl.closest('.secenekler') : null;
const denetimler = [solEl, sagEl, oynatEl, dakikaEl, ilkfarkEl, mTurEl, mKaynakEl, mSureEl, mAdetEl, mUygulaEl, mGeriEl];

const uyariEl = document.createElement('p');
uyariEl.id = 'm-uyari';
uyariEl.setAttribute('role', 'status');
uyariEl.hidden = true;
uyariEl.style.color = 'var(--kotu)';
uyariEl.style.fontSize = '13px';
uyariEl.style.fontWeight = '600';
if (mListeEl && mListeEl.parentNode) mListeEl.parentNode.insertBefore(uyariEl, mListeEl);

let veri = null, model = null, hazirCekim = [], sahne = null, hazir = false;
let surum = 0, simdiT = 0, maksT = 0, aktifIlkFark = 0, oynuyor = false, rafId = 0, sonTs = 0;
let sol = null, sag = null, solIz = [], sagIz = [], sonSagL = [], mudahale = [], sonAdet = '1';
let sonGelecek = { n: 0, iyi: 0, kotu: 0, esit: 0 }, sonOrt = { sol: null, sag: null };

function secenekAdi(idx) {
  const k = model.karar;
  if (!k || idx === null || idx === undefined) return '';
  const d = k.secenekler[idx];
  return k.alan === 'adet' ? k.kaynak + ' ' + d + ' adet' : (KURAL_AD[d] || String(d));
}
function secenekAdetleri(sec) {
  const k = model.karar, d = (k && sec !== null && sec !== undefined) ? k.secenekler[sec] : null;
  return model.kaynaklar.map(r => (d !== null && k.alan === 'adet' && r.ad === k.kaynak) ? d : r.adet);
}
function tabanKiyas(idx) {
  const kI = model.olculer.length;
  return veri.taban[idx].map(r => r[kI]);
}
function uyar(metin) {
  uyariEl.textContent = metin || '';
  uyariEl.hidden = !metin;
}
function zamanYaz(t) {
  saatEl.textContent = saatYaz(t);
  dakikaEl.value = String(t);
}
function adetSakla() {
  if (!mAdetEl) return;
  const s = mAdetEl.value.trim(), n = Number(s);
  if (s && !(mAdetEl.validity && mAdetEl.validity.badInput) && Number.isInteger(n) && n >= 1 && n <= 20) sonAdet = String(n);
}
function turGuncelle() {
  if (!mAdetEl || !mTurEl) return;
  if (mTurEl.value === 'kapat') {
    adetSakla();
    mAdetEl.value = '';
    mAdetEl.placeholder = 'tamamı';
    mAdetEl.disabled = true;
  } else {
    mAdetEl.disabled = !hazir;
    mAdetEl.placeholder = '';
    if (!mAdetEl.value.trim()) mAdetEl.value = sonAdet;
  }
}
function hataKapat() {
  hazir = false;
  oynuyor = false;
  if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
  if (hataEl) { hataEl.textContent = HATA_METNI; hataEl.hidden = false; }
  if (kararEl) kararEl.textContent = '';
  if (kararUyariEl) { kararUyariEl.textContent = ''; kararUyariEl.hidden = true; }
  if (sonucEl) sonucEl.textContent = '';
  uyar('');
  for (const el of denetimler) if (el) el.disabled = true;
}
function kararYaz() {
  const s = veri.sonuc.oneri, d = s.neden, kOlcu = model.amac.olcu, kYon = model.amac.yon, G = veri.gelecek;
  if (kararUyariEl) {
    if (s && s.uyari) {
      const adlar = (s.belirsiz || []).map(no => secenekAdi(no - 1));
      kararUyariEl.textContent = s.uyari + ' Belirsiz: ' + adlar.join(', ') + '.';
      kararUyariEl.hidden = false;
    } else {
      kararUyariEl.textContent = '';
      kararUyariEl.hidden = true;
    }
  }
  if (!model.karar || d === 'karar-yok') {
    kararEl.textContent = olcuAdi(kOlcu) + ' ortalama ' + bicimOlcu(ortala(tabanKiyas(0)), kOlcu) + '. Sağdaki sahnede bir hattı kapatın ya da ekip ekleyin.';
    return;
  }
  if (d === 'uygun-yok') { kararEl.textContent = 'Hiçbir seçenek koşulları sağlamıyor.'; return; }
  if (d === 'belirsiz') { kararEl.textContent = 'Hangi seçeneğin koşulu sağladığı belirsiz.'; return; }
  if (d === 'amac-yok') { kararEl.textContent = 'Seçenekler yan yana; amaç verilmediği için öneri yok.'; return; }
  const oIdx = s.no - 1, ad = secenekAdi(oIdx), fark = s.fark;
  if (fark && fark.rakip !== null && fark.rakip !== undefined) {
    const rIdx = fark.rakip - 1, rAd = secenekAdi(rIdx);
    if (fark.kesin) {
      if (veri.amac_kiyas) {
        const aL = tabanKiyas(oIdx), bL = tabanKiyas(rIdx);
        let k = 0;
        for (let g = 0; g < G; g++) if (kiyasla(aL[g], bL[g], kYon) > 0) k++;
        kararEl.textContent = 'Öneri: ' + ad + '. ' + G + ' gelecekten ' + k + ' tanesinde ' + rAd + ' seçeneğinden daha iyi.';
      } else {
        kararEl.textContent = 'Öneri: ' + ad + '. Koşulları sağlayan seçenekler içinde amaca en uygunu; ikincisi ' + rAd + '.';
      }
    } else {
      kararEl.textContent = 'Öneri: ' + ad + '. ' + rAd + ' seçeneğiyle fark kesin değil.';
    }
  } else {
    kararEl.textContent = 'Öneri: ' + ad + '. Kıyaslanabilir ikinci seçenek yok.';
  }
}
function listeYaz() {
  mListeEl.textContent = '';
  for (let i = 0; i < mudahale.length; i++) {
    const x = mudahale[i], li = document.createElement('li');
    const tur = x.tur === 'kapat' ? 'Hattı kapat' : '+' + x.adet + ' ekip';
    const sure = x.sure === null ? 'sonuna kadar' : trSayi(x.sure) + ' dk';
    li.textContent = (i + 1) + '. ' + x.kaynak + ' · ' + tur + ' · ' + saatYaz(x.an) + ' · ' + sure;
    mListeEl.appendChild(li);
  }
}
function yanitla(solYenile, sagYenile, surumArtir) {
  const kOlcu = model.amac.olcu, kYon = model.amac.yon, kI = model.olculer.length, G = veri.gelecek;
  const solL = tabanKiyas(sol === null ? 0 : sol);
  let sagL = sonSagL, rSon = 0;
  if (solYenile) {
    const r0 = kok.SSPMotor.kos(model, veri.acik, hazirCekim[0], sol, [], true);
    solIz = r0.iz;
    if (r0.son > rSon) rSon = r0.son;
    sahne.yukle('sol', solIz, [], secenekAdetleri(sol));
  }
  if (sagYenile) {
    if (mudahale.length === 0 && sol === sag && solYenile) {
      sagIz = solIz;
      sagL = solL;
    } else {
      const r0 = kok.SSPMotor.kos(model, veri.acik, hazirCekim[0], sag, mudahale, true);
      sagIz = r0.iz;
      if (r0.son > rSon) rSon = r0.son;
      if (mudahale.length === 0) {
        sagL = tabanKiyas(sag === null ? 0 : sag);
      } else {
        sagL = new Array(G);
        sagL[0] = r0.olculer[kI];
        for (let g = 1; g < G; g++) sagL[g] = kok.SSPMotor.kos(model, veri.acik, hazirCekim[g], sag, mudahale, false).olculer[kI];
      }
    }
    sahne.yukle('sag', sagIz, mudahale.map(x => ({ tur: x.tur, kaynak: x.kaynak, an: x.an, sure: x.sure, adet: x.adet })), secenekAdetleri(sag));
  }
  sonSagL = sagL;
  if ((model.ufuk === null || model.ufuk === undefined) && rSon > maksT) { maksT = rSon; dakikaEl.max = String(maksT); }
  if (surumArtir) aktifIlkFark = ilkFarkBul(solIz, sagIz);
  sahne.ciz(simdiT, oynuyor);
  let iyi = 0, kotu = 0, esit = 0;
  for (let g = 0; g < G; g++) {
    const c = kiyasla(sagL[g], solL[g], kYon);
    if (c > 0) iyi++; else if (c < 0) kotu++; else esit++;
  }
  const oSol = ortala(solL), oSag = ortala(sagL);
  sonGelecek = { n: G, iyi, kotu, esit };
  sonOrt = { sol: oSol, sag: oSag };
  if (mudahale.length === 0) {
    sonucEl.textContent = 'Müdahale yok.';
  } else {
    sonucEl.textContent = olcuAdi(kOlcu) + ' ' + bicimOlcu(oSol, kOlcu) + ' yerine ' + bicimOlcu(oSag, kOlcu)
      + '. ' + G + ' gelecekten ' + iyi + ' tanesinde daha iyi, ' + kotu + ' tanesinde daha kötü.'
      + (G < 20 ? ' Gelecek sayısı az, yön güvenilir değil.' : '');
  }
  listeYaz();
  if (surumArtir) { surum++; sonucEl.dataset.surum = String(surum); }
}
function durdur(cizilsin) {
  oynuyor = false;
  if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
  if (oynatEl) oynatEl.textContent = 'Oynat';
  if (cizilsin && hazir && sahne) sahne.ciz(simdiT, false);
}
function adim(ts) {
  rafId = 0;
  if (!oynuyor || !hazir) return;
  if (sonTs) {
    const dt = Math.min(0.1, Math.max(0, (ts - sonTs) / 1000));
    simdiT += dt * Math.max(1, maksT / 30);
    if (simdiT >= maksT) { simdiT = maksT; zamanYaz(simdiT); durdur(true); return; }
    zamanYaz(simdiT);
    sahne.ciz(simdiT, true);
  }
  sonTs = ts;
  rafId = requestAnimationFrame(adim);
}
function uygula() {
  if (!hazir) return;
  if (mudahale.length >= 8) { uyar('En çok 8 müdahale eklenebilir.'); return; }
  const tur = mTurEl.value, kaynak = mKaynakEl.value;
  if (!kaynak) { uyar('Geçerli bir kaynak seçin.'); return; }
  if (simdiT < 0 || simdiT > 1e9 || (model.ufuk !== null && model.ufuk !== undefined && simdiT >= model.ufuk)) {
    uyar('Müdahale anı ufuktan önce olmalıdır.'); return;
  }
  if (mSureEl.validity && mSureEl.validity.badInput) { uyar('Süre sıfırdan büyük bir sayı olmalıdır.'); return; }
  let sure = null;
  const sureStr = mSureEl.value.trim().replace(',', '.');
  if (sureStr !== '') {
    const d = Number(sureStr);
    if (!Number.isFinite(d) || d <= 0 || d > 1e9) { uyar('Süre sıfırdan büyük bir sayı olmalıdır.'); return; }
    sure = d;
  }
  let adet = null;
  if (tur === 'ekle') {
    if (mAdetEl.validity && mAdetEl.validity.badInput) { uyar('Adet 1 ile 20 arasında tam sayı olmalıdır.'); return; }
    const n = Number(mAdetEl.value.trim());
    if (!mAdetEl.value.trim() || !Number.isInteger(n) || n < 1 || n > 20) { uyar('Adet 1 ile 20 arasında tam sayı olmalıdır.'); return; }
    adet = n;
  }
  uyar('');
  mudahale.push({ tur, kaynak, an: simdiT, sure, adet });
  yanitla(false, true, true);
}

kok.SSPCanli = {
  bilgi() {
    return {
      surum, t: simdiT, oynuyor, sol, sag,
      mudahale: mudahale.map(x => ({ tur: x.tur, kaynak: x.kaynak, an: x.an, sure: x.sure, adet: x.adet })),
      gelecek: { n: sonGelecek.n, iyi: sonGelecek.iyi, kotu: sonGelecek.kotu, esit: sonGelecek.esit },
      ort: { sol: sonOrt.sol, sag: sonOrt.sag },
      gpu: sahne ? sahne.gpu() : null,
      hazir
    };
  },
  iz(taraf) { return taraf === 'sol' ? solIz : taraf === 'sag' ? sagIz : null; },
  git(t) {
    if (!hazir || typeof t !== 'number' || !Number.isFinite(t)) return;
    durdur(false);
    simdiT = Math.max(0, Math.min(maksT, t));
    zamanYaz(simdiT);
    sahne.ciz(simdiT, false);
  },
  sahne(taraf) { return hazir && sahne ? sahne.sahne(taraf) : null; }
};

function baslat() {
  try {
    const veriEl = $('veri');
    veri = JSON.parse(veriEl ? veriEl.textContent : '');
  } catch (_) { return hataKapat(); }
  if (!veri || veri.sema !== 'canli-1' || !veri.model || !Array.isArray(veri.acik) || !Array.isArray(veri.cekim) || !Array.isArray(veri.taban)) return hataKapat();
  const G = veri.gelecek;
  model = veri.model;
  if (!Number.isInteger(G) || G < 1 || veri.cekim.length !== G || !model.amac || !model.amac.olcu || !Array.isArray(model.kaynaklar) || !Array.isArray(model.olculer)) return hataKapat();
  if (!kok.SSPMotor || typeof kok.SSPMotor.hazirla !== 'function' || typeof kok.SSPMotor.kos !== 'function') return hataKapat();
  if (typeof WebGL2RenderingContext === 'undefined' || !kok.SSP3B || kok.SSP3B.hata || typeof kok.canliSahne !== 'function') return hataKapat();
  const secSay = model.karar ? model.karar.secenekler.length : 1;
  if (veri.taban.length !== secSay) return hataKapat();
  try {
    hazirCekim = veri.cekim.map(c => kok.SSPMotor.hazirla(c));
    for (let s = 0; s < secSay; s++) {
      if (!Array.isArray(veri.taban[s]) || veri.taban[s].length !== G) return hataKapat();
      for (let g = 0; g < G; g++) {
        const d = kok.SSPMotor.kos(model, veri.acik, hazirCekim[g], model.karar ? s : null, [], false), bek = veri.taban[s][g];
        if (!Array.isArray(bek) || d.olculer.length !== bek.length) return hataKapat();
        for (let j = 0; j < bek.length; j++) if (!esitOlcu(d.olculer[j], bek[j])) return hataKapat();
      }
    }
    sahne = kok.canliSahne(tuvalEl, etiketEl, model, veri.acik);
    if (!sahne || kok.SSP3B.hata) return hataKapat();
  } catch (_) { return hataKapat(); }

  for (const k of model.kaynaklar) { const o = document.createElement('option'); o.value = k.ad; o.textContent = k.ad; mKaynakEl.appendChild(o); }
  if (model.karar) {
    sol = veri.sol; sag = veri.sag;
    for (let i = 0; i < secSay; i++) {
      const etiket = (i + 1) + ' · ' + secenekAdi(i);
      for (const el of [solEl, sagEl]) { const o = document.createElement('option'); o.value = String(i); o.textContent = etiket; el.appendChild(o); }
    }
    solEl.value = String(sol); sagEl.value = String(sag);
    if (secKutu) secKutu.hidden = false;
  } else {
    sol = null; sag = null;
    if (secKutu) secKutu.hidden = true;
  }
  maksT = (model.ufuk !== null && model.ufuk !== undefined) ? model.ufuk : 0;
  dakikaEl.min = '0'; dakikaEl.step = 'any'; dakikaEl.max = String(maksT);
  aktifIlkFark = (typeof veri.ilk_fark === 'number' && Number.isFinite(veri.ilk_fark)) ? veri.ilk_fark : 0;
  simdiT = aktifIlkFark;
  hazir = true;
  turGuncelle();
  kararYaz();
  yanitla(true, true, false);
  if (simdiT > maksT) { maksT = simdiT; dakikaEl.max = String(maksT); }
  zamanYaz(simdiT);
  hataEl.hidden = true;

  solEl.addEventListener('change', () => { if (!hazir) return; sol = Number(solEl.value); uyar(''); yanitla(true, false, true); });
  sagEl.addEventListener('change', () => { if (!hazir) return; sag = Number(sagEl.value); uyar(''); yanitla(false, true, true); });
  mTurEl.addEventListener('change', turGuncelle);
  mAdetEl.addEventListener('input', adetSakla);
  mUygulaEl.addEventListener('click', uygula);
  mGeriEl.addEventListener('click', () => { if (!hazir || !mudahale.length) return; uyar(''); mudahale.pop(); yanitla(false, true, true); });
  oynatEl.addEventListener('click', () => {
    if (!hazir) return;
    if (oynuyor) { durdur(true); return; }
    if (simdiT >= maksT - 1e-9) { simdiT = 0; zamanYaz(simdiT); sahne.ciz(simdiT, false); }
    oynuyor = true; oynatEl.textContent = 'Durdur'; sonTs = 0; rafId = requestAnimationFrame(adim);
  });
  dakikaEl.addEventListener('input', () => { if (!hazir) return; simdiT = Number(dakikaEl.value); sonTs = 0; zamanYaz(simdiT); sahne.ciz(simdiT, oynuyor); });
  ilkfarkEl.addEventListener('click', () => { if (hazir) kok.SSPCanli.git(aktifIlkFark); });
  tuvalEl.addEventListener('click', ev => {
    if (!hazir || !sahne) return;
    const r = tuvalEl.getBoundingClientRect(), ad = sahne.sec(ev.clientX - r.left, ev.clientY - r.top);
    if (ad && model.kaynaklar.some(k => k.ad === ad)) mKaynakEl.value = ad;
  });
  kok.addEventListener('resize', () => { if (!hazir || !sahne) return; sahne.boyut(); sahne.ciz(simdiT, oynuyor); });
}

baslat();
})(typeof window === 'undefined' ? globalThis : window);
