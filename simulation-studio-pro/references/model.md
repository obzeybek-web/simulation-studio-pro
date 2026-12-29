# Türkçe anlatımdan model

1. `taslak.json` yaz (UTF-8). Bütün anahtarlar zorunlu, fazlası rettir.
2. `model-denetle --dosya taslak.json --yerel-izin`. `duzelt`: hatayı gider, yine koş. `eksik`: soruları kullanıcıya sor. `hazir`: `okuma` cümlelerini soruyla karşılaştır, birim ve dağılım yanlışını yalnız bu gösterir.
3. `model --dosya taslak.json --yerel-izin`.
- `oneri.uyari` ve `oneri.belirsiz`, önerilenden daha iyi olabilecek bir seçenekte koşulların belirsiz kaldığını ve o seçenek numaralarını gösterir. Varsa öneriyle birlikte aktar, belirsiz seçenekleri söyle, öneriyi kesin gibi sunma.
- Hedefi tutan en düşük maliyetli düzeni veya bir girdinin sınırını aramak için [eniyi kılavuzunu](eniyi.md) oku ve `arama-1` taslağı yaz.

```json
{"sema":"taslak-1",
 "soru":"3 numaralı atölyeye saatte 4 araç gelir. Önce yıkama: 1 peron, 10 dakika sürer. Sonra onarım: ortalama yarım saat, şimdi 2 usta var. En az kaç ustayla ortalama bekleme 20 dakikayı aşmaz? 2 ve 3 ustayı kıyasla.",
 "model":{"sema":"model-1",
  "kaynaklar":[{"ad":"Peron", "adet":1, "vardiya":null}, {"ad":"Usta", "adet":2, "vardiya":null}],
  "asamalar":[{"ad":"Yıkama", "kaynaklar":["Peron"], "sinir":null}, {"ad":"Onarım", "kaynaklar":["Usta"], "sinir":null}],
  "turler":[{"ad":"Araç", "gelis":{"dagilim":"ustel", "ortalama":15}, "ilk":null,
  "sure":[{"dagilim":"sabit", "deger":10}, {"dagilim":"ustel", "ortalama":30}], "oncelik":1, "sabir":null}],
  "isler":null, "kural":"sira", "esitlik":"satir", "tasma":true,
  "ufuk":110000, "isinma":10000, "tekrar":30, "tohum":1,
  "karar":{"alan":"adet", "kaynak":"Usta", "secenekler":[2, 3]},
  "olculer":[{"ad":"bekleme_ort", "tur":null, "kaynak":null, "esik":null}],
  "amac":{"yon":"kucult", "olcu":{"ad":"kaynak_adedi", "tur":null, "kaynak":"Usta", "esik":null}},
  "kisitlar":[{"olcu":{"ad":"bekleme_ort", "tur":null, "kaynak":null, "esik":null}, "sinir":"en_cok", "deger":20}]},
 "dayanak":[
  {"alan":"/turler/0/gelis/ortalama", "soz":"saatte 4 araç", "sira":1, "hesap":"60/4"},
  {"alan":"/kaynaklar/0/adet", "soz":"1 peron", "sira":1, "hesap":"1"},
  {"alan":"/turler/0/sure/0/deger", "soz":"10 dakika", "sira":1, "hesap":"10"},
  {"alan":"/turler/0/sure/1/ortalama", "soz":"ortalama yarım saat", "sira":1, "hesap":"0.5*60"},
  {"alan":"/kaynaklar/1/adet", "soz":"2 usta", "sira":1, "hesap":"2"},
  {"alan":"/kisitlar/0/deger", "soz":"20 dakikayı", "sira":1, "hesap":"20"},
  {"alan":"/karar/secenekler/0", "soz":"2 ve 3", "sira":1, "hesap":"2"},
  {"alan":"/karar/secenekler/1", "soz":"2 ve 3", "sira":1, "hesap":"3"}],
 "kullanilmayan":[{"soz":"3 numaralı", "sira":1, "neden":"atölyenin adı"}],
 "varsayim":[{"alan":"/ufuk", "neden":"süre söylenmedi"}],
 "eksik":[]}
```

## Model alanları

Süre ve anlar **dakika**. Söylenmeyen özellik `null`.

