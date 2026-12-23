# Beş yıllık bakım kapasitesi · Koşullu fizibilite

> Bu rapor 0.6.0 saha modeline aittir. 0.6.6 yatırım takviminin fizibilitesi ayrı bir modeldir: [C raporu](https://obzeybek-web.github.io/simulation-studio-pro/yatirim/Yetkili-Test-C/belgeler/fizibilite.html), [başlangıç](docs/yatirim/BASLA.md).

**Karar durumu** · Sentetik çalışma için devam. Gerçek yatırım onayı için yeterli veri yok.

[Çift görünüm](Deney/karsilastirma.html) · [Hesap eki](Deney/sonuc.json) · [Varsayımlar](simulation-studio-pro/examples/site.json) · [Kabul ve açık işler](KABUL.md)

## Neden ilk ve üçüncü yıllar?

Bu örnekte **2027'de ekip aktarımı ve birinci hat siparişi, 2029'da ikinci hat siparişi** en düşük bugünkü maliyeti veriyor. İki hat sırasıyla 2028 ve 2030'da devreye giriyor. Sipariş ile işletmeye giriş arasında bir tam yıl var. Yıllık yatırım bütçesi 85.000 TL. İşletme gideri ayrı hesaplanıyor.

Başlangıçta altı grubun toplamı 112 araç. Bunların 100'ü lokomotif. Beş yılda lokomotif sayısı doğrusal olarak 130’a yükseliyor, diğer 12 araç sabit kalıyor. Günlük talep ayrı bir varsayım. Filo artışından doğrudan türetilmedi.

| Yıl | Lokomotif | Günlük talep | Kapasite | Yıl başı yatırım | Yatırımsız açık | D13 açığı | Neden |
|---|---:|---:|---:|---:|---:|---:|---|
| 2027 | 106 | 7 | 8 | 54.000 TL | 0 | 0 | Gelecek yıl dokuz işe yetişmek için H5 siparişi |
| 2028 | 112 | 9 | 10 | 0 | 376 | 0 | H5 açılır. Ekip aktarımı olmadan ekip sekiz işle sınırlıdır. |
| 2029 | 118 | 10 | 10 | 72.000 TL | 740 | 10 | Kapasite dolduğundan H6 siparişi |
| 2030 | 124 | 11 | 12 | 0 | 1.105 | 0 | H6 ve ikinci kademedeki ek ekip kapasitesi kullanıma girer. |
| 2031 | 130 | 12 | 12 | 0 | 1.470 | 10 | Ortak kesinti 10 günlük açığa yol açar. |

Açık birimi **karşılanamayan iş adedi**. Tablo, yılın ilk 10 gününde ortak kapasitenin bir azaldığı yolu gösterir. Her günün açığı kendi gününde sayılır. Normal yolda D13 beş yılın tamamında günlük yükü karşılar. Bu sayılar gecikmiş sefer veya arızalı araç sayısı değildir.

## Alternatifler

| Plan | Bugünkü maliyet | En yüksek yıllık açık | Hüküm |
|---|---:|---:|---|
| Y · Yatırım ve ekip aktarımı yok | 481.657,70 TL | 1.470 | Hizmet sınırı aşılır |
| D · Yalnız ekip aktarımı | 502.127,95 TL | 1.470 | Hat darboğazı değişmez |
| D12 · İlk iki yıl sipariş | 272.240,15 TL | 10 | Uygun ikinci seçenek |
| D13 · İlk ve üçüncü yıl sipariş | 264.780,27 TL | 10 | Uygun en düşük maliyet |

İki ekip kararı ile sıfır, bir veya iki kademeli 11 takvim çaprazlandı. **22 seçeneğin ikisi** iki yolda da yıllık en çok 12 açık ve yatırım bütçesi koşulunu sağladı. D13'te 2029'daki on açık kabul edildiği için ikinci siparişi bir yıl bekletmek mümkün. Bu sonuç yalnız tanımlanan seçenekler için geçerli. Gerçek alternatiflerin tamamı araştırılmadı.

- **Öneri ne zaman değişir?** Yalnız D13'ün bugünkü maliyeti 7.459,88 TL artarsa D12 öne geçer. Sıralama kuruşa yuvarlanmamış tutarlara dayanır.
- **Hedef ne zaman ulaşılamaz?** Yıllık sınır 9 işe düşerse denenen planların hiçbiri yeterli olmaz. Yatırımsız seçeneğin hizmet sınırını karşılaması için en az 1.470 açık kabul edilmelidir.
- **İskonto ve risk** · Normal ve ortak kesinti yollarına yarı yarıya ağırlık verdik. Bu olasılıklar ölçülmedi. D13 maliyeti %0’da 323.500,00 TL, %10’da 264.780,27 TL, %20’de 224.240,74 TL. Üç durumda da sıralamanın başı aynı. Para birimi reel 2027 TL.

D13 için yıl sonu net giderleri sırayla 39.400, 43.200, 42.700, 45.800 ve 26.400 TL. Son tutarda 18.900 TL kalan değer indirildi. İşlerin karşılanamaması ve devreye alma gideri ayrı. Yatırım tutarları yalnız yıl başında eklenir.

## Güvenilirlik bulgusu

İlk sentetik grupta 40 hizmet saati, 10 duruş saati ve 6 etkin onarım saati var. Üç teyitli arızanın biri tekrar, bir bildirim arıza hesabının dışında. Dört ekipmanın ikisi arıza olmadan gözlemden çıkıyor. İlk arızaya kadar tahmini sağkalım 4. saatte %75, 6. saatte %50. 6. saatte risk altındaki üç ekipmandan birinde ilk arıza gözleniyor, birinin takibi arızasız sona eriyor. 12. saatte risk altında kalan tek ekipmanın takibi de arızasız sona eriyor. Böylece 6. ve 12. saatlerde birer sağ sansür var.

Bin hizmet saatine düşen arıza ilk grupta 75, farklı ekipmanlardan oluşan sonraki grupta 100. Örnek küçüktür. Bu farktan gelecek dönem arıza olasılığı veya bakım periyodu çıkarılamaz. Yatırım modeli arıza yükünü ayrı girdiden alır.

## Doğrulanması gereken yerel kural ve limitler

| Alan | Örnekte kullanılan varsayım | Gerçek ölçüm ve izinli limit kaynağı | Uyum |
|---|---|---|---|
| Hizmet | 12 iş/yıl açık sınırı | Yetkili görev planı ve gerçekleşme yok | Belirlenemedi |
| Hat ve kaynak | 15 ortak işlem üst sınırı | Hat takvimi, ekip yetkisi, bakım talimatı, üretici limitleri ve saha ölçümü yok | Belirlenemedi |
| Yatırım | Bir yıl ön süre ve örnek maliyetler | Tarihli teklif, kurum bütçesi ve onaylı iskonto yok | Belirlenemedi |
| Arşiv ve RAMS | Tam gözlemli iki sentetik grup | İzinli kayıt, açık iş emri, gerçek maruziyet, mevzuat ve ECM dayanağı yok | Belirlenemedi |

Her işin 15 adımın tamamını kullandığı kabulü gerçek bakım türleriyle kontrol edilmeli. Yıllık ortalama ve toplu kapasite gerçek vardiya içi çakışmaları göstermez. Kuruma özgü karar için izinli kesitte ihtiyaç zamanı, uygun ikame, iş emri, personel, parça, saha ölçüleri ve maliyetler doğrulanmalı. T13b, ilgili P1 kullanıcı ve P2 alan kabulleri ayrıca açık.

Deney kimliği `f44d3c07ca6c38937a2b7290eeaad6a70eed635b60dbf22e65a0631e2dc73fbe`

## English summary

Under the synthetic assumptions, staffing reallocation and orders in years one and three minimize discounted cost among 22 schedules. Only two schedules meet both service and budget constraints. No real facility data, compliance assessment or investment authorization is included.
