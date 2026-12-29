# Aylık arıza, onarım ve aksama riski

0.6.4-dev ile eklenen, 0.12.3-dev paketinde hesabı değişmeyen model `rams-1.1`. Yalnız yerel ve sentetik P3 deneyi. Aynı günün büyüyen filoyla beş yıla yayılmış ve yatırım kararına bağlanmış hâli için [yatırım deneyini](yatirim.md) kullanın. Python 3.12 ile bu paketin skill dizininde çalıştırın.

```powershell
python -B -X utf8 scripts/lab.py rams rams1
python -B -X utf8 scripts/lab.py rams-dogrula rams1
```

Kullanılmamış bir klasör adı seçin. Örnek yaklaşık yarım dakika sürer. Komut `rams.html` ve `rams.json` yazar. Doğrulama bütün tekrarları aynı girdiden yeniden çözer ve iki dosyayı bayt bayt karşılaştırır. Başarısızsa sonucu kullanmayın. HTML tek başına, çevrimdışı açılır.

[Örnek ayı](../examples/rams.json) kopyalayıp değiştirmek için dosyayı iki komutta da açık izinle verin. Dosya en çok 32 KiB olur ve `kaynak` alanı `sentetik` kalır.

```powershell
python -B -X utf8 scripts/lab.py rams rams2 --dosya ay.json --yerel-izin
python -B -X utf8 scripts/lab.py rams-dogrula rams2 --dosya ay.json --yerel-izin
```

## Ne sorar?

[Rota deneyi](rota.md) tek bir günü kesin sürelerle çözer. Bu deney aynı günü bir takvime yayar ve şunları sorar.

- Hangi günlerde en az bir görev aksar, hangi etken yüzünden?
- İki düzenden hangisi arıza, değişken süre ve kaynak yokluğu altında daha dayanıklı?
- Hangi varsayım değişirse tercih de değişir?

Yedek lokomotif ihtiyaç saatinde hazırsa görev aksamış sayılmaz.

## Bir ay nasıl ilerler?

Günün çizelgesi, önceliği ve yedek seçimi `rota.py` içindedir. `rams.py` onu her gün o günün lokomotifleri, hatları ve ekipleriyle çağırır. Günler arasında üç şey devreder: hizmet maruziyeti, onarım kuyruğu ve planlı bakım.

1. **Sabah.** Onarım yeri, önceki günlerden kalan işleri giriş sırasıyla sürdürür. Bugün biten lokomotif, dönüşünden bir geçiş süresi sonra rutin rotasına başlar. Bitmeyen o gün yoktur.
2. **Gün.** Takvimdeki ve o gün çekilen kesintiler uygulanır. Çizelge ve tahsis çözülür.
3. **Sefer.** Lokomotif yalnız seferde maruziyet biriktirir. Birikim arıza eşiğini aşarsa sefer yolda kesilir. Lokomotif o gün başka göreve çıkmaz, çekme süresinden sonra onarım sırasına girer. O gün başka görevi varsa, ihtiyaç saati geçmemiş görevler sabahki kuralla yeniden dağıtılır. Zamanındaki plan ve başlamış görev değişmez. Yedek ancak hazır, boş, yetkin ve göreve verilebilir durumdaysa atanır.
4. **Akşam.** Bitmeyen onarım ertesi iş penceresine kalır. Onarım ekibinin çalışmadığı gün iş ilerlemez.

Yolda kesilen sefer zamanında çıktığı için aksama sayılmaz. Bu yüzden iki ölçü vardır. `aksamali_gun`, en az bir görevin zamanında çıkmadığı gündür. `genis_gun` buna seferin yolda kaldığı günü de ekler. İki ölçünün kararı ayrı yazılır.

Adım süresi, adım başlamadan önceki ölçümle bilinir. Kalan vardiyaya sığmayacak iş başlatılmaz. Tahsis, günün hazır olma saatlerini birlikte görür. Testte aynı günler yalnız o ana kadarki bilgiyle dağıtıldı ve örnekte aynı sayıda görev karşılandı.

## Olasılık nereden gelir?

