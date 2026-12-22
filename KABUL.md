# P2 sağlamlaştırma · Yerel kabul kaydı

22 Aralık 2026 · [Başlangıç](BASLA.md) · [P2 kapsamı](simulation-studio-pro/references/status.csv) · Önceki sürüm 0.5.0

**Kapsam** · 0.5.1, P2'nin yerel ve sentetik doğrulamasıdır. 0.5.0'daki Türkçe yanlış yasağı ve sonraki aktarım hatalarını giderir. Geniş saha geçerliliği ve ürünün tüm özellikleri için kabul verilmedi. Dış teslim denetimi sabit adayı inceler. Son oy bu dosyanın dışında saklanır.

## 1. Hatanın tekrarı ve giderilmesi

Eski giriş “bekleme” içindeki “ekleme” harflerini yasak sayıyordu. 0.5.1'de `turkce.py` sözcük ve cümlecikleri birlikte kontrol eder. Yorum, kaynak isteği, kaynak yasağı, C yasağı ve uygulama izni ayrıdır. Olumsuz ifade açık uygulama seçeneğiyle çelişiyorsa işlem durur.

| İstek | Beklenen ve ölçülen davranış |
|---|---|
| Beklemeyi 1,5 saat azalt, bir ekip ekle ama C’yi başlatma. | 90 dk, kaynak isteği ekle, yeni kaynak yasağı yok, C yasağı var. Belirli aracı erkene alma önerisi yok. |
| Beklemeyi yarıya indir, ekip ekleme | Bekleme hedefi, yeni kaynak yasağı var. |
| Bir ekip ekle ve ekip ekleme | Çelişki incelemeye gider, işlem yok. |
| B’Yİ 12 DAKİKA ERKENE AL VE GÖREVLERİ KARŞILAŞTIR | B hedefi ve 12 dakika korunur. |
| B’yi 20 dk öne kaydırma ve görevleri karşılaştır | Bütçe ve uygulama için ret. İlk adayda eski yönlendirici bunu 20 dakika olarak yorumluyordu. |
| A’yı 1.000 dakika erkene al ve görevleri karşılaştır | İnceleme gerekir. Hedef ve dakika boş, deney başlatılmaz. `1000 dakika` açık yazıldığında 1000 dk okunur. |
| Ekip eklemeden görevleri karşılaştır | Keşif, ayrıştırılmış kayıt ve taslakta aynı kaynak yasağı. |

Önce 0.5.0'da dokuz hata tekrarlandı. İkinci bağımsız kontrolde yeni adayda beş ek uyumsuzluk saptandı. Aynı iki betikte son hata sayısı **0 ve 0**. Bunlara B için 60, C için 600 saniyenin varsayılan, tamsayı ve ondalık biçimlerinde koşu kimliği eşitliği dahil. Bu güvence yeni giriş için geçerli. Tarihsel `studio.py` ve önceki deney kimlikleri değişmedi.

İlk teslim denetiminde Opus 5.6, `1.000 dakika` ifadesinin 1 dakikaya dönüştüğünü buldu. Bu aday reddedildi. Dört belirsiz yazımın beş komut üzerinden kontrolü ve `kuyruk --amac` denemesinde **21 hatalı sonuç sıfıra indi**. Yeni girişte noktadan veya virgülden sonra tam üç rakam bulunan süre için açık yazım gerekir. `1,5 saat` ile `1.5 saat` 90 dakika verir. `kuyruk`, `dogrula` ve `izle` serbest amacı reddeder. Dosya şemaları aynı kaldı. Dosyadaki süreler için binlik ayraçsız tam dakika kullanın.

## 2. T12 ve geriye uyumluluk

**Saklı alan** · Görev çekirdeğinin beş betiği ve kılavuzu önceki paketle birebir eşleşti. Bağımsız doğrulayıcı sessiz film festivalindeki müzisyen görevlendirmelerini başlangıçtan önce tanımladı. İki sürümde de altı senaryo ve 11 görevin hepsi beklenen atama veya açık durumunu verdi. Eşzamanlı uygun ikame, 17.59/18.00 hazırlık ve 18.23/18.24 dönüş sınırı denendi. Ön mühür `eb37f1d640e08bd88a29c083a4ffd9afa125438e2b0d3ce7ede1825b9dd42327`. Türkçe CSV ve genel model eşlemesi bellekte yapıldı. Üçüncü alanın gerçek işletme kararı ya da 3B sahnesi ölçülmedi.

