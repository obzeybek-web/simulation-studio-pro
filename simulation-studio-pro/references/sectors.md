# S2 · 20 sentetik alan sınaması

Paket kökünde aşağıdaki komutlar tüm örnekleri, yalnız 287'yi ve testleri çalıştırır.

```text
python -B -X utf8 scripts/sectors.py
python -B -X utf8 scripts/sectors.py --alan 287
python -B -X utf8 -m unittest discover -s tests -p test_sectors.py
```

Yerleşik örneklerin kaynağı `examples/sectors.json`. İzinli yerel çiftler için [kiyas](yenilikler.md) kullanın. Karar, ilgili varsayımın deneydeki sonucudur. Gerçek işletme, bakım, personel, klinik, yatırım, ihale veya afet kararı üretmez. Dış kayıt, canlı çağrı ve otomatik yayın yok. 279 bu deneyin dışında.

`hesapla(alan, veri)` için anahtarlar ve birimler örnektekiyle birebir eşleşmelidir. Fazladan alan, eksik alan ve birim adı değişikliği reddedilir. Sayılar 0 ile 10⁹ arası tam sayı, bayraklar 0 veya 1, diziler ve oyun adımları 1–1000 uzunluğundadır. Alan adlarında dk dakika, s saniye, ms milisaniye, us mikrosaniye, rps saniyedeki istek, pb kurmaca para birimidir. Doğru etiketle verilen yanlış ölçüyü veya gerçek yetkiyi bu denetim saptayamaz.

Her satırda varsayılan kararı ve tek bir girdi değiştiğindeki karşılığını `tests/test_sectors.py` sınar. Test aynı kaydı başka bir alana aktarmayı da dener ve ret bekler.

| Alan | Sınır ve hesap kanıtı | İlk karar | Değişiklik ve yeni karar |
|---|---|---|---|
| 277 · Demiryolu işletmeciliği | Araç 45. dakikada hazır, kalkış 40. dakikada. Yedek hazır kabul edilir, görev uygunluğu ve yetki aranır. | ikame | `yetki=0` → bekler |
| 278 · Lokomotif ve vagon bakım yönetimi | Tek sınıfta paralel iş. Üç lokomotif işi için iki araç ve iki tam parça seti var. Vagon işlerini ekleme. | iş kalır | `lokomotif=0` → tam |
| 280 · Fabrika ve üretim hatları | İlk çevrimde dolu tampon iki dakika engel olur. Eşzamanlı çıkış önce işlenir. | bloke | `bosalma_dk=4` → açık |
| 281 · Depo ve lojistik yönetimi | Ardışık dört aşama 25 dakika sürer. Paralel işlem yok. | geç | `transfer_dk=9` → zamanında |
| 282 · Tedarik zincirleri | İlk gecikmenin iki günü ikinci siparişe taşınır. İkinci işin vadesi planlı başlangıcından ölçülür. | sarktı | `ara_gun=3` → korundu |
| 283 · Stok yönetimi | Bağımsız talep sayacı altı talep gösterir. Sonradan dönen iki ürün geçmiş talebi karşılamaz. | eksik kayıt | `kayit_adet=6` → tam kayıt |
| 284 · Limanlar ve terminaller | Tek vinç yeterlidir. Öndeki üç geçiş dahil kapı başına geliş 16. dakika. Kendi geçişi hariç. | taşar | `kapi_kuyruk=2` → sığar |
| 285 · Trafik ve ulaşım | Otobüste yirmi fazla yolcunun on ikisi alternatif rotaya sığar. Raylı seçenek ayrı. | açık | `otobus=0` → yeterli |
| 286 · İnşaat ve şantiye planlaması | Önceki iş bitse de vinç beşinci güne kadar dolu. Son teslim sekizinci gün. | geç | `vinc_bos_gun=4` → zamanında |
| 287 · Enerji sistemleri | Sabit güç, kayıpsız üç saat. İki kW fark altı kWh açığa dönüşür. | açık | `uretim_kw=7` → denge |
| 288 · Personel ve iş gücü yönetimi | İki grubun yük farkı üç saat. Deney sınırı iki saat. Kişi puanı yok. | kısıt ihlali | `diger_saat=5` → uyumlu |
| 289 · Hastane ve hizmet süreçleri | İki anonim hizmet fişi hazır. Büyük sıra puanı önde, eşitte önce gelen, tam eşitte A. Klinik yorum yok. | B | `oncelik_b=1` → A |
| 290 · Finansal ve ekonomik modelleme | Aynı baz yılında bir yıllık üç kaybın en büyüğü iskonto sonrası 100 para birimi. Olasılık tahmini yok. | eşik üstü | `esik_pb=100` → eşik içinde |
| 291 · İhale ve satın alma süreçleri | İptalde yeniden başlatma üç gün ekler. Takvim varsayımsal, karar insanda. | iptalde gecikir | `iptal_ek_gun=2` → sığar |
| 292 · Yazılım ve sunucu kapasite analizleri | İki yükte kaydedilmiş gecikmeler. En yakın üst sıra P95 değeri 8 ms’den 14 ms’ye çıkar. | aşım | `asim_ms=14` → sınır içinde |
| 293 · Çok ajanlı yapay zekâ sistemleri | Kayıtlı iki ardışık deneme. Yedi para birimi, 15 ms ve sıfır hata. Canlı çağrı yok. | başarısız | `butce_pb=7` → başarılı |
| 294 · Eğitim ve mühendislik animasyonları | Sıfırdan sabit hızla 12 m. Son kare konumu ve açıklaması aynı ölçüyle karşılaştırılır. Temsili etiketi şart. | tutarsız | `aciklama_m=12` → tutarlı |
| 295 · Bilimsel araştırmalar | İlk iki nokta (0,0) ve (1,1) sabit. Önceden belirli iki hipotezi üçüncü noktada sınar. Körlüğü kullanıcı sağlar. | kare | `kor_x=4` → doğrusal |
| 296 · Oyun ve sanal ortam simülasyonları | Dört sabit adımda 12 birim. Hesap süresi adım başına bütçeyi 1000 µs aşar. Görüntüleme hızı hesaba girmez. | bütçe aşıldı | `islem_us=16000` → bütçe içinde |
| 297 · Afet ve acil durum senaryoları | Sıfır gözlem riski sıfırlamaz. Ana yol kapalıyken alternatif yalnız uzman varsayımıyla sınıflanır. Gerçek yönlendirme yok. | inceleme eksik | `uzman=1` → alternatif |

297 için yalnız bağımsız, eş olasılıklı, sayısı önceden belirlenmiş n denemede sıfır olay varsayımı altında tek taraflı %95 üst sınır `1 − 0,05^(1/n)` olur. Örnekte yaklaşık %2,95 bulunur. Olay gözlenmişse bu özel hesap boş bırakılır.
