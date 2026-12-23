# Simulation Studio Pro 0.6.8

Kararlı sürüm, 23.12.2026. Önceki kararlı sürüm 0.6.6'dır. Yalnız sentetik veri, çevrimdışı çalışma. Başlangıç: [BASLA.md](BASLA.md).

"Kararlı" paketin kimliğini anlatır, saha kabulünü değil. P3 tamamlanmış değildir. Saha, uzman, emniyet ve yatırım onayı yoktur.

## 0.6.6'ya göre ne değişti?

İki geliştirme adımı bu pakette birliktedir.

| Adım | Yeni komutlar | Ne yapar? | Ne yapmaz? |
|---|---|---|---|
| Erken uyarı (0.6.7-dev) | `erken-uyari`, `erken-uyari-dogrula` | Önümüzdeki hafta hangi araca inceleme yeri ayırmayı denemeli? Risk modelini basit sıra kuralıyla kilitli bir dış dönemde kıyaslar. Dayanak yetmezse araç adı vermez. [Örnek](../erken-uyari/BASLA.md), [yöntem](../../simulation-studio-pro/references/erken-uyari.md) | Uyarının arızayı önlediğini göstermez. Sinyal sentetik filoya bilerek kuruldu |
| Bütünleşik saha akışı (0.6.8-dev) | `saha-akis`, `saha-akis-dogrula` | Döner köprü, manevra, ambar, kritik parça ve serbest bırakmayı tek saatte birlikte çalıştırır. Mevcut düzen ile öneriyi iki 3B görünümde karşılaştırır. [Örnek](BASLA.md), [yöntem](../../simulation-studio-pro/references/saha-akis.md) | Süreler, stoklar ve yetkiler ölçülmüş değildir. Maliyet, olasılık ve emniyet hesaplamaz |

- **Eklenen:** dört komut, iki örnek girdi, iki yöntem belgesi ve 140 test.
- **Değişen:** sürüm satırları, komut listesi, hata tanısının kaynak listesi, Türkçe yönlendirme ve `p3.csv` kanıt sütunu. Yalnız SSP-211'in durumu değişti: Açık'tan Kısmi'ye.
- **Aynı kalan:** eski komutların hesabı, girdi şemaları ve örnekleri. 0.6.6'dan hiçbir dosya silinmedi.
- **0.6.8-dev'den fark:** yalnız sürüm kimliği. 18 dosyada `0.6.8-dev` yerine `0.6.8` yazar, kilit buna göre yenilendi. Hesap kodu ve sayılar aynıdır.

**Geri dönüş.** Sorun çıkarsa 0.6.6 paketine dönmek yeterlidir. Her kayıt kendi sürümüyle doğrulanır.

## Bağımsız incelemenin kapsamı

**Aşağıdaki PASS, saha akışının yalnız son düzeltme turu içindir.** Neon adlı yapay zekâ modeli bu turu 23.12.2026'da ayrı bir oturumda inceledi, sonuç **PASS**.

- **Bakılan:** günün ilk dakikası ve sıfır dakikalık duruş, aynı dakikada yer değişimi, gecikme taramasının metni, bunların testleri ve kanıtları.
- **Bakılmayan:** HTML sayfaları, ZIP paketi, performans, erken uyarı ve saha. İnceleme salt okunurdu, test, komut, tarama veya SHA-256 çalıştırmadı.
- **İncelenen paket:** 0.6.8-dev adayı, ZIP SHA-256 öneki `48fcb5dbedaf21c7`. İncelenen kod dosyaları bu sürümde aynı baytlardır.
- **Önceki incelemeler:** Saha akışının ilk iki incelemesi adayı kabul etmedi. Bulgular düzeltildi, ayrıntı aşağıdadır. Erken uyarının ilk adayı da geri çevrilmiş ve düzeltilmişti. O deney 0.6.7-dev aşamasında ayrıca incelendi, bu PASS onu kapsamaz.