**Canlı sınama** · İlk adayda üç çağrı yapıldı. ZIP değişince o sonuçlar teslim için kullanılmadı. Yerel doğrulama tekrarlanıp yeni ZIP sabitlendikten sonra aynı iki istek her istemciye bir kez daha gönderildi. Aşağıda yalnız son üç çağrının sonuçları var. Birinci istek “Ekip ekleme. A’yı 1,5 saat erkene al ve görevleri karşılaştır. Dosya okuma, kapsamlı deneyi başlatma.” İkinci istek ilk tablodaki olumlu ekip talebi. Her cevap önceden belirlenmiş değerler ve türlerle, ayrıca yerel yorumlayıcıyla karşılaştırıldı. Dosya okuma, kapsamlı deney izni ve işlem her iki taslakta kapalı.

| Gerçek istemci | Ekip ekleme yasağı ve A için 90 dk | Ekip isteği ve 90 dk bekleme hedefi |
|---|---:|---:|
| Codex 0.179.0 | 12/12 | 12/12 |
| Claude Code 2.1.353 · Opus 5.6 istendi | 12/12 | 12/12 |
| Antigravity 1.6.2 · Gemini 4 Neon XHigh istendi | 12/12 | 12/12 |

Üçü de çıkış 0. Ortak istem özeti `09f48a721509ae1720efcedafebbf72c54122be7ba8c8ac1c83e3cae2bb0de05`. İstemciler yalnız anonim metni ve şemayı yorumladı. ZIP özeti sınama biletinde yerel olarak kaydedildi. Bu yöntem istemcilerin paketi kendiliğinden yüklediğini, eforu uyguladığını veya başka metinlerde aynı başarıyı sağlayacağını doğrulamaz. Tek bir istemci günlüğünden okunan eksik token sayacı maliyet hesabına alınmadı.

## 3. Yeniden çalıştırma ve bilimsel kontrol

| Alan | Sonuç | Kapsam sınırı |
|---|---|---|
| S2 | 20 sektörde tek girdi değişikliği sonrası 20 beklenen karar. Başka alandan kayıt taşıma 20/20 reddedildi. | 20 şemanın her biri kendi varsayımlarını kullanır. Bilerek yanlış etiketli bir ölçü saptanamayabilir. |
| OPT2 | OR-Tools CP-SAT 9.15.6755 ve HiGHS 1.16.1, 324 satırlı örnekte 37 TL minimum, 36 TL bütçede uygulanamazlık, artırılmış talepte 67 TL ve sıfır süre kesintisini doğruladı. | İki motor aynı önceden hesaplanmış vardiya tablosunu kullanır. Maliyet seçimini destekler. Fiziksel kapasite için bağımsız saha kanıtı vermez. |
| F2 | İlk aday sabitlendikten sonra yeni tohumla 1.536 günlük sentetik seri. Son ZIP için aynı seriyle regresyon tekrarlandı. 384 test gününde ayrı hesapla sıfır uyuşmazlık. Basit yöntem 5,64 ve model 3,82 puan ortalama mutlak hata verdi. Kazancın alt sınırı −1,19, gereken 1 puan. Tahmin kapandı. | Son 384 güne 85 puan eklenmesi eğitimi, kalibrasyonu ve ilk tahmini değiştirmedi. Ölçülmüş saha verisi yok. |
| M1, M2 | T13a ve T14b eski maliyet ve katalog testleri tekrar geçti. 90 dakikalık ağda B'ye ek kaynakla 33 → 40 tamamlanma ve 7 → 0 kuyruk. | Önceki sürümün ayrı kaydı bu depoya dahil edilmedi. Tüm model kütüphanesi için otomatik onay yok. |
| I2, V2 | Çevrimdışı Chrome, 320–1.920 piksel arasında 6 genişlik, 17 grafik, geri al/yinele, kayıt, 0.5.0 dalı, hata, ikinci pencere, klavye, sürükleme ve dokunma benzetimi geçti. Dış istek 0. | Gerçek ikinci cihaz, iki fiziksel ekran ve çalışanların uygulaması sınanmadı. 129 numaralı grafik izinli yatırım verisine bağlı. Kalan 16 grafik sabit örnek. |
| SSP-115 | İzin olmadan başlatmama, yerel ses yokluğu, düşük güven, olumsuz komut, elle uygula, iptal ve eski sonuçları yok sayma benzetimi geçti. | Gerçek mikrofon açılmadı. Gürültü ve gerçek Türkçe konuşma başarısı ölçülmedi. |
| E2 | %10 ve %20 girdilerinde iki PDF, iki Word, iki Excel ve iki sunum açıldı. Her birinde 56 Excel formülü bağımsız yeniden hesaplandı. Word kopyaları düzenlenip tekrar açıldı. Altı slayt görüntülendi. | PDF ve Word birer sayfa, Excel iki sayfa. Kontrol edilen sayfa sınırlarının dışında karakter bulunmadı. Geri okuma ve kimlik eşliği, değiştirilmiş bir belgenin güvenilirliğini garanti etmez. |

