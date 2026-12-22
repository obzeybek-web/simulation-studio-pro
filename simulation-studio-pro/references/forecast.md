# F2 · Bir gün ileri sıralı sınama

Paket kökünde Python 3.12 kullanın.

```powershell
python -B -X utf8 scripts/forecast.py
python -B -X utf8 scripts/forecast.py --dosya examples/series.json --yerel-izin
python -B -X utf8 tests/test_forecast.py
```

`scripts` modül yolundayken `forecast.calistir([])` aynı sözlüğü döndürür. Dış dosyada açık izin zorunlu. En fazla 1 MB yerel UTF-8 JSON verin. Çıktıda son çeyreğin değerleri de görünür. Kişisel veri kullanmayın.

## Girdi sözleşmesi

`examples/series.json` dosyasını örnek alın. Bütün alanlar zorunludur. Fazla veya yinelenen anahtar reddedilir. D1'de doğrulanmış tek günlük seri bu şemaya çevrilir. Otomatik birim veya boşluk tamamlama yapılmaz.

- `satir` dizisinde örnek bir kayıt `["2025-01-01","2025-01-01",60,false]`. Sırasıyla gözlem günü, kayda giriş günü, değer ve bağımsız anomali etiketi. Etiket yalnız test puanında kullanılır. Günler kesintisiz ve aynı yerel takvimde olmalı. Bir gün kapanınca değer ertesi gün başlamadan bilinmeli. Gecikmeli giriş reddedilir.
- `tur` sentetik veya olcum. `birim` puan, dk veya adet. Yalnız puan negatif olabilir. Adet tam sayı olmalı. Değerler sıfır veya mutlak değeri 0,000001 ile bir milyar arasındaki sayılardır. `kesim` değerlendirme günüdür. `sansur` yalnız false olabilir. Tamamlanmamış gözleme sıfır yazmayın.
- `rejim` takvim veya denge. `isinma` baştan atılacak 0–1000 gün. Toplam en çok 10.000 gün ve ısınma sonrası kullanılabilir en az 100 gözlem gerekir. Eğitim ilk yarı, kalibrasyon sonraki çeyrek, test kalan günlerdir. Kesim indisleri aşağı yuvarlanır.
- Veriyi incelemeden önce `esik` olay düzeyini, `etki` gerekli asgari günlük kazanımı, `tavan` tek günlük mutlak kayıp üst sınırını aynı birimde belirtin. 0 < etki < tavan. `aile` planlanan karşılaştırma sayısıdır (1–10.000). Bu seçimleri, veri kesimini ve deneme sayısını önceden kaydedin. Araç ön kaydı doğrulayamaz.

## Kabul örneği ve sınırları