| Etken | Varsayım, girdide değiştirilir | Hesap |
|---|---|---|
| Arıza | Grubun `ariza_10000_saat` hızı. Sabittir, yaşlanma yoktur. | Birim üstel eşik. Eşik, hız × hizmet süresi ile dolar. |
| Onarım | `saat_yuzde`: saat ve yüzde çiftleri, `cekme`, `vardiya` | Kesikli dağılımdan çekilir. |
| Rutin adım süresi | `sure_yuzde`: planın en az, en sık, en çok yüzdesi | Üçgen dağılım, dakikaya yuvarlanır. Sapma kapatılınca en sık değer değil, plan süresi kullanılır. |
| Bilinen kesinti | `takvim`: planlı bakım, kapalı hat, eksik ekip, çalışmayan onarım yeri | Verilen günlerde kesin. |
| Rastlantısal kesinti | `gunluk_olay`: `binde` olasılık | Her gün bağımsız çekilir. |

Günde bir arıza olasılığı h saat hizmette `1 − exp(−hız × h / 10000)` olur. Arıza hızı simülasyona yalnız varsayım olarak girer. Kesitten hesaplanan hız onu değiştirmez, yanında gösterilir.

**Eşlenmiş koşullar.** Her tekrarın süreleri, kesintileri, arıza eşikleri ve onarım süreleri politikadan önce üretilir. Bütün düzenler ve taramalar aynı tekrarı okur. Bir lokomotifin üçüncü arızası her düzende aynı eşiği ve onarım süresini taşır. Arızanın günü değişebilir, çünkü eşik takvimle değil hizmetle dolar. Aynı tohum aynı baytları verir.

## Sonuç nasıl okunur?

| Alan | Anlamı ve paydası |
|---|---|
| `gunler[].p[].oran` | O gün en az bir görevin aksadığı tekrar / bütün tekrarlar. %95 Wilson aralığı. |
| `gunler[].fark` | İki düzenden yalnız birinin aksadığı tekrar sayıları ve eşlenmiş oran farkı. |
| `aksamali_gun`, `fark` | Ay başına ortalama ve eşlenmiş fark. Student t aralığı. Kritik değer Cornish–Fisher açılımıyla bulunur. |
| `karar.tercih`, `karar.genis_tercih` | Zamanında çıkış ve yolda kalan sefer dahil ölçülerin ayrı kararları. `karar.birlikte` ikisi aynı yönde kesinse tek öneri verir. |
| `alternatifler[]` | `ilkten_az` ve `ikinciden_az`: iki ana düzene karşı ayrı eşlenmiş fark. `genis` aynı kıyasın ikinci ölçüsüdür. |
| `secenek` | İki ana düzenden de kesin iyi olanların en az aksayanı. Böyle bir seçenek yoksa boştur. |
| `zamaninda` | Zamanında karşılanan görev / bütün görevler. |
| `neden` | Aşağıdaki karşı olgu sınaması. İzdeki `plansiz`, planlı lokomotifin neden gitmediğini ayrıca yazar. |
| `ram.R` | Arıza / hizmet saati. |
| `ram.A` | Takvim saatinden arıza ve planlı bakım duruşu düşülür. Çakışan saat bir kez sayılır. Görev başarısı değildir. |
| `ram.M` | Biten onarım, ay sonunda açık kalan, iş saati ve beklemeli duruş ayrı. |
| `emniyet` | Her zaman `bekliyor`. Bu deney emniyet sonucu üretmez. |

**Neden.** Aksayan her görev için o gün, aynı arıza eşikleriyle baştan yürütülür. Planlı bakım, arıza, kaynak yokluğu ve süre sapması tek tek kaldırılır. Gün içindeki arıza ve yeniden dağıtım bu denemede de olur. Yalnız biri görevi kurtarıyorsa o yazılır. Hiçbiri ya da birden çoğu kurtarıyorsa `coklu`, hepsi kalksa da aksıyorsa `duzen` yazılır. `duzen`, sorunun rastlantı değil plan olduğunu gösterir.

