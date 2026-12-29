# Görev rotası, vardiya ve yetkili ekip

0.6.3-dev ile eklenen, 0.12.3-dev paketinde hesabı değişmeyen yerel ve sentetik P3 deneyi. Aynı günün arıza ve süre belirsizliğiyle bir aya yayılmış hâli için [aylık risk deneyini](rams.md) kullanın. Python 3.12 ile bu paketin skill dizininde çalıştırın.

```powershell
python -B -X utf8 scripts/lab.py rota rota1
python -B -X utf8 scripts/lab.py rota-dogrula rota1
```

Yeni klasör için kullanılmamış bir ad seçin. Komut `rota.html` ve `rota.json` yazar. Doğrulama iki dosyayı aynı girdiden yeniden üretir ve bayt bayt karşılaştırır. Başarısızsa sonucu kullanmayın. HTML tek başına, çevrimdışı açılır.

[Örnek günü](../examples/rota.json) kopyalayıp değiştirmek için dosyayı iki komutta da açık izinle verin. Dosyada `kaynak` alanı `sentetik` kalmalıdır.

```powershell
python -B -X utf8 scripts/lab.py rota rota2 --dosya gun.json --yerel-izin
python -B -X utf8 scripts/lab.py rota-dogrula rota2 --dosya gun.json --yerel-izin
```

## Ne sorar?

[Kesinti deneyinde](kesinti.md) her iş aynı 15 adımdan geçiyordu, bu yüzden kapanan torna bütün işleri durduruyordu. Burada her lokomotif yalnız kendi rotasındaki hatlara girer. Örnekte altı lokomotifin üçü tornaya uğrar. Üç soru sorulur.

- Vardiya ve yetkili ekip kısıtı hangi görevi aksatır?
- Hangi görev, uygun yedek sayesinde zamanında karşılanır?
- Torna kapanınca yıkama gibi ilgisiz işler sürer mi?

## Hesap ve seçim kuralı

Zaman tam sayı dakikadır. Aralıklarda başlangıç dahil, bitiş hariçtir. Aynı dakikada önce hat ve vardiya sınırları, sonra biten adımlar, gelen lokomotifler, başlayan adımlar ve en son görev tahsisi işlenir.

1. **Sıra.** Planlanan görevi erken kalkan lokomotif önceliklidir. Eşitlikte küçük kimlik öne geçer.
2. **Adım.** Bir hat ve o işleme yetkili bir ekip aynı anda boşsa adım hemen başlar. Adım bölünmez. Kapanmaya veya vardiya sonuna sığmıyorsa başlamaz. Birden çok ekip uygunsa en az yetkisi olan seçilir.
3. **Planlı görev.** Lokomotif ihtiyaç saatinde hazırsa görevinde kalır. İhtiyaç saati, kalkıştan hazırlık süresi çıkarılarak bulunur. Tam o dakikada hazır olmak yeterlidir.
4. **Yedek.** Açık görevler, özelliği uyan, hazır olan ve o saatlerde başka göreve tahsisli olmayan lokomotiflerle eşlenir. En çok görevi karşılayan eşleme alınır. Eşitlikte önce erken kalkan görev karşılanır.

Her senaryo aynı temel girdinin kopyasına uygulanır. Yazmadan önce ayrı bir denetim çakışma, yetki, vardiya, kapanma, adım sırası ve çifte tahsis arar. İhlal varsa kayıt üretilmez.

**Müdahale karşılaştırması.** Aynı koşulda önce aksayan görev sayısı, sonra yapılan değişiklik sayısı en az olanlar listelenir. Bir seçenek birden çok değişiklik taşıyorsa her biri sayılır. Yeni ekip isteyenler işaretlenir. Bu bir maliyet veya uygunluk sıralaması değildir.

## Sonuç nasıl okunur?