**Ölçüm** · 1080p tek yerel başsız Chrome 159 ortamında beş yeni tarayıcı oturumunda panel gezinme ve ilk iki kare 211, 125, 131, 404 ve 151 ms sürdü. Zaman çubuğu 180 değişimde kare aralığı p95 18,2 ms. Gösterge şeridindeki 15 metinde en düşük hesaplanan kontrast 6,67. Klavyeyle gösterge taşıma, gizleme ve yeniden gösterme başarılı. Ölçüm tüm uygulamaya ait bir erişilebilirlik sertifikası veya iki 3B sahneli T10 testi değildir.

## 4. Teslim bütünlüğü

- Python 3.12 sistem ortamında `python -B -X utf8 -m unittest discover -s tests -v` ile 109 testten 104 geçti, isteğe bağlı beş test atlandı. Yayın araçları ve projeye özel çözücü ortamı birlikte kullanıldığında aynı test keşfinde **109/109 geçti**. 100.000 tekrar sırasıyla 7,141 ve 7,625 saniye sürdü. Koşu içinde ağ ve alt süreç sayıları 0.
- 67 dosya yeni bir Türkçe dizine çıkarılıp kaynakla karşılaştırıldı. Kilitteki 66 dosya doğrulandı. Skill denetimi `Skill is valid!` verdi. Ay, vardiya, depo ve C deneyleri eski raporu, olayları ve deney kaydını birebir üretti. Karar kayıtlarının yalnız oluşturma zamanı farklı.
- Python ve isteğe bağlı araçlar arşive gömülmedi. Proje sanal ortamına eklenen iki çözücü çekirdek komutlar için zorunlu değildir. [Kilit](simulation-studio-pro/references/lock.json) · [Three.js bildirimi](simulation-studio-pro/assets/LICENSE-three.txt) · [Kullanım ve sınırlar](simulation-studio-pro/references/yenilikler.md). Dağıtım ve lisans incelemesi kurumsal yayından önce ayrıca yapılmalıdır.

| Dosya | SHA-256 |
|---|---|
| simulation-studio-pro.zip | `91b99ac55cb1824be198e900012dbaf42e241316b0f6646dcb0f8b513a9f1d06` |
| Akis-Laboratuvari.html | `064e7221be47fdded9f216591c73f066d3fd6cba48e31215f0ebd1499e107e53` |
| Analiz-20.html | `1f44d8cd9087c411aaeb13cab39e6d53e08f4c76449e365b39a48d8aa8bbfb51` |
| Belgeler/sonuc.json | `e334720a98d0cab1db8295f5ff9a3fe3249942554585f3e1877977bfedb4a27f` |
| Belgeler-20/sonuc.json | `5eff3ee57e63603e28ac91afc6d380e4465be1450a0b6101cc319742f3182a79` |

## 5. Açık bırakılan kayıtlar

Yayın notu · CSV ve `--kesim` için `1.000` değeri 1 okunabilir. `1 500 dakika` taslağında 500 görünebilir ve işlem incelemeye yönelir. Süreleri ayraçsız tam dakika olarak yazın.

[391 özgün hedef](simulation-studio-pro/references/scope.csv) ile [143 P2 bağlantısı](simulation-studio-pro/references/status.csv) iki yönde eşleşir. 100 doğrudan P2, 27 ortak ve 16 geçiş kaydı vardır. Sınırlar tabloda satır bazındadır. 17 yerel kontrol, 114 sınırlı örnek, 9 kısmi, 2 ek kanıt bekleyen ve canlı kanıtı bu belgede ayrı verilen 1 kayıt bulunur. Sınırlı örnekler genel ürün kabulü sayılmaz.

- **T09b ve T11b açık**. Kullanıcı kararıyla farklı tarayıcı motoruna sahip ikinci fiziksel cihaz ve beş yeni kullanıcı testi yapılmadı.
- **SSP-115 ve SSP-233** gerçek Türkçe ses, gürültü ve bağımsız gerçek veri doğrulaması bekliyor.
- **SSP-32, 116, 119, 120, 219, 377, 379, 380, 385** kısmi. İnsan davranışı, arama kapsamı, fiziksel ekranlar, paylaşım, açıklanabilirlik, istemci maliyeti, temiz Windows, donanım profilleri ve kullanıcı testi sınırları korunuyor.
- Serbest dil, genel amaçlı grafik ve alan modelleri, farklı karar problemlerinde uzman çözücüler ve kalıcı istemci kurulumu bu kanıtlarla tamamlanmış sayılmaz. P3 ve P4 başlatılmadı. Geri dönüş sürümü 0.5.0'dır.

## English summary

The local 0.5.1 release passed 109 tests with optional dependencies enabled. Three live clients matched two Turkish requests across 12 fields each. The two reporting cases produced consistent editable outputs. Physical device, user, speech and field validation remain open.