**Tercih.** Fark her yerde ilk düzen eksi ikinci düzendir. Aralığın tamamı `karar.asgari_gun` değerini aşarsa bir düzen seçilir. Tamamı bu sınırın içindeyse `esit`, değilse `belirsiz` yazılır. Yönü belli ama eşiği kesin aşmayan fark da `belirsiz` kalır, sayfa bunu ayrıca söyler. Eşik sonuçtan önce girdide durur. `saha_karari` her zaman boştur.

**İki ölçü ters düşerse** `karar.birlikte` alanı `celisik` olur ve tek öneri yazılmaz. Zamanında çıkışın mı yolda kalmamanın mı önce geldiği bir işletme kararıdır. Yalnız biri kesinse `yalniz_zamaninda` veya `yalniz_yolda` yazılır.

**Başka düzenler.** Her alternatif, taramanın kendi tekrarlarında iki ana düzene karşı ayrı ayrı kıyaslanır. İlkini geçip ikincisinden kötü olan düzen önerilmez. Yeşil ve kırmızı yalnız fark eşiği kesin aşınca kullanılır. `secenek.ayrilmayan`, en iyiden farkı eşiği kesin aşmayan diğer adayları sayar.

**Kullanılabilirlik düşerken zamanında çıkış artabilir.** Daha çok görev karşılanınca lokomotifler daha çok hizmet saati biriktirir, daha çok arızalanır ve daha uzun durur. Örnekte 08:30 düzeni hizmeti 804 saatten 852 saate, yolda arızayı 4,2'den 4,6'ya, arıza duruşunu 132 saatten 149 saate çıkarır. Kullanılabilirlik %95,3'ten %94,9'a iner, zamanında çıkış %75,0'dan %86,1'e çıkar.

**Aralık neyi söylemez?** Tekrar artınca aralık daralır, varsayım doğrulanmış olmaz. Her aralık tek başına %95'tir, otuz gün için birlikte güvence vermez. Taramadaki en iyi seçenek aynı tekrarlardan seçildiği için üstünlüğü biraz iyimser olabilir.

## Kesit: varsayım veriye dayanıyor mu?

`gecmis` alanı ayrı bir sentetik filo kesitidir. Her birimde takvim saati ve hizmet sayacı ayrı okunur. `kesim` anına kadarki kayıtlar eğitimdir, sonrası dış dönemdir.

- **Maruziyet** hizmet sayacının artışıdır. Takvim saati maruziyet değildir. `asgari_maruziyet` altında hız desteği yazılmaz, sıfır maruziyette hız boştur.
- **Arıza** yalnız teyitli kayıttır. Bildirim ve planlı bakım ayrı sayılır, hıza girmez. Yinelenen arıza ayrı sayılır ve hıza girer.
- **Sansür.** Son dönüşten beri arızasız geçen süre açık aralıktır, arıza gibi kapatılmaz. Yaşam tablosu arızalar arası hizmet süresini kullanır. Kesim anında süren aralık dış döneme o ana kadarki yaşıyla girer ve yalnız o yaştan sonra risk kümesinde sayılır (geç giriş). Gözlem başındaki aralık, önceki geçmiş bilinmediği için sıfırdan başlar.
- **Açık onarım.** Biten onarımların ortalaması uzun işleri dışarıda bırakır. Yanında açık süreyi de katan alt sınır verilir. Kesim anında bitiş saati bilinmez ve kullanılmaz.
- **Geç kayıt.** Kesimden önce olan ama sonra kaydedilen arıza eğitimde görünmez, `gec_kayit` olarak dış dönemde sayılır.
- **Dış dönem.** Eğitim hızından, dış dönemin maruziyetine göre beklenen arıza aralığı kesin Gamma–Poisson dağılımıyla bulunur. Olasılıklar logaritma uzayında hesaplanır, bu yüzden çok uzun dış dönemde de sonuç sonlu kalır ve kısa sürer. Gözlenen sayı aralığın dışındaysa `disinda` yazılır. Kıyas yapılamıyorsa `neden` alanı `egitim`, `dis_donem` veya `ikisi` olur. Hiçbir grup kıyaslanamadıysa uyum iddiası yazılmaz. Dış dönem ne hıza ne simülasyona girer. Varsayım da bu sonuca göre ayarlanmaz.