| Alan | Anlamı |
|---|---|
| `neden.tur` = `kisit` | Planlı lokomotif sahada yalnız olsa da yetişemez. Sıra değişikliği onu kurtarmaz. |
| `neden.tur` = `sira` | Yalnız olsa yetişirdi. Gecikme önündeki işten gelir. |
| `alt_sinir` | Verilen hat, ekip ve vardiya düzeninde hiçbir sıra, bekletme veya tahsisle altına inilemeyecek aksama sayısı. |
| `sira_denemesi` | Bütün öncelik sıralarının en iyi ve en kötü sonucu. `one_al`, seçili sıranın başına tek başına alındığında en iyi sonuca ulaşan lokomotifleri verir. Daha önce öne alınan varsa o da hesaba katılır. Yedi veya daha çok lokomotifte denenmez ve boş kalır. |
| `serbest_tahsis` | Aynı çizelgede planlı lokomotifler başka göreve aktarılabilseydi kalacak aksama. |
| `kaydirma` | Taranan ekibin vardiyası bütünüyle kaydırılınca aksayan görevler. Sınırlar bir dakika duyarlıdır. |

**Neden nasıl seçilir?** En uzun bekleme değil, sonucu değiştiren bekleme aranır.

- `sira`: Göreve yetişmek hâlâ mümkünken başlayan sıra beklemelerinden, kalan rotanın en erken bitişini en çok geciktiren yazılır. Görev kaçtıktan sonraki bekleme ile sonraki vardiyayı beklerken nasılsa geçecek süre neden sayılmaz. Tek bekleme yazılır, başka beklemeler de katkı vermiş olabilir.
- `kisit`: Hat ve ekip engelleri tek tek kaldırılıp rota yeniden hesaplanır. Lokomotifi en erken bitiren engel yazılır. Hat açık veya ekip görevde olduğu halde iş kalan süreye sığmadıysa `hat_yetmez` ya da `vardiya_yetmez` yazılır. Aynı kaynağın kapalı olduğu en uzun aralık da metne eklenir.
- `rota_suresi`: Hiçbir engel olmasa da geliş saati ve rota süresi ihtiyaç saatine sığmaz.

Beklemede birden çok engel varsa sırasıyla hat, yetki, vardiya ve doluluk yazılır. Yani kapalı hatta bekleyen bir iş için o sırada ekibin de vardiyada olmaması ayrıca görünmez.

`rota.json` girdiyi, girdi özetini, üç kaynak dosyanın SHA-256 değerini, bütün senaryoları ve deney kimliğini taşır. Olay satırları dakika, olay, kimlik, işlem, hat ve ekip sırasındadır.

## Sonuç hangi varsayımda değişir?

- Yedek başka göreve verilirse veya hazır olmazsa sabah görevi aksar.
- Torna ekibinin vardiyası 60 dakika erken ile 120 dakika geç arasında tarandı. 40–60 dakika erken veya 10–40 dakika geç gelirse örnekte hiçbir görev aksamaz. Diğer dakikalarda bir görev düşer. Bu aralıklar torna bütün gün açıkken, L5 kullanılabilirken ve vardiya sekiz saat kalırken geçerlidir. 30 dakika geç başlamak G3'ün payını 40 dakikadan 10 dakikaya indirir.
- Torna gün boyu kapalıysa vardiya, yetki veya yeni ekip aksamayı azaltmaz. Darboğaz artık ekip değildir.
- Süreler uzarsa, kapanma sonradan öğrenilirse veya ekipler iki işe bölünürse sonuç yeniden hesaplanmalıdır.

Kapanma, geliş ve vardiya saatleri gün başında bilinir. Süreler kesindir. Hatlar arası geçiş sabit süredir ve hat veya ekip kullanmaz. Görevler eşit ağırlıktadır. Gecikmeli kalkış karşılanmış sayılmaz. En çok 8 lokomotif, 8 görev, 10 ekip ve 96 senaryo kabul edilir. Gece yarısını aşan gün, olasılık, maliyet, mevzuat ve emniyet uygunluğu kapsam dışıdır.

Bütün adlar ve saatler kurgudur. Bağlayıcı saha kararı yoktur. T09b, T11b ve T13b açık kalır.