Bu not yazıldığında 0.6.8 paketinin bütünü bağımsız incelemeden geçmemişti.

## Test özeti

Birim testleri, tarayıcı denetimleri ve yerel doğrulama 0.6.8 paketiyle yeniden koştu. "Adayda" yazan satırlar yinelenmedi, çünkü ölçtükleri hesap kodu aynı baytlardır.

| Denetim | Sonuç |
|---|---|
| Birim testleri | 571 test, 566 geçti, 0 kaldı. 5 test isteğe bağlı paket (docx, ortools, highspy) olmadığı için atlandı ([ayrıntı](Kanit/unittest.json)) |
| Paket kodu olmadan yeniden hesap, yeniden üretim, ZIP'ten kullanım, ret, tahrif ve eski komut eşliği | 44 geçti, 0 kaldı ([ayrıntı](Kanit/testler.json)) |
| Saha akışı, Chrome, masaüstü ve telefon | 20 geçti, 0 kaldı, dış istek 0 ([ayrıntı](Kanit/tarayici.json)) |
| Erken uyarı, Chrome, masaüstü ve telefon | 30 geçti, 0 kaldı, dış istek 0 ([ayrıntı](../erken-uyari/Kanit/tarayici.json)) |
| Adayda: 3000 rastgele sentetik gün, 11547 manevra, 13050 iş | Olay izi ihlali 0. 3418 bilgi sızıntısı denemesinde önceki kararlar değişmedi ([ayrıntı](Kanit/rastgele-gunler.json)) |
| Adayda: aynı dakikaya sıkıştırılmış 6000 gün, 39182 görev | İhlal 0. 24462 ihtiyaç dakikasının hepsinde sonuç, ayrı yazılmış tam aramayla aynı ([ayrıntı](Kanit/rastgele-gunler.json)) |
| Adayda: günün ilk ve son dakikası, 14715 gün, 108099 bozuk iz | İhlal 0, ayrı tam aramayla fark 0. Bozuk izlerin hepsi reddedildi ([ayrıntı](Kanit/baslangic-siniri.md)) |
| Adayda: erken uyarının öneri kuralı, hiç kullanılmamış 300 sentetik kesit | Sinyalsiz 200 kesitin hepsinde öneri yok. Sinyalli 60 kesitin 48'inde model önde, 43'ünde öneri var. Seyrek 40 kesitin hepsinde yetersiz ([ayrıntı](../erken-uyari/Kanit/karar-kurali.json)) |
| Adayda: erken uyarı, rastgele bozulmuş 600 kesit | 71'i gerekçesiyle reddedildi. Kabul edilen 529'unda hesap durmadı, dayanaksız öneri 0 ([ayrıntı](../erken-uyari/Kanit/tarama.json)) |

## İncelemelerden sonra düzeltilenler

### Saha akışı, ilk inceleme

