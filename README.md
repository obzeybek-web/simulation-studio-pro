# Simulation Studio Pro

**0.6.8 · Ortak saatte saha akışı ve erken uyarı** · Türkçe isteklerle görev, kuyruk ve yatırım senaryolarını yerel olarak karşılaştıran bir agent skill ve Python araç takımı.

[3B sahayı aç](https://obzeybek-web.github.io/simulation-studio-pro/saha-akis/) · [Erken uyarıyı aç](https://obzeybek-web.github.io/simulation-studio-pro/erken-uyari/) · [Skill paketini indir](https://github.com/obzeybek-web/simulation-studio-pro/releases/download/v0.6.8/simulation-studio-pro.zip) · [Başlangıç](./docs/saha-akis/BASLA.md) · [Sürüm notları](./docs/saha-akis/SURUM.md) · [Skill](./simulation-studio-pro/SKILL.md)

## Öğle yük treni neden lokomotifsiz kalıyor?

Döner köprü, manevra ekibi, ambar, kritik parça ve son test aynı günde birbirini bekletiyor. Sentetik örnekte dört görevden biri aksıyor. Lokomotif 13:41'de hazır oluyor, ihtiyaç 11:15'te. **Kritik parça stokunu bir artırmak tek başına yetmiyor**, çünkü sıra test hattına ve serbest bırakma yetkilisine kayıyor. Stok ile erken serbest bırakma birlikte yetiyor.

| Temel koşul | Mevcut düzen | Öneri, dört değişiklik |
|---|---|---|
| Aksayan görev | 1 | 0 |
| Plandaki araçların toplam gecikmesi | 167 dk | 0 dk |
| Hazır olana kadar beklemenin toplamı | 662 dk | 265 dk |

[3B sahada](https://obzeybek-web.github.io/simulation-studio-pro/saha-akis/) **İlk fark** düğmesine basın. İki düzenin 05:31'de ayrıldığı an yan yana görünür. **Başlat** ikisini aynı saatte yürütür. Görev adına basınca gecikmenin neden zinciri açılır. Öneri de her koşulda yetmez: test kalırsa, köprü bir saat kapanırsa veya ambar geç açılırsa en az bir görev aksar. [Tek değişiklik yeter mi?](https://obzeybek-web.github.io/simulation-studio-pro/saha-akis/Karsi-Tek-Degisiklik/saha-akis.html) sayfası bu yüzden öneri vermez.

## Önümüzdeki hafta hangi araca inceleme ayırmalı?

[Erken uyarı deneyi](https://obzeybek-web.github.io/simulation-studio-pro/erken-uyari/) sentetik filoda bir risk modelini basit sıra kuralıyla kıyaslar. Kilitli 76 haftada model 153 arızanın 83'ünü, basit kural 60'ını listeye aldı. Buna rağmen yalnız bir araca yer önerir ve kalan dört yeri boş bırakır. Kayıtlar arızayı haber vermiyorsa [öneri çıkmaz](https://obzeybek-web.github.io/simulation-studio-pro/erken-uyari/Karsi-Sinyalsiz/erken-uyari.html). Bu sonuç arızanın önlendiğini göstermez. [Ayrıntı](./docs/erken-uyari/BASLA.md).

İnternetsiz kullanım için [3B sahayı](https://github.com/obzeybek-web/simulation-studio-pro/releases/download/v0.6.8/saha-akis.html) veya [erken uyarıyı](https://github.com/obzeybek-web/simulation-studio-pro/releases/download/v0.6.8/erken-uyari.html) tek HTML dosyası olarak indirin. Bütün veriler sentetiktir. Saha, emniyet ve yatırım onayı verilmez.

## Filo büyürken neyi, hangi yıl sipariş etmeli?

Bu deney 0.6.6 ile geldi ve hesabı değişmedi. [Bütün yatırım örnekleri](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/), [başlangıç](./docs/yatirim/BASLA.md) ve [0.6.6 sürüm notları](./docs/yatirim/SURUM.md) yerinde duruyor.

Sentetik filo beş yılda 10 lokomotiften 13 lokomotife çıkıyor. Model şu takvimi öne çıkarıyor: ekipler bugün yeniden dağıtılır, ikinci atölye yeri 2. yılda, ikinci torna 4. yılda sipariş edilir. **Karar açık.** Atölyeyi 3. yılda sipariş eden plan 1,6 milyon TL ucuz çıktı, ama %97 hizmet eşiğini sağladığı kesin değil.

| | Örnek C, geniş tarama | Örnek B, hızlı ön arama |
|---|---|---|
| Etkileşimli deney, iki 3B saha | [C'yi aç](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Yetkili-Test-C/kayit/yatirim.html) | [B'yi aç](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Ornek-B/kayit/yatirim.html) |
| Yönetici özeti, 1 sayfa | [Özet](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Yetkili-Test-C/belgeler/ozet.html) | [Özet](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Ornek-B/belgeler/ozet.html) |
| Fizibilite raporu | [Rapor](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Yetkili-Test-C/belgeler/fizibilite.html) | [Rapor](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Ornek-B/belgeler/fizibilite.html) |
| Düzenlenebilir sunum, 13 slayt | [PPTX](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Yetkili-Test-C/belgeler/sunum.pptx) | [PPTX](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Ornek-B/belgeler/sunum.pptx) |
| Denenen plan | 50 planın tamamı | 50 planın 12 tanesi, tam arama değildir |
| Bağımsız teyit | 200 ayrı gelecek, sonucu belirsiz | Yok |

C sayfasında **Aynı gelecek, iki saha** bölümüne inin ve kaydırıcıyı 5. yıla getirin. Solda yatırımsız yol, sağda seçilen takvim aynı haftada görünür. **Sağdaki plan** kutusundan başka bir takvim seçebilirsiniz.

İnternetsiz kullanım için [C karşılaştırmasını tek HTML dosyası olarak indirin](https://github.com/obzeybek-web/simulation-studio-pro/releases/download/v0.6.6/karsilastirma.html). Yatırım deneyini kendi bilgisayarınızda üretme adımları [başlangıç belgesindedir](./docs/yatirim/BASLA.md#kendiniz-çalıştırın). Bütün veriler sentetiktir. Gerçek yatırım için sonuç **GİTME**'dir.

Paket ayrıca [bakım rotası](./simulation-studio-pro/references/rota.md), [aylık görev riski](./simulation-studio-pro/references/rams.md) ve [kaynak kesintisi](./simulation-studio-pro/references/kesinti.md) deneylerini içerir.

## Önceki deney: beş yıllık bakım hattı kapasitesi

Bu bölüm 0.6.0 saha modeline aittir. Girdileri ve yöntemi yukarıdaki yatırım takviminden farklıdır, tutarları kıyaslanmaz.

[Önceki 3B demoda](https://obzeybek-web.github.io/simulation-studio-pro/) **2028** yılını seçin. Aynı talep altında, solda mevcut dört hattı ve sağda beşinci hattın açıldığı planı karşılaştırın. Sağ panelde yalnız ekip aktarımına geçin. Hat sayısı sınırlı kaldığında karşılanamayan iş sayısının nasıl değiştiğine bakın. **2030** yılında ikinci ilave hat devreye girer.

[Çevrimdışı HTML](https://github.com/obzeybek-web/simulation-studio-pro/releases/download/v0.6.1/karsilastirma.html) · [Başlangıç](./BASLA.md) · [Fizibilite](./FIZIBILITE.md) · [0.6.1 test defteri](./KABUL.md) · [Deney kaydı](./Deney/sonuc.json) · [Yerleşim](./Deney/yerlesim.svg) · [Blender](./Saha.blend) · [4K film](./Deney.mp4)

Yirmi iki takvim arasındaki sıralama örnek maliyetlere, talebe ve kapasite sınırlarına bağlıdır. Gerçek saha veya yatırım onayı verilmez. Çevrimdışı HTML bağımsız çalışır. Python komutları bilgisayarınızda çalışır.

0.6.1 sürümünde yoğun görev raporlarının yazılımsal WebGL çizimi hızlandı. O sürümün yerel testinde kare süresi p95 değeri 66,7 ms’den 50,1 ms’ye düştü, 33,3 ms hedefi o sürücüde açık kaldı. Önceden üretilen HTML dosyaları kendi çizim kodlarını kullanır.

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

İlk komut 151 dosyanın özetini kontrol eder. İkinci komut 90 dakikalık bir hedef, ekip ekleme isteği ve kapsamlı deney yasağı içeren bir taslak üretir. Son iki komut ayrı bir örnek çalıştırır ve sonucunu doğrular. Karşılaştırmayı `ocak1/rapor.html` dosyasından açın. Yeni bir koşu için boş bir çıktı yolu seçin.

## Kararın hangi koşulda değiştiğini görün

Aşağıdaki önceki 0.5.1 sürümüne ait iki sentetik örnekte yalnızca reel iskonto oranı değişir. Bu tablo, yukarıdaki iki deneyden ayrıdır.

| İskonto | Yatırım yılı | Baz plana göre tasarruf | Kayıtlar |
|---|---:|---:|---|
| %10 | 1 | 2.906,62 TL | [Panel](./Akis-Laboratuvari.html) · [Rapor](./Belgeler/karar.pdf) · [Veriler ve düzenlenebilir belgeler](./Belgeler/) |
| %20 | 2 | 810,35 TL | [Panel](./Analiz-20.html) · [Rapor](./Belgeler-20/karar.pdf) · [Veriler ve düzenlenebilir belgeler](./Belgeler-20/) |

## Kapsam ve bilinen sınırlar

- Örnekler sentetiktir. Gerçek bir işletme kararı için girişleri ve modeli bağımsız olarak doğrulayın.
- Türkçe yorumlama sınırlı kalıpları destekler. Süreleri ayraçsız tam dakika yazın. CSV ve `--kesim` için `1.000` reddedilir. `1 500 dakika` incelemeye ayrılır. `1 bin 500 dakika` artık hem önizlemede hem eski yönlendiricide incelemeye ayrılır. Süre ve hedef boş kalır. `1500 dakika` yazın. Saat on için `10:00` kullanın, `10.00` on dakika okunur.
- İkinci fiziksel cihaz ve farklı tarayıcı motoru (T09b) ile beş yeni kullanıcı (T11b) bilerek açık bırakıldı. Performans kabulü (T10), yetkili saha ve gerçek maliyet doğrulaması (T13b), saklı bağımsız T03 ve T05, gerçek mikrofon ve P3'ün genel saha, uzman ve emniyet kabulü de açık.
- Temel komutlar standart Python kütüphanesini kullanır. [Ek bağımlılıkların sürümleri](./simulation-studio-pro/references/lock.json) ve [belge üretimi koşulları](./simulation-studio-pro/references/publish.md) ayrı belirtilmiştir. Testleri `python -B -X utf8 -m unittest discover -s tests -v` ile çalıştırın. Ek paketler eksikse ilgili testler atlanır.
- [391 hedef](./simulation-studio-pro/references/scope.csv), [143 P2 bağlantısı](./simulation-studio-pro/references/status.csv) ve [53 P3 kaydı](./simulation-studio-pro/references/p3.csv) geliştirme kapsamını gösterir. 0.6.8 testleri ve bağımsız incelemenin kapsamı [sürüm notlarında](./docs/saha-akis/SURUM.md#test-özeti), 0.6.6 testleri [o sürümün notlarında](./docs/yatirim/SURUM.md#test-özeti), 0.6.1 kabul düzeyleri [o sürümün test defterinde](./KABUL.md) açıklanmıştır.

## Paket bütünlüğü

`simulation-studio-pro.zip` SHA-256

```text
324bfc417b58fd3406b0bea9b636e3edf7a1c1c1f27bc08cfe8d54faafacc24b
```

Depo, doğrulanmış 0.6.8 skill dizinini ve [ZIP paketini](./simulation-studio-pro.zip) aynı baytlarla içerir. GitHub Pages, `docs/saha-akis/` ve `docs/erken-uyari/` içindeki 0.6.8 örneklerini, `docs/yatirim/` içindeki 0.6.6 örneklerini ve `docs/index.html` içindeki önceki tek dosyalık demoyu sunar. `docs/index.html` ve `Deney/karsilastirma.html` birebir aynıdır. Önceki paketler [sürümler sayfasındadır](https://github.com/obzeybek-web/simulation-studio-pro/releases). [Three.js lisans bildirimi](./simulation-studio-pro/assets/LICENSE-three.txt) bu bileşene aittir. Proje geneli için ayrıca lisans belirtilmemiştir.

## English summary

Simulation Studio Pro 0.6.8 adds two offline synthetic experiments. The [3D yard flow](https://obzeybek-web.github.io/simulation-studio-pro/saha-akis/) puts the turntable, shunting, parts store, critical spare part and final release on one clock. One more spare part alone does not save the missed mission, one more part with earlier release does. The [early warning trial](https://obzeybek-web.github.io/simulation-studio-pro/erken-uyari/) compares a risk model with a simple ordering rule and names no vehicle when the evidence is weak. The independent review noted in this release covers only the last correction round of the yard flow, not the whole package.

Version 0.6.6 added a five-year investment calendar for a growing synthetic fleet. [Example C](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Yetkili-Test-C/kayit/yatirim.html) tries all 50 plans and tests three of them on 200 unseen futures. [Example B](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Ornek-B/kayit/yatirim.html) is a quick search over 12 plans. Both favour the same schedule, but a cheaper plan sits on the 97% service limit, so the decision stays open. Each example includes two 3D views, a management summary, a feasibility report and an editable slide deck. The earlier [0.6.0 maintenance track demo](https://obzeybek-web.github.io/simulation-studio-pro/) remains available and uses a separate model. The project combines a Turkish-language agent skill with local Python 3.12 simulations and offline pages. Field, expert, safety, second-device and new-user validation remain open. This is not a site, safety or investment approval.
