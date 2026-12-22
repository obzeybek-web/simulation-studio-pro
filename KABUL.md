# 0.6.0 · Yerel test defteri

22 Aralık 2026 · [Başlangıç](BASLA.md) · [Fizibilite](FIZIBILITE.md) · [İzlenebilirlik](simulation-studio-pro/references/p3.csv)

Kapsam iki sayı düzeltmesi ve P3'ün ilk sentetik deneyi. Genel P3 ve saha kabulü açık. İlk inceleme sonrasında fizibilite notundaki sansür saatleri düzeltildi ve saat yazımı açıklandı. Hesaplar ve skill paketi değişmedi. İkinci inceleme sınırlı yerel deneyi onayladı.

## 1 · Süre hataları

Aynı dört test yöntemi 0.5.1'de **25 alt kontrolde** kaldı. Geçerli küçük CSV'de yalnız süre hücresi veya yalnız `--kesim` değiştirildi. Doğal dilde `1 500 dakika` yazıldığında 500 görünüyordu. Ortak okuyucu süre için binlik ayırıcıyı tahmin etmiyor. Doğal dilde bölünmüş sayı inceleme gerektiriyor. Öneri, hedef, dakika ve birim boş. Tablo ve kesim hatasında çıktı üretmeden çıkış kodu 2.

- İlk 25 kontrolün hatası sıfıra indi. Bağımsız denetçinin kesme işareti ve boşluklu nokta örneklerinde 8, iki taraflı boşluk ve görünmez ayraç örneklerinde 12 ek başarısız kontrol de aynı betiklerle sıfıra indi.
- `1000` dakika, `1,5 saat`, `1.5 saat`, `09:00` ve `1.000,50 TL` kendi bağlamlarında geçerli. TL hücresinin ayırıcıları korunuyor. `1.000` gibi tam üç ondalık basamaklı süreler belirsiz sayılıyor. Süreyi ayraçsız tam dakika yazın.
- Okuyucu değiştiği için ilk paket denemesinde katalog üç kontrolde eski bağımlılık özetini reddetti. Önceki özet tarihsel kayıtta kaldı. Yeni dosya özetiyle sekiz küçük kuyruk deneyi tekrar geçti. Hatalı özet ve değiştirilmiş iz hâlâ reddediliyor. Eski kabul bu pakete taşınmadı.

**Saat yazımı** · CSV ve `--kesim` alanında saat on için `10:00` veya başlangıçtan itibaren `600` dakika girin. Birimsiz `10.00` girdisini okuyucu ondalık dakika olarak yorumlar ve 10 dakika kabul eder. Metinlerdeki noktalı saatleri doğrudan bu alanlara kopyalamayın.

**Kalan yazım sorunu** · `1 bin 500 dakika` önizlemesinde 500 görünebilir. Hedef ve öneri boştur. `dene` çalışmayı durdurur ve çıkış kodu 2 verir. `1500 dakika` yazın.

## 2 · Hesaplar ve kapsam

| Test | Gözlenen | Sınır |
|---|---|---|
| T04 ve T13a | Ayrı günlük sayım ve ondalık iskonto hesabı 22 plan × 5 yıl için aynı sonuçta. 15 kaynak tek tek 0 ve 1 kapasiteyle sınandı. 30, 90 ve 365 gün için normal ile ortak kesinti kıyaslandı. | 2028 artık yıl. Ekip, rota ve stok tek günlük tavanla temsil edilir. T13b açık. |
| T05 | Sabit 602022–602221 tohumlarıyla 200 × 100 Bernoulli sayımı. %95 Wilson aralığı bilinen 0,5 değerini 187/200 kez kapsadı. %93,5 planın %91–99 tanı aralığında. | Ayrı denetim hesabı. Senaryo ağırlıklarını, model geçerliliğini veya yaşam eğrisini doğrulamaz. |
| R3 | Maruziyet ve duruş uzlaşması, iki ayrı dönem, kapalı emir, ilk olay, sansür ve geç bilgi retleri geçti. 8 test. | Gerçek arşiv ve açık emir, arızadan hareketle tahmin, teknik uzman, ECM ve emniyet doğrulaması yok. |
| Y3 | Adaylar arasında iki uygun takvim, maliyet geçişi ve 9 iş sınırında çözümsüzlük doğrulandı. | Saha için onay ve karar üretimi kapalı. |
| V3 | 96 × 56 m örnek çizim, 8 m aralık, 82 m hat. Blender 5.3.1'de 815 nesne, 240 kare, beş başlangıç ve beş bitişte kademe sayımı. Video Chrome'da açıldı. 3840 × 2160, 24 kare/sn, 10 s, 240 kodlanmış kare. | Kamera hareket eder. Araçlar sabit referanslardır. Gerçek manevra, drone, fotogerçekçilik, gerçek ölçü veya saha filmi yok. |
| T08, T09a, T11a | Chrome 159.0.8154.108, altı genişlik 320–1920 px, genel sayfa taşması yok. Zaman geri dönüşünde iki 3B tuval birebir aynı. WebGL kapatıldığında sayısal tablo, odak ve klavye işledi. Dış ağ isteği sıfır. | Tek motor ve tek bilgisayar. Geniş tablolar yatay kayar. Tam erişilebilirlik veya kullanıcı kabulü yok. |
| T14 ve yerel tekrar | Bozuk özet, değişen SVG ve iz, izin, eski sonuç, yeni hedef ve şema retleri. Temiz Türkçe klasörde yeniden hesaplanan HTML, JSON ve SVG baytları aynı. | 0.5.1 kendi dizininde. Yeni T12 canlı istemci denemesi yapılmadı. |