Biri dışında bulguların hepsi eski kodda gösterildi: gecikme eşiğinin düzensiz olduğu bir gün 400 günlük taramada çıkmadı, o düzeltme önlemdir. Ana örneğin kararı ve sayıları değişmedi. Özet: [ayni-dakika.json](Kanit/ayni-dakika.json), sayfa: [07:40](https://obzeybek-web.github.io/simulation-studio-pro/saha-akis/Kanit/Ayni-Dakika/saha-akis.html).

| Bulgu | Önce | Şimdi |
|---|---|---|
| Hazırlıksız kalkışla aynı dakikada boşalan yer | Dışarıda bekleyen araç yere girer ama görev alamazdı. G2 haksız aksar, komut hata verirdi | Aynı dakikada girer ve G2'yi alır. Aksama satırı dakikanın sonunda ve bir kez yazılır |
| Tek uygun aracın erken harcanması | Plan korunurken yer açılmaz, ikinci görev aksardı. Denetim de bunu görmezdi | Dakikanın bütün zinciri birlikte seçilir, denetim aynı dakikayı ayrıca tam sayar |
| Bekleme toplamı | Görev dönüşü beklemesi hazır olana kadarki süreye karışırdı | İki ayrı toplam, araç başına da yazılır |
| Parça sırası ve yürüme denetimi | Aynı aracın iki parçası karışırsa veya aynı hatta kalan ekip boşuna beklerse görülmezdi | İkisi de denetlenir, gerekmeyen ayırma da reddedilir |
| Gecikme taraması | Ayrı denetimden geçmezdi, eşik tekdüze sayılırdı | Her dakika denetlenir. Sonuç düzenli değişmezse aralıklar tek tek yazılır |

Yeni 26 testin 24'ü düzeltmeden önceki kodda kalıyor, üçü yalnız yeni işlevler orada olmadığı için. Eski kod sıkışık 6000 günün 1489'unu kendi denetiminde reddediyor, toplam 2070 görevi fazladan aksatıyordu.

### Saha akışı, ikinci inceleme

İki hata incelemede, üçüncüsü benzer sınırlar taranırken bulundu. Motor değişmedi, hata denetimde ve metindeydi. Önce, sonra ve tarama: [baslangic-siniri.md](Kanit/baslangic-siniri.md).

| Bulgu | Önce | Şimdi |
|---|---|---|
| Baştan hazır araç, günün ilk dakikasında hazırlıksız çıkış | Sonuç doğruydu ama denetim onu reddeder, komut kayıt üretmezdi | Sıfır dakikalık duruş da görülür, kayıt üretilir |
| Gecikme taramasında azalış | "Artmıyor, ama hangi görevin aksadığı değişiyor" yazardı | Azalan gecikmeler ve kalan görevler açıkça yazılır |
| Aynı anda duran iki araca aynı yer numarası | Araçlar yalnız tek bir dakikada karşılaşıyorsa bozuk kayıt kabul edilebiliyordu | Yer numarası olay sırasıyla izlenir, kayıt reddedilir |

### Erken uyarı

Kıyas belirsizken araç önerilmesi, kıyas listesiyle önerinin karışması, dayanağı olmayan eşik ve neredeyse boş dönemde hesabın durması düzeltildi. 16 karşı örneğin önceki ve sonraki sonucu: [karsi-ornekler.json](../erken-uyari/Kanit/karsi-ornekler.json).

## Görüntüler

Saha akışı: [ilk ekran](Kanit/ornek-ilk.png), [bütün sayfa](Kanit/ornek-masaustu.png), [telefon](Kanit/ornek-telefon.png), [koyu tema](Kanit/ornek-koyu.png), [08:38](Kanit/sahne-0838.png), [ilk fark](Kanit/sahne-ilk-fark.png), [kilitlenme](Kanit/sahne-kilitlenme.png), [neden zinciri](Kanit/neden-g3.png), [3B yokken](Kanit/webgl-yok.png), [aynı dakika](Kanit/sahne-ayni-dakika.png).

Erken uyarı: [ilk ekran](../erken-uyari/Kanit/ornek-ilk.png), [bütün sayfa](../erken-uyari/Kanit/ornek-masaustu.png), [telefon](../erken-uyari/Kanit/ornek-telefon.png), [sinyalsiz](../erken-uyari/Kanit/sinyalsiz-masaustu.png), [seyrek](../erken-uyari/Kanit/seyrek-masaustu.png).

## Plandaki testlerin bu sürümde uygulanan kısmı

| Test | Yapılan | Açık kalan |
|---|---|---|
| T04 Matematik | Elle çözülen örnekler, ayrı yazılmış hesaplar, çifte tahsis, eksi stok ve kapalı kaynakta işlem 0, geçmişe sızan bilgi 0 | Yok, sentetik kapsamda |
| T05 İstatistik | Erken uyarıda bilinen dağılım, sıfır değişkenlik ve nadir olay. Adayda 200 yeni kesitte aralıkların birlikte kapsaması %95,5–99 | Saklı bağımsız T05 |
| T08 Görünüm | Saha akışında 77 koşul ve düzen birleşiminde 308 an: iki 3B görünüm, tablo, görev ve olay kayıtla aynı. Erken uyarıda metin, tablo ve kayıt bütün haftalarda aynı | Eski 3B sahneler bu turda yeniden denetlenmedi, dosyaları değişmedi |
| T09a Açılış | Dosyadan, ağ kapalı, tek tarayıcı motoru | T09b ikinci motor ve cihaz |
| T10 Performans | Yalnız ölçüm, kabul değil: 5 lokomotif ve en çok 116 olayla, 0.6.8-dev sayfasında. Kare süresinin ortancası 16,7 ms, p95 değeri on koşuda 16,8 ile 33,4 ms arasında ([değerler](Kanit/kare-suresi.json)). 40 ms'yi aşan 18 karede sayfanın betiği 6,8 ms'yi geçmedi. Saat seçmede betik p95'i en çok 124,8 ms. | Plandaki 200 nesne ve 10.000 olay denenmedi. Önceki ölçümlerde p95 116,7 ve 233,3 ms de görüldü. Uzun karelerin nedeni ayrılmadı. Kare süresi bu sürümde yeniden ölçülmedi, sayfa kodu değişmedi |
| T11a Erişim | Klavye, odak, başlık sırası, kontrast, dokunma hedefi, 9 genişlik, 3B yokken tablo | T11b beş gerçek kullanıcı |
| T14a Uyum | Yanlış şema, birim ve oynanmış kayıt reddedilir, eski komutlar aynı | T14b taşınma |
| T15a Kapanış | Yerel test, görsel denetim, kilit, geri dönüş | Paket bütününün bağımsız incelemesi |

## Kimlik

- ZIP: 152 dosya, SHA-256 `324bfc417b58fd3406b0bea9b636e3edf7a1c1c1f27bc08cfe8d54faafacc24b`. Kilit `kontrol` komutuyla denetlenir, yayın imzası değildir.
- Saha akışı deneyleri: örnek `66e3f37071bee26f`, tek değişiklik `b8e4990e1f6e19b0`, aynı dakika `349bbb0ca10d2a04`. Üçü de `saha-akis-dogrula` ile bayt bayt yeniden üretilir. Girdileri: [tek değişiklik](Kanit/karsi-tek-degisiklik-girdi.json), [aynı dakika](Kanit/ayni-dakika-girdi.json).
- Erken uyarı deneyleri: uyarı örneği `7f7d0853cdde9fd5`, sinyalsiz `b1407a5f9d0e696d`, seyrek `74cf5f56c790797c`. Üçü de `erken-uyari-dogrula` ile bayt bayt yeniden üretilir.

## Açık kabuller ve riskler

- **T09b ve T11b** bilerek açık bırakıldı. **T10, T13b**, saklı bağımsız **T03 ve T05** ile P3'ün saha, uzman ve emniyet kabulü de açıktır.
- **Saha akışı:** süreler, açılar, stoklar ve yetkiler kurgudur. Süreler sabittir, olasılık verilmez. Sevk kuralı sabittir, denenmeyen daha iyi bir düzen olabilir. Değişikliklerin maliyeti yoktur, "en yalın" yalnız değişiklik sayısıdır. Hareketleri birleştiren bir ekip köprüyü daha az tutabilir.
- **Erken uyarı:** gölge değerlendirmedir. Yakalama değeri, inceleme yükü ve arıza eşiği varsayımdır, öneri bu sayılara bağlıdır. Kalibrasyon denetimi temkinlidir, sinyalsiz 200 kesitin 35'inde `sapma` dedi ve öneriyi gereksiz yere durdurabilir.
