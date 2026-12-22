# Simulation Studio Pro

**0.6.0 · İlk P3 deneyi** · Türkçe isteklerle görev, kuyruk ve yatırım senaryolarını yerel olarak karşılaştıran bir agent skill ve Python araç takımı.

[3B demoyu aç](https://obzeybek-web.github.io/simulation-studio-pro/) · [Skill paketini indir](https://github.com/obzeybek-web/simulation-studio-pro/releases/download/v0.6.0/simulation-studio-pro.zip) · [Kullanım kılavuzu](./BASLA.md) · [Kabul sonuçları](./KABUL.md) · [Skill](./simulation-studio-pro/SKILL.md)

## Beş yıllık bakım kapasitesini karşılaştırın

[Canlı demoda](https://obzeybek-web.github.io/simulation-studio-pro/) **2028** yılını seçin. Aynı talep altında, solda mevcut dört hattı ve sağda beşinci hattın açıldığı planı karşılaştırın. Sağ panelde yalnız ekip aktarımına geçin. Hat sayısı sınırlı kaldığında karşılanamayan iş sayısının nasıl değiştiğine bakın. **2030** yılında ikinci ilave hat devreye girer.

[Çevrimdışı HTML](https://github.com/obzeybek-web/simulation-studio-pro/releases/download/v0.6.0/karsilastirma.html) · [Fizibilite](./FIZIBILITE.md) · [Deney kaydı](./Deney/sonuc.json) · [Yerleşim](./Deney/yerlesim.svg) · [Blender](./Saha.blend) · [4K film](./Deney.mp4)

Deney sentetiktir. Yirmi iki takvim arasındaki sıralama örnek maliyetlere, talebe ve kapasite sınırlarına bağlıdır. Gerçek saha veya yatırım onayı verilmez. Çevrimdışı HTML bağımsız çalışır. Python komutları bilgisayarınızda çalışır.

## Önceki kuyruk deneyini açın

[Akış Laboratuvarı](./Akis-Laboratuvari.html) dosyasını indirip tarayıcıda açın. Sunucu ve internet gerekmez. Zamanı 24. dakikaya getirin, **B · Güney** için **Kaynak ekle** seçeneğini kullanın ve 90. dakikaya ilerleyin. Sentetik örnekte tamamlanan iş sayısı 33’ten 40’a çıkar, bekleyen iş sayısı 7’den 0’a iner. Zaman çizelgesinden geriye giderek başka bir seçimi deneyebilirsiniz.

## Türkçe isteği sınayın

ZIP’i açın veya depoyu klonlayın. Aşağıdaki komutları `SKILL.md` ile aynı klasörde, Python 3.12 ile çalıştırın. Depoyu klonladıysanız önce `cd simulation-studio-pro` komutuyla iç klasöre geçin.

```powershell
python -B -X utf8 scripts/lab.py kontrol
python -B -X utf8 scripts/lab.py yorumla "Beklemeyi 1,5 saat azalt, bir ekip ekle ama C’yi başlatma."
python -B -X utf8 scripts/lab.py dene --ornek ay --cikti ocak1
python -B -X utf8 scripts/lab.py dogrula --kayit ocak1
```

İlk komut 81 dosyanın özetini kontrol eder. İkinci komut 90 dakikalık bir hedef, ekip ekleme isteği ve kapsamlı deney yasağı içeren bir taslak üretir. Son iki komut ayrı bir örnek çalıştırır ve sonucunu doğrular. Karşılaştırmayı `ocak1/rapor.html` dosyasından açın. Yeni bir koşu için boş bir çıktı yolu seçin.

## Kararın hangi koşulda değiştiğini görün

Aşağıdaki önceki 0.5.1 sürümüne ait iki sentetik örnekte yalnızca reel iskonto oranı değişir. Bu tablo, beş yıllık P3 deneyinden ayrıdır.

| İskonto | Yatırım yılı | Baz plana göre tasarruf | Kayıtlar |
|---|---:|---:|---|
| %10 | 1 | 2.906,62 TL | [Panel](./Akis-Laboratuvari.html) · [Rapor](./Belgeler/karar.pdf) · [Veriler ve düzenlenebilir belgeler](./Belgeler/) |
| %20 | 2 | 810,35 TL | [Panel](./Analiz-20.html) · [Rapor](./Belgeler-20/karar.pdf) · [Veriler ve düzenlenebilir belgeler](./Belgeler-20/) |

## Kapsam ve bilinen sınırlar

- Örnekler sentetiktir. Gerçek bir işletme kararı için girişleri ve modeli bağımsız olarak doğrulayın.
- Türkçe yorumlama sınırlı kalıpları destekler. Süreleri ayraçsız tam dakika yazın. CSV ve `--kesim` için `1.000` reddedilir. `1 500 dakika` incelemeye ayrılır. `1 bin 500 dakika` önizlemesinde 500 görünebilir, yürütme engellenir. `1500 dakika` yazın. Saat on için `10:00` kullanın, `10.00` on dakika okunur.
- İkinci fiziksel cihaz ve farklı tarayıcı motoru (T09b), beş yeni kullanıcı (T11b), gerçek mikrofon ve saha doğrulaması açık.
- Temel komutlar standart Python kütüphanesini kullanır. [Ek bağımlılıkların sürümleri](./simulation-studio-pro/references/lock.json) ve [belge üretimi koşulları](./simulation-studio-pro/references/publish.md) ayrı belirtilmiştir. Testleri `python -B -X utf8 -m unittest discover -s tests -v` ile çalıştırın. Ek paketler eksikse ilgili testler atlanır.
- [391 hedef](./simulation-studio-pro/references/scope.csv), [143 P2 bağlantısı](./simulation-studio-pro/references/status.csv) ve [53 P3 kaydı](./simulation-studio-pro/references/p3.csv) geliştirme kapsamını gösterir. Kabul düzeyleri [test kaydında](./KABUL.md) açıklanmıştır.

## Paket bütünlüğü

`simulation-studio-pro.zip` SHA-256

```text
05902b33b5203e7c5b0c9303a912a72e072113b97afbb576caf9f6efe17c31b0
```

Depo, doğrulanmış 0.6.0 skill dizinini ve [ZIP paketini](./simulation-studio-pro.zip) aynı baytlarla içerir. GitHub Pages, `docs/index.html` içindeki tek dosyalık demoyu sunar. Bu dosya ve `Deney/karsilastirma.html` birebir aynıdır. [Three.js lisans bildirimi](./simulation-studio-pro/assets/LICENSE-three.txt) bu bileşene aittir. Proje geneli için ayrıca lisans belirtilmemiştir.

## English summary

Simulation Studio Pro 0.6.0 adds a five-year synthetic capacity study and fixes two ambiguous duration formats. It combines a Turkish-language agent skill with local Python simulations and offline dashboards. Download the HTML panels to explore synthetic scenarios, or unpack the ZIP and run the commands above with Python 3.12. Use integer minutes without grouping separators. Field, microphone, second-device and new-user validation remain open.
