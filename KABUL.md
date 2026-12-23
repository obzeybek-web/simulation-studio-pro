# 0.6.1 · Yerel test defteri

> Bu defter önceki 0.6.1 sürümüne aittir. Güncel testler: [0.6.6 sürüm notları](docs/yatirim/SURUM.md#test-özeti). Aşağıdaki ZIP, kilit ve P3 bağlantıları depodaki 0.6.6 dosyalarını açar. Burada sayılan dosyalar [v0.6.1 etiketindedir](https://github.com/obzeybek-web/simulation-studio-pro/tree/v0.6.1).

22 Aralık 2026 · [Başlangıç](BASLA.md) · [Fizibilite](FIZIBILITE.md) · [İzlenebilirlik](simulation-studio-pro/references/p3.csv)

## 1 · Karma süreler

`1 bin 500 dakika` önizlemede 500 gösteriyordu. Eski yönlendirici de “bin” sözcüğünü kaynak olarak seçebiliyordu. Yeni ortak denetim iki yolda da süreyi ve hedefi boş bırakır, inceleme ister ve deneyi çalıştırmaz. `1500 dakika` ve `1,5 saat` sırasıyla 1500 ve 90 dakika verir.

İlk testte 33 alt kontrol başarısız oldu. Düzeltmeden sonra beş test yöntemi geçti. ASCII büyük harf, görünmez ayraç ve bitişik yazım gibi ek örneklerde 18 alt kontrol başarısız oldu. İkinci düzeltme sonrasında beş yöntem tekrar geçti. Türkçe yorumlama sınırlı kalıpları kapsar.

CSV ve `--kesim` için `1.000` reddedilir. Saat on için `10:00` ya da `600` girin. `10.00` on dakika olarak okunur.

## 2 · Hesaplar ve kapsam

Aşağıdaki saha, çizim ve film kanıtları 0.6.0 deneyine aittir. 0.6.1 ile aynı üç saha dosyası yeniden doğrulandı. Saha girdileri, hesap, model sürümü, Blender kopyası ve video değişmedi.

| Test | Gözlenen | Sınır |
|---|---|---|
| T04 ve T13a | Ayrı günlük sayım ve ondalık iskonto hesabı 22 plan × 5 yıl için aynı sonuçta. 15 kaynak tek tek 0 ve 1 kapasiteyle sınandı. 30, 90 ve 365 gün için normal ile ortak kesinti kıyaslandı. | 2028 artık yıl. Ekip, rota ve stok tek günlük tavanla temsil edilir. T13b açık. |
| T05 | Sabit 602022–602221 tohumlarıyla 200 × 100 Bernoulli sayımı. %95 Wilson aralığı bilinen 0,5 değerini 187/200 kez kapsadı. %93,5 planın %91–99 tanı aralığında. | Ayrı denetim hesabı. Senaryo ağırlıklarını, model geçerliliğini veya yaşam eğrisini doğrulamaz. |
| R3 | Maruziyet ve duruş uzlaşması, iki ayrı dönem, kapalı emir, ilk olay, sansür ve geç bilgi retleri geçti. 8 test. | Gerçek arşiv ve açık emir, arızadan hareketle tahmin, teknik uzman, ECM ve emniyet doğrulaması yok. |
| Y3 | Adaylar arasında iki uygun takvim, maliyet geçişi ve 9 iş sınırında çözümsüzlük doğrulandı. | Saha için onay ve karar üretimi kapalı. |
| V3 | 96 × 56 m örnek çizim, 8 m aralık, 82 m hat. Blender 5.3.1'de 815 nesne, 240 kare, beş başlangıç ve beş bitişte kademe sayımı. Video Chrome'da açıldı. 3840 × 2160, 24 kare/sn, 10 s, 240 kodlanmış kare. | Kamera hareket eder. Araçlar sabit referanslardır. Gerçek manevra, drone, fotogerçekçilik, gerçek ölçü veya saha filmi yok. |
| T08, T09a, T11a | Chrome 159.0.8154.108, altı genişlik 320–1920 px, genel sayfa taşması yok. Zaman geri dönüşünde iki 3B tuval birebir aynı. WebGL kapatıldığında sayısal tablo, odak ve klavye işledi. Dış ağ isteği sıfır. | Tek motor ve tek bilgisayar. Geniş tablolar yatay kayar. Tam erişilebilirlik veya kullanıcı kabulü yok. |
| T14 ve yerel tekrar | Bozuk özet, değişen SVG ve iz, izin, eski sonuç, yeni hedef ve şema retleri. Temiz Türkçe klasörde yeniden hesaplanan HTML, JSON ve SVG baytları aynı. | 0.5.1 kendi dizininde. Yeni T12 canlı istemci denemesi yapılmadı. |

## 3 · Görsel performans

Chrome 159, 1920 × 1080, 10.000 görev ve iki eş zamanlı 3B görünüm. Her birinde 200 kaynak, 10.504 üçgen ve üç çizim çağrısı var. Yeni üretilen görev raporu 4.715.368 bayt. Her yolda beş açılış, ilk oturumda 100 kare ve 30 seçim ölçüldü.

| Çizim | En uzun açılış | Kare p95 | Seçim p95 | En yüksek RAM örneği |
|---|---:|---:|---:|---:|
| Önceki 0.6.0, SwiftShader | 1.608 ms | 66,7 ms | 101,2 ms | 838 MiB |
| 0.6.1, SwiftShader | 1.956 ms | 50,1 ms | 116,5 ms | 1.768 MiB |
| 0.6.1, Intel UHD 770, D3D11, 32.0.101.7092 | 1.072 ms | 18,1 ms | 36,1 ms | 825 MiB |

Yazılım çizicisinde 28’den fazla kaynak için daha basit bir ışık hesabı kullanılır ve kenar yumuşatma kapatılır. İnce çizgiler tırtıklı görünebilir. Sürücü belirlenemezse standart görünüm kalır. Renkler yalnız durum değiştiğinde yeniden gönderilir. 33,3 ms kare hedefi SwiftShader’da hâlâ aşılır. Bellek örnekleri başlangıçtan sonra görülen Chrome süreçlerini içerir. Başka oturumlarla çakışabilir ve kesin tepeyi göstermez.

İki tuvalde ileri ve geri zaman örnekleri, kamera, seçim, 390 piksel genişlik, WebGL kapalıyken tablo ve hata görünümü kontrol edildi. Yerel sayfa testinde dış istek yoktu. Bu iyileştirme yeni görev raporları içindir. Sabit saha demosunu veya eski HTML raporlarını değiştirmez.

## 4 · Tekrar üretim ve açıklık

`python -B -X utf8 -m unittest discover -s tests -v` ile Python 3.12 ortamında 122 başarılı ve 5 isteğe bağlı atlama. Ek bağımlılıklar hazırken **127/127** başarılı. Son tam sınamada 100.000 tekrar 7,344 saniye, ağ isteği 0, alt süreç 0.

[Skill ZIP](simulation-studio-pro.zip) içinde 82 dosya ve [kilitte](simulation-studio-pro/references/lock.json) 81 dosya özeti. Three.js r187, paket içinde [MIT bildirimiyle](simulation-studio-pro/assets/LICENSE-three.txt) bulunur. Özgün prosedürel çizimler ve örnek varlıklar yerel deneme içindir. Blender, Node, Chrome, Playwright ve Python dağıtılmıyor. Harici veri, font dosyası, müzik veya HDRI yok. Proje geneli için ayrıca lisans belirtilmedi. Yayımlanan Blender kopyasının dosya seçicisindeki yerel dizin ve dosya adı kalıntıları temizlendi ve sahnenin 815 nesnesi ile beş yıllık geçişleri yeniden doğrulandı.

| Öğe | SHA-256 |
|---|---|
| ZIP | `ffe75a7a79b6b49bbbc1b8a1f4fb58ab959116ac3a796a84b0872982879a22a2` |
| Deney kimliği | `f44d3c07ca6c38937a2b7290eeaad6a70eed635b60dbf22e65a0631e2dc73fbe` |
| Blender | `c2689b25bcb20c38c3b00f6dcaff397a588f94baaa3b46e62a1b07b4627b1c60` |
| MP4 | `4b54db0869077a45f23fe91b2f6283f4197c11e06c76e5af183a35b87f8b3707` |

**T09b ve T11b açık.** İkinci cihazda farklı tarayıcı motoru ve beş yeni kullanıcı denenmedi. [391 hedef](simulation-studio-pro/references/scope.csv) ve [143 P2 kaydı](simulation-studio-pro/references/status.csv) korundu. 53 P3 maddesinin 18'inde sentetik örnek var, 30'u kısmi, 5'i açık. Açık beşli öngörücü bakım, HDRI, gece ve gündüz, hava koşulları ve birinci ile üçüncü kişi kamerasıdır. Hiçbiri gerçek saha kabulü sayılmaz. P4 başlamadı.

## English summary

All 127 tests passed with optional dependencies available. The two-view benchmark met local timing targets on Intel graphics and missed the frame-time target under forced software rendering. The field, second-device and user acceptance gates remain open.