| No | 240 günlük sentetik seride kontrol | Yorum sınırı |
|---|---|---|
| 48 | Kalibrasyonda 1, 2 ve 7 günlük gecikmelerden en düşük ortalama mutlak hatayı veren 2 gün seçilir. Eşitlikte kısa gecikme alınır. Testte basit hata 2,43 puan, modelinki 2,75. | Üstünlük kapısı geçilmezse sonraki gün boş kalır. |
| 132 | 28 Ağustos 2025 kesiminde model basit kıyası geçemedi. 29 Ağustos için tahmin yayımlanmadı. | Kesimden geri kalan seri, son on hata medyanının mutlak değeri yarı genişliği aşan seri veya test kapsamı %80 altında kalan seri bloke edilir. Güncellik belirtilen kesime göredir. |
| 135 | Her gün gerçekleşme gelince mutlak hata kalibrasyon bandının dışına taşmış mı kontrol edilir. | Otomatik işaret, inceleme adayıdır. Canlı izleme yoktur. |
| 203 | İlk 120 gün eğitim, ardından 60 gün kalibrasyon, son 60 gün test. | Testte yeniden öğrenme yapılmaz. Aynı testi görüp yöntem değiştirirseniz yeni bir dönem ayırın. |
| 205 | En küçük karelerle öğrenilen tek gecikmeli doğrusal modelin eğimi yaklaşık −0,991. | Sabit eğitim girdisinde eğim tanımsız kalır. |
| 206 | Model önceki günü, basit yöntem kalibrasyonda seçilen gecikmeyi kullanır. Her ikisi de yalnız geçmişi görür. | Son girdi eğitimdeki açıklayıcı değerlerin aralığından çıkarsa veya adet ve süre bandı negatife inerse ileri sonuç verilmez. Çok adımlı yol üretilmez. |
| 207 | Bir etiketli olay yakalandı, 59 olaysız günde 10 yanlış alarm çıktı. | Tek olay duyarlılık konusunda güvence sağlamaz. Payda sıfırsa sonuç null olur. |
| 212 | Bir gün önceden 45 puan ve üstünü bildiren model 30 olayı yakaladı, yanlış uyarı yok. İki gün gecikmeli basit yöntem de aynı sonucu verdi. | Sonraki ayrı dönemde aynı eşikle iki yöntemi sessizce çalıştırıp kaçırma ve yanlış alarm maliyetini karşılaştırın. Amaç inceleme yükünü ölçmek. Sinyal müdahale emri değildir. |
| 219 | `iz` dizisindeki kaynak gününü giriş satırına bağlayın. Sabit + eğim × önceki değer + düzeltme = model. | Katkı cebirseldir. Gerçek neden bilinmiyor. SHA-256 giriş dosyasını tanımlar. |
| 231 | Eğitim artıklarına normal ve Laplace dağılımı uydurulur. Kalibrasyonda ampirik en büyük dağılım farkı ile merkezi %95 dışında kalan payın %5'ten mutlak sapması toplanır. | En iyi skor 0,25 altında ve mutlak ilk gecikme korelasyonu 0,30 altında olmalı. Örnekte korelasyon 0,409 olduğu için seçim yok. Aykırılar korunur. Bu bir taramadır, uygunluk testi p değeri üretmez. Sansürlü veri reddedilir. |
| 232 | Kalibrasyon hatasına medyan düzeltme eklenir. 0,214–0,814 arasındaki düzeltmeler aynı mutlak kaybı verir. | Düzeltilmiş mutlak hataların ampirik %90 yüzdeliği bant yarıçapıdır. Testte kapsama %81,67. Gelecek için %90 garantisi yoktur. |
| 233 | `olcum` ile ayrılmış dönem sonuçları incelenebilir. | Gerçek saha verisi ve bağımsız doğrulayıcı kanıtı yok. Ölçümde ileri çıktı kapalıdır. |
| 234 | Sentetik dengede 10 gün atıp ham ve kalan eğitim ortalamasını, ilk ve son on günü karşılaştırın. | Dengeye erişildiği otomatik kabul edilmez. Takvimde ve ölçümde gerçek başlangıç birikimi korunur. |
| 238 | İki karşılaştırmaya bölünmüş alfa 0,025. Sınırlı eşlenmiş kazanç ortalaması −0,32 ve alt sınır −14,35 puan. Gerekli etki 3 puan. | Hem ham fark hem alt sınır eşiği kesin aşmalı. Sonuç yalnız önceden tanımlı test dönemi için geçerlidir. |

### Bağımlı günlerde çıkarım

Her gün için D = min(tavan, basit mutlak hata) − min(tavan, model mutlak hatası). D geçmişe bağlı olabilir ve iki uç arasındaki genişlik 2 × tavan kadardır. Sabit n test gününde, o güne kadar bilinen geçmişe koşullu beklenen günlük D değerlerinin ortalaması için tek yönlü Hoeffding–Azuma alt sınırı kullanılır.

`ortalama(D) − tavan × sqrt(2 × ln(aile / 0,05) / n)`

Bu hesap sınırlı farkların koşullu merkezlenmesine ve Bonferroni düzeltmesine dayanır. Günler bağımsız varsayılmaz. İlk gecikme korelasyonu tanı amaçlıdır. Geleceği gören özellikler, seçilmiş test penceresi veya sonuçlara bakarak durma çıkarımı geçersiz kılar. Sınır gelecekteki başarıyı, alarm performansını veya saha güvenliğini garanti etmez. Açık örnekler bağımsız T03, T05 ve T12 kabulü sağlamaz.

İki günlük döngü ilk geliştirme koşusunda görüldü. Bu veri artık regresyon örneğidir. Ayrı olumlu kontrol test_forecast.py içinde sabit tohumlu 6.000 günlük sentetik bir süreçtir. Tekrarlanabilir sınamalar gerçek saha kanıtı sağlamaz.