Örnekte dizel grubunun dış dönemi aralığın dışındadır: beklenen 8–26, gözlenen 28. Çift modlu grubun maruziyeti yetersizdir. İkisi de bilerek görünür bırakıldı. Aralıkta kalmak da gelecek için doğrulama değildir.

## Sonuç hangi varsayımda değişir?

Örnekte 800 tekrar, taramalarda 200 tekrar vardır. Sayılar ayda aksamalı gündür.

- 08:00 düzeni 29,2, 08:30 düzeni 16,1. Eşlenmiş fark 13,0, aralık 12,8–13,2.
- Yolda kalan sefer de sayılırsa 29,3 ve 18,4 gün. Eşlenmiş fark 10,9, aralık 10,7–11,1. Tercih aynı yöndedir.
- 08:00 düzeninde G5 plan sürelerinde de yetişmez. Aksayan görevlerin çoğu `duzen` nedenlidir. 08:30 düzeninde G3'ün payı 10 dakikaya iner, bu payı en çok süre sapması yer.
- L6 20 veya 30 dakika erken gelirse 08:00 düzeni öne geçer. 08:30 düzeni G3'ün payını yediği için aksamaya devam eder.
- Torna süreleri %20 uzarsa iki düzen de her gün aksar, fark kalmaz. %10 uzarsa fark 1,4 güne iner. Yolda kalan sefer de sayılınca bu fark 1,1 gündür (1,0–1,3) ve 1 gün eşiğini kesin aşmaz.
- Rutin bakım yalnız sefer sonrası gerekiyorsa fark 3,4 güne iner. Örnek her gün rutin gerektiğini varsayar.
- Arıza hızı dört katına çıkınca tercih değişmez, fark 8,9 güne iner.
- 08:30 düzenine L2 önceliği eklenince 8,8 gün (8,5–9,2, 200 tekrar). 08:00 düzenine göre 20,3, 08:30 düzenine göre 7,3 gün az (6,9–7,6). Denenenler içinde en azı budur.
- 08:15 başlangıç 08:30'a göre 0,9 gün az aksar (0,5–1,3). Yön belli, 1 gün eşiği kesin değildir. Bu yüzden iyi diye işaretlenmez.

Belirsizlik kapatılınca sonuç rota deneyinin gününe döner: 08:00 düzeninde her gün bir görev, 08:30 düzeninde hiçbiri.

## Model `rams-1.1` neyi değiştirdi?

Önceki sayıları karşılaştıracaksanız: gün içi arızadan sonra yeniden dağıtım eklendi, süre sapması kapatılınca plan süresi kullanılıyor, dış dönem yaşam tablosu geç girişle kuruluyor. Örnek ayda aksamalı gün, fark, neden ve arıza sayıları değişmedi. Bunun nedeni, örnekteki görevlerin zamanda çakışması ve hiçbir lokomotifin aynı gün ikinci göreve yazılmamasıdır. Süre dağılımlarının en sık değeri de planın %100'üdür. Yalnız dış dönem yaşam tabloları değişti.

## Girdi sınırları

En çok 60 gün, 50–5000 tekrar, iki politika, altı alternatif, sekiz tarama. Toplam gün hesabı sınırı aşarsa koşu başlamadan reddedilir. Bütün sayılar tam sayıdır. `gunluk_plan`, rota girdisinin kendisidir. `politikalar[].degisim` rota değişikliklerini alır. Tarama türleri `kapat`, `gelis`, `sure`, `ariza` ve `rutin` olur, her biri taban değerini içerir.

Kapsam dışı: maliyet, mevzuat, emniyet uygunluğu, yaşlanma, yolda kalan seferin kurtarılması, parça stoku, birden çok onarım yeri, hafta sonuna özel plan, geceyi aşan görev ve talep değişimi. Süreler, kesintiler ve arızalar birbirinden bağımsız çekilir. Gerçekte birlikte kötüleşebilirler.

Bütün adlar, saatler ve kayıtlar kurgudur. Bağlayıcı saha, yatırım veya emniyet kararı yoktur. T09b, T11b ve T13b ile saklı bağımsız T03 ve T05 kabulü açık kalır.