| Soruda | Modelde |
|---|---|
| "saatte 6 araç", "günde 40", "(ortalama) 10 dk'da bir" | `gelis` `ustel`, `ortalama` = iki geliş arası: 60/6, 1440/40, 10. Haftada N: 10080/N. Vardiya bunu değiştirmez |
| "tam", "düzenli", "her 10 dk'da bir" | `gelis` `sabit`, `deger` |
| "ortalama 20 dk sürer" · "20 dk sürer" | `ustel` `ortalama` · `sabit` `deger` |
| "15 ile 25 dk arası" · "en az 10, çoğu kez 15, en çok 30" | `duzgun` `alt`, `ust` · `ucgen` `alt`, `tepe`, `ust`. Adıyla söylenirse `erlang` `k`, `ortalama` |
| "ilk araç 15. dakikada" | `ilk` 15, yoksa `null` |
| Aynı işi yapan 3 usta | Tek kaynak, `adet` 3. Vardiyası veya işi ayrı olan ayrı kaynaktır; ikisi de yapabiliyorsa aşamada ikisi de yazılır |
| "önce A, sonra B" | İki aşama, sırayla. `sure` aşama başına bir öğe, uğranmayan aşama `null` |
| Süresi, gelişi veya önceliği ayrı işler | Ayrı `turler`. Ortak süre her türe ayrı yazılır |
| "acil olan önce" | Acil `oncelik` 1, öbürü 2. Söylenmediyse hepsi 1 |
| "kısa iş önce" | `kural` `kisa`, yoksa `sira`. `esitlik` hep `satir` |
| "4 kişilik bekleme yeri" · "bekleme yeri yok" | O aşamada `sinir` 4 · 0 (`hesap` "0"). Yalnız bekleyen sayılır: "işlemdekiler dahil 6 yer, 2 usta" 6-2 |
| "15 dk'dan çok beklemez, gider" · "ortalama 15 dk sabreder" | `sabir` `sabit` · `ustel` |
| "yetişmeyecek iş başlamaz, ertesi güne kalır" | `tasma` false, yoksa true |

**Vardiya.** Dakika 0 ilk açılıştır. "Her gün 08.00–17.00": `{"dongu": 1440, "acik": [[0, 540]]}`, 540 için söz "08.00–17.00", hesap "17*60-8*60". 12.00–13.00 arası kapalıysa `[[0, 240], [300, 540]]`. Yalnız gece 22.00–06.00: `[[0, 480]]`, "(24-22+6)*60". Saatleri ayrı kaynaklar aynı 0'dan sayılır: ilk açılış 08.00 ise 16.00–24.00 `[[480, 960]]`. Hafta içi: `dongu` 10080, beş aralık, ikincisi `[1440, 1980]`: "1440+8*60-8*60" ve "1440+17*60-8*60".

**Saatli iş listesi.** `turler`de `gelis` ve `ilk` `null`. Her iş: `{"ad": "İş 1", "tur": "Araç", "an": 0, "sure": [30], "kaynaklar": null}`. Süre işe özgüyse işte yazılır, türde `[null]`; türün ortak süresiyse türde yazılır, işte `null`. Dakika 0 ilk açılıştır; vardiya yoksa ya da daha erken gelen varsa en erken saat. 0 = 08.00 iken 09.15 için `an` 75: "9*60+15-8*60", söz iki saati de kapsar. `an` 0 da dayanak ister, `hesap` "0". Vardiyada `dongu` `null` olur. Yalnız belli birine verilen işte `kaynaklar` ["Ali"] (tek aşamada).

**Koşu.**

| Durum | `ufuk` | `isinma` | `tekrar` |
|---|---|---|---|
| Süre söylenmemiş | 110000, `varsayim`a yaz | 10000 | 30 |
| "bir günde", "8 saatte" | 1440, 480, dayanakla. Sayısız sözde ("bu hafta": 10080) `varsayim`a yaz | 0 | 200 |
| Saatli iş listesi | `null` | 0 | 200 |

Bütün dağılımlar `sabit` ise `tekrar` **hep 1**'dir. "Günde 40 araç" hızdır, `ufuk` değildir.

**Ölçü** `{"ad", "tur", "kaynak", "esik"}`. Sorulanlar `olculer`e girer.

| Sorulan | `ad` |
|---|---|
| ortalama bekleme · en uzun bekleme | `bekleme_ort` · `bekleme_en_uzun` |
| 20 dk'dan çok bekleyenlerin payı | `asan_pay`, `esik` 20 |
| gelişten çıkışa süre · kaç iş biter | `sistem_ort` · `biten` |
| geri çevrilen · vazgeçip giden payı | `red_pay` · `terk_pay` |
| kuyrukta ortalama kaç iş | `kuyruk_ort` |
| ustanın doluluğu · kaç usta | `doluluk` · `kaynak_adedi`, ikisinde `kaynak` dolu |
| bütün işler ne zaman biter | `son_bitis` |

`tur`: tek tür varsa ya da bütün işler soruluyorsa `null`; "acil araç ne kadar bekler" ise "Acil"; ayrı ayrı soruluyorsa tür başına bir ölçü. `doluluk`, `kaynak_adedi`, `son_bitis`te hep `null`. `esik` yalnız `asan_pay`da.

