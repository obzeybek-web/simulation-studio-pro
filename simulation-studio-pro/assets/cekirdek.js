;(function () {
  'use strict';
  const BILESEN = { 5121: Uint8Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array };
  const BOYUT = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 };
  let modeller = Object.create(null), ilkGeo = new WeakMap();
  const kopyalar = new WeakMap(), sonKare = new Map();
  let ciziciSayi = 0, kareAcik = false;
  function tara(nesne, harita) {
    if (!nesne || !nesne.visible) return;
    const kayit = kopyalar.get(nesne);
    if (kayit) {
      let c = 0;
      for (let i = 0; i < kayit.mesler.length; i++) if (kayit.mesler[i].visible) { c = kayit.mesler[i].count; break; }
      if (c > 0) harita[kayit.ad] = (harita[kayit.ad] || 0) + c;
      return;
    }
    if (nesne.isMesh && nesne.geometry) {
      const ad = ilkGeo.get(nesne.geometry);
      const c = ad ? (nesne.isInstancedMesh ? nesne.count : 1) : 0;
      if (c > 0) harita[ad] = (harita[ad] || 0) + c;
    }
    const cocuklar = nesne.children;
    for (let i = 0; cocuklar && i < cocuklar.length; i++) tara(cocuklar[i], harita);
  }
  function cizici(secenekler) {
    const r = new window.THREE.WebGLRenderer(secenekler);
    ciziciSayi += 1;
    const eskiRender = r.render;
    r.render = function (sahne) {
      const donus = eskiRender.apply(this, arguments);
      if (!kareAcik || sonKare.has(sahne)) {
        sonKare.clear();
        if (!kareAcik) { kareAcik = true; Promise.resolve().then(function () { kareAcik = false; }); }
      }
      const h = Object.create(null);
      tara(sahne, h);
      sonKare.set(sahne, h);
      return donus;
    };
    return r;
  }
  const GLB_OZET = [516560, 0xa2d2a3f3]; // assets/modeller.glb: bayt sayısı ve FNV-1a özeti; dosya değişirse güncellenir.
  function glbOku(b64) {
    const T = window.THREE;
    if (typeof b64 !== 'string' || !b64.length) throw new Error('Bos GLB');
    const ham = atob(b64), u = new Uint8Array(ham.length);
    for (let i = 0; i < ham.length; i++) u[i] = ham.charCodeAt(i);
    let oz = 0x811c9dc5;
    for (let i = 0; i < u.length; i++) oz = Math.imul(oz ^ u[i], 0x01000193);
    if (u.length !== GLB_OZET[0] || (oz >>> 0) !== GLB_OZET[1]) throw new Error('GLB ozeti');
    if (u.byteLength < 28) throw new Error('Kisa GLB');
    const dv = new DataView(u.buffer), toplam = dv.getUint32(8, true);
    if (dv.getUint32(0, true) !== 0x46546c67 || dv.getUint32(4, true) !== 2 || toplam < 28 || toplam > u.byteLength) throw new Error('GLB basligi');
    const binBas = 20 + dv.getUint32(12, true);
    if (dv.getUint32(16, true) !== 0x4e4f534a || binBas + 8 > toplam) throw new Error('GLB JSON');
    const binUz = dv.getUint32(binBas, true), binVeri = binBas + 8;
    if (dv.getUint32(binBas + 4, true) !== 0x004e4942 || binVeri + binUz > toplam) throw new Error('GLB BIN');
    const j = JSON.parse(new TextDecoder().decode(u.subarray(20, binBas)));
    if (!j || !Array.isArray(j.nodes) || !Array.isArray(j.meshes) || !Array.isArray(j.accessors) || !Array.isArray(j.bufferViews)) throw new Error('GLB yapisi');
    function erisim(idx) {
      if (!Number.isInteger(idx) || idx < 0 || idx >= j.accessors.length) throw new Error('Erisim');
      const a = j.accessors[idx], bv = a && Number.isInteger(a.bufferView) ? j.bufferViews[a.bufferView] : null;
      const k = a ? BOYUT[a.type] : 0, C = a ? BILESEN[a.componentType] : null;
      if (!bv || (bv.buffer || 0) !== 0 || !k || !C || !Number.isInteger(a.count) || a.count <= 0) throw new Error('Erisim tanimi');
      const adim = k * C.BYTES_PER_ELEMENT, bvOff = bv.byteOffset || 0, aOff = a.byteOffset || 0, bayt = a.count * adim;
      if ((bv.byteStride && bv.byteStride !== adim) || bvOff < 0 || aOff < 0 || (typeof bv.byteLength === 'number' && aOff + bayt > bv.byteLength) || binVeri + bvOff + aOff + bayt > binVeri + binUz) throw new Error('Tampon siniri');
      return new T.BufferAttribute(new C(u.buffer.slice(binVeri + bvOff + aOff, binVeri + bvOff + aOff + bayt)), k);
    }
    const malzemeler = (Array.isArray(j.materials) ? j.materials : []).map(function (m) {
      const pbr = (m && m.pbrMetallicRoughness) || {};
      const cf = Array.isArray(pbr.baseColorFactor) && pbr.baseColorFactor.length >= 3 ? pbr.baseColorFactor : [1, 1, 1, 1];
      const mat = new T.MeshStandardMaterial({
        name: (m && m.name) || '', color: new T.Color(cf[0], cf[1], cf[2]),
        metalness: typeof pbr.metallicFactor === 'number' ? pbr.metallicFactor : 1,
        roughness: typeof pbr.roughnessFactor === 'number' ? pbr.roughnessFactor : 1,
        side: m && m.doubleSided ? T.DoubleSide : T.FrontSide,
      });
      return { mat: mat, boya: Boolean(m && m.name === 'boya') };
    });
    const yeni = Object.create(null), yeniIlk = new WeakMap();
    let yedekMat = null;
    for (let i = 0; i < j.nodes.length; i++) {
      const nd = j.nodes[i];
      if (!nd || nd.mesh === undefined) continue;
      if (!nd.name || !Number.isInteger(nd.mesh) || nd.mesh < 0 || nd.mesh >= j.meshes.length) throw new Error('Dugum');
      const ag = j.meshes[nd.mesh];
      if (!ag || !Array.isArray(ag.primitives) || !ag.primitives.length) throw new Error('Ag');
      const parcalar = ag.primitives.map(function (p) {
        if (!p || !p.attributes) throw new Error('Ilkel');
        const pos = erisim(p.attributes.POSITION), nor = erisim(p.attributes.NORMAL), ind = erisim(p.indices);
        if (pos.itemSize !== 3 || nor.itemSize !== 3 || pos.count !== nor.count || ind.itemSize !== 1 || ind.array instanceof Float32Array) throw new Error('Geometri');
        const g = new T.BufferGeometry();
        g.setAttribute('position', pos); g.setAttribute('normal', nor); g.setIndex(ind);
        let mt;
        if (p.material !== undefined) {
          if (!Number.isInteger(p.material) || p.material < 0 || p.material >= malzemeler.length) throw new Error('Malzeme');
          mt = malzemeler[p.material];
        } else { mt = yedekMat || (yedekMat = { mat: new T.MeshStandardMaterial(), boya: false }); }
        return Object.freeze({ geometry: g, material: mt.mat, boya: mt.boya });
      });
      yeni[nd.name] = Object.freeze(parcalar);
      yeniIlk.set(parcalar[0].geometry, nd.name);
    }
    if (!Object.keys(yeni).length) throw new Error('Model yok');
    return { yeni: yeni, yeniIlk: yeniIlk };
  }
  function yukle(b64) {
    try {
      const res = glbOku(b64);
      modeller = res.yeni; ilkGeo = res.yeniIlk; api.hata = false;
    } catch (_e) {
      modeller = Object.create(null); ilkGeo = new WeakMap(); api.hata = true;
    }
  }
  function model(ad) {
    if (api.hata) throw new Error('Model kitapligi yuklenemedi');
    if (!Object.prototype.hasOwnProperty.call(modeller, ad)) throw new Error('Bilinmeyen model: ' + ad);
    return modeller[ad];
  }
  function kopyala(ad, n, secenekler) {
    const T = window.THREE, parcalar = model(ad);
    const kapasite = Math.max(0, Math.floor(Number(n) || 0));
    const golge = !secenekler || secenekler.golge === undefined ? true : Boolean(secenekler.golge);
    const grup = new T.Group(), mesler = [], boyaMesler = [];
    for (let i = 0; i < parcalar.length; i++) {
      const p = parcalar[i], m = new T.InstancedMesh(p.geometry, p.material, kapasite);
      m.count = 0; m.frustumCulled = false; m.castShadow = m.receiveShadow = golge;
      grup.add(m); mesler.push(m);
      if (p.boya) boyaMesler.push(m);
    }
    kopyalar.set(grup, { ad: ad, mesler: mesler });
    let bitti = false;
    const geciciRenk = new T.Color();
    return {
      grup: grup,
      yer: function (i, matris) {
        if (bitti || i < 0 || i >= kapasite) return;
        for (let j = 0; j < mesler.length; j++) { mesler[j].setMatrixAt(i, matris); mesler[j].instanceMatrix.needsUpdate = true; }
      },
      renk: function (i, r) {
        if (bitti || i < 0 || i >= kapasite || !boyaMesler.length) return;
        const c = r && r.isColor ? r : geciciRenk.set(r);
        for (let j = 0; j < boyaMesler.length; j++) {
          const m = boyaMesler[j];
          if (!m.instanceColor) m.instanceColor = new T.InstancedBufferAttribute(new Float32Array(kapasite * 3).fill(1), 3);
          m.setColorAt(i, c); m.instanceColor.needsUpdate = true;
        }
      },
      adet: function (k) {
        if (bitti) return;
        const c = Math.max(0, Math.min(kapasite, Math.floor(Number(k) || 0)));
        for (let j = 0; j < mesler.length; j++) mesler[j].count = c;
      },
      bitir: function () {
        if (bitti) return;
        bitti = true; kopyalar.delete(grup);
        for (let j = 0; j < mesler.length; j++) { mesler[j].count = 0; mesler[j].dispose(); }
        grup.clear(); if (grup.parent) grup.parent.remove(grup);
        mesler.length = 0; boyaMesler.length = 0;
      },
    };
  }
  function sayac() {
    const cizilen = {};
    sonKare.forEach(function (harita) { for (const ad in harita) cizilen[ad] = (cizilen[ad] || 0) + harita[ad]; });
    return { cizici: ciziciSayi, cizilen: cizilen };
  }
  const api = { cizici: cizici, model: model, kopyala: kopyala, yukle: yukle, sayac: sayac, hata: false };
  window.SSP3B = api;
})();