## 3 · Performans ve görüntü

T10 için ayrı büyük görev raporu kullanıldı. 1080p, her iki görünümde 200 kaynak, 10.000 görev, beş ayrı Chrome açılışı, 100 kare ve 30 seçim. Test sayfası 4.713.927 bayt. Bu ölçüm P3'ün altı hatlı filminden ayrı.

| Çizim yolu | En uzun açılış | Kare p95 | Seçim p95 | Sonuç |
|---|---:|---:|---:|---|
| Chrome varsayılan Intel UHD 770, D3D11, sürücü 32.0.101.7092 | 865 ms | 18,1 ms | 36,2 ms | Yerel süre hedeflerini sağladı |
| Zorlanmış SwiftShader | 1.927 ms | 66,7 ms | 115,8 ms | 33,3 ms kare sınırını aştı |

Donanım yolunda işlem grubu tepe taahhüt belleği 767.717.376 bayt, tarayıcı çalışma kümesi örneklerinin en büyüğü 848 MiB. Anlık örnekler tam tepe fiziksel RAM veya VRAM ölçümü sayılmaz. Yazılımsal çizimde gölgelendirme ve kenar yumuşatma denemeleri 50,1 ms'ye indi ancak eşiği geçmedi. Bu değişiklikler pakete alınmadı.

İlk sürümde tüm sayfa PNG karşılaştırması, sahne dışındaki üç piksel farkına takıldı. Son sınamada iki tuvalin pikselleri ile seçili yıl ve açık sayıları ayrı karşılaştırıldı. İkinci görsel turda devreye alınan hat etiketi, malzeme yansıması, pencereler ve zemin işaretleri eklendi. Birim, saat ve kademe kaydı aynı kaldı. Video sessizdir. 240 kare otomatik olarak kontrol edildi. Videodan çözülen beş örnek kare görsel olarak incelendi. Sentezlenmiş görünümde kişisel veya kurumsal varlık kullanılmadı.

## 4 · Tekrar üretim ve açıklık

`python -B -X utf8 -m unittest discover -s tests -v` ile Python 3.12 ortamında 121 başarılı, 5 isteğe bağlı test atlandı. Yayın kütüphaneleri ve yerel çözücü ortamıyla aynı test keşfi **126/126**. İki ölçümde de 100.000 tekrarlı sınama 7,672 sn, ağ 0, alt süreç 0. Tekrar sınamasında 126 test geçti. Son 100.000 tekrar 7,281 sn sürdü, ağ ve alt süreç sayısı sıfırdı. Yeni paket kurulmadı.

[Skill ZIP](simulation-studio-pro.zip) içinde 82 dosya ve [kilitte](simulation-studio-pro/references/lock.json) 81 dosya özeti. Three.js r187, paket içinde [MIT bildirimiyle](simulation-studio-pro/assets/LICENSE-three.txt) bulunur. Özgün prosedürel çizimler ve örnek varlıklar yerel deneme içindir. Blender, Node, Chrome, Playwright ve Python dağıtılmıyor. Harici veri, font dosyası, müzik veya HDRI yok. Proje geneli için ayrıca lisans belirtilmedi. Yayımlanan Blender kopyasının dosya seçicisindeki yerel dizin ve dosya adı kalıntıları temizlendi ve sahnenin 815 nesnesi ile beş yıllık geçişleri yeniden doğrulandı.

| Öğe | SHA-256 |
|---|---|
| ZIP | `05902b33b5203e7c5b0c9303a912a72e072113b97afbb576caf9f6efe17c31b0` |
| Deney kimliği | `f44d3c07ca6c38937a2b7290eeaad6a70eed635b60dbf22e65a0631e2dc73fbe` |
| Blender | `c2689b25bcb20c38c3b00f6dcaff397a588f94baaa3b46e62a1b07b4627b1c60` |
| MP4 | `4b54db0869077a45f23fe91b2f6283f4197c11e06c76e5af183a35b87f8b3707` |

**T09b ve T11b açık.** İkinci cihazda farklı tarayıcı motoru ve beş yeni kullanıcı denenmedi. [391 hedef](simulation-studio-pro/references/scope.csv) ve [143 P2 kaydı](simulation-studio-pro/references/status.csv) korundu. 53 P3 maddesinin 18'inde sentetik örnek var, 30'u kısmi, 5'i açık. Açık beşli öngörücü bakım, HDRI, gece ve gündüz, hava koşulları ve birinci ile üçüncü kişi kamerasıdır. Hiçbiri gerçek saha kabulü sayılmaz. P4 başlamadı.

## English summary

All 126 tests passed with optional dependencies available. The two-view benchmark met local timing targets on Intel graphics and missed the frame-time target under forced software rendering. The field, second-device and user acceptance gates remain open.