**Karar.** Kıyas yoksa `karar` ve `amac` `null`. `adet` bugünkü sayı, söylenmediyse ilk seçenektir. "2 usta var, bir usta daha alsak": `[2, 3]`, 3 için hesap "2+1". Kural kıyası: `{"alan": "kural", "kaynak": null, "secenekler": ["sira", "kisa"]}`. "Kaç usta gerekir?" ve bugünkü sayı belli: seçenekler o sayıdan başlar, söylenmeyenler `varsayim`a yazılır. Bugünkü sayı da aday da yoksa eksik `kaynak_adedi`.
**Amaç.** "Hangisi daha iyi, bekleme ne olur": `kucult` `bekleme_ort`. "En az kaç usta yeter": `kucult` `kaynak_adedi`, bu ölçü yalnız `amac`ta yeter. "En çok iş": `buyult` `biten`.
**Kısıt** (en çok 3, `en_cok` ya da `en_az`). "Kimse 30 dk'dan çok beklemesin": `bekleme_en_uzun`. "20 dk'yı aşanlar yüzde 5'i geçmesin": `asan_pay`, `esik` 20, `deger` 0.05, hesap "5/100".

## Dayanak

Modeldeki **her sayı** dayanak ister. İstemeyenler: `oncelik`, `tekrar`, `tohum`, `isinma`, vardiya başlangıcı 0, `dongu` 1440 ve 10080.

- `alan`: sıralar 0'dan, `/kaynaklar/0/vardiya/acik/0/1` gibi. Her alan bir kez; aynı söz birden çok alana dayanak olabilir. `esik` hem ölçüde hem kısıtta varsa ikisi de bağlanır.
- `soz`: sorudan harfi harfine kısa parça. `sira`: sözün kaçıncı geçişi.
- `hesap`: yalnız sayı, `+ - * /`, ayraç; ondalık nokta. Sayılar sözde geçer; 1, 7, 12, 24, 60, 100, 1000, 1440, 10080 serbesttir ama sözden de en az bir sayı kullanılır. "yarım saat" 0.5*60 · "bir buçuk saat" 1.5*60 · "çeyrek saat" 0.25*60 · "90 saniye" 90/60 · "3 saat 20 dk" 3*60+20 · "2 gün" 2*1440 · "saatte bir" 60/1.
- Bölüm tam çıkmazsa modele en az 11 basamak yaz: saatte 7 için 8.5714285714.
- Sorudaki sayıların **her geçişi** bir sözün içindedir. Modele girmeyen (ad, tarih, ücret, "iki tür", "iki aşama") `kullanilmayan`a yazılır. `bir` ve `tek` aranmaz. `1.250` 1250'dir.
- `varsayim` yalnız `/ufuk` ve `/karar/secenekler/N` içindir.

## Eksik

Geliş, bir süre veya kaynak adedi yoksa sayı uydurma. Eksiklerin hepsini yaz, sorudaki sayıları `kullanilmayan`a **yazma**:

```json
{"sema": "taslak-1", "soru": "Saatte 6 araç geliyor, 2 usta var. Ne kadar beklenir?", "model": null,
 "dayanak": [], "kullanilmayan": [], "varsayim": [],
 "eksik": [{"kod": "sure", "soru": "Bir onarım ne kadar sürüyor?"}]}
```

Kodlar: `gelis`, `sure`, `kaynak_adedi`; sözü edilip değeri verilmeyen için `vardiya`, `ufuk`, `sinir`, `sabir`, `oncelik`, `karar`, `amac`. Bunların hiç sözü edilmemişse kod **yazma**. Arıza, maliyet, toplu geliş, saate göre değişen geliş hızı, bir işe iki ayrı kaynağın birlikte gerekmesi, başlamış işin kesilmesi anlatılamaz: `diger`.

## Hata kodları

`SEMA` biçim · `MODEL` model kuralı · `SAYI-KAYIP` sorudaki `yer`inci sayı hiçbir sözde yok · `SOZ-YOK` söz soruda aynen yok veya `sira` yanlış · `HESAP` sonuç alana eşit değil, sayı sözde yok ya da alan iki kez bağlı (`dayanak` 0'dan sayılır) · `DAYANAK-YOK` modeldeki sayı bağlanmamış · `VARSAYIM` o alan varsayılamaz.

## Gizlilik

Yapay zekâ, sorunuza yazdığınız bir kimlik, IBAN veya telefon numarasını bilerek parçalayıp sayı alanlarına yazarsa parçalar sonuçta görünebilir; soruya numara yazmayın.
