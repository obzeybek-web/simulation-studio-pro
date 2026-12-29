# Hedefi tutan düzeni bul

## Ne zaman `model`, ne zaman `eniyi`

- "İki ustayla ne kadar bekleriz?" veya "Üçüncü usta ne kazandırır?" için [model](model.md) kullan.
- "Bekleme ortalama 8 dakikayı aşmasın. Kaç usta ve kaç peronla maliyet en düşük olur?" için `eniyi` kullan.
- "Bu ekiple hedefi tutturmak için gelişler arasında en az kaç dakika olmalı?" için `eniyi` komutunun `geri` kipini kullan.
- Kullanıcı maliyete göre seçim istiyorsa **eksik maliyeti sor, uydurma.** Birim fiyatları aynı dönem ve para birimine getir. Ücretsiz olduğu söylenmeyen bir seçeneğe sıfır yazma.

## Taslak

`examples/eniyi.json` tam bir örnektir. `taslak.json` dosyasını UTF-8 yaz. [Model kılavuzundaki](model.md) taslağın `sema` değeri `arama-1` olur ve üst düzeye `arama` eklenir. Bütün anahtarlar zorunludur.

`model` yine `model-1` biçimindedir. `karar` ve `amac` `null`, `kisitlar` `[]` olmalıdır. `olculer` 1–8 ölçü içerir. Kararları ve hedefleri `arama` içine yaz.

| `arama` alanı | Anlamı |
|---|---|
| `mod` | Maliyet için `en_ucuz`, bir değerin sınırını aramak için `geri` |
| `para` | `TL`, `EUR`, `USD` veya `puan`. Kullanıcı para birimi söylemediyse ve bütün maliyetler sıfırsa `TL` yaz. |
| `kararlar` | 1–4 karar. Bütün birleşimler denenir. |
| `sabit_maliyet` | Her plana bir kez eklenen gider |
| `hedefler` | 1–3 hedef. Hepsi birlikte sağlanmalı. |
| `yon` | Maliyet aramasında `null`, geri aramada `en_kucuk` veya `en_buyuk` |
| `pareto` | `null` veya `yon` ve `olcu`. Yön `kucult` veya `buyult`. |
| `duyarlilik` | En çok 4 ayrı yol. İstenmiyorsa `[]`. |
| `bilgi` | Tam bilginin değeri için `yol`, `degerler`, `olasilik`, `ceza`. İstenmiyorsa `null`. |

**Karar örnekleri**

- Adet için `{"tur":"adet","kaynak":"Usta","alt":2,"ust":4,"maliyet":900}`. Sınırlar dahil, adetler 1–1000 arasında tam sayıdır.
- Kural için `{"tur":"kural","maliyet":{"sira":0,"kisa":300}}`. En çok bir kural kararı yazılır.
- Sayı için `{"tur":"sayi","yol":"/turler/0/gelis/ortalama","alt":8,"ust":20,"adim":0.5,"maliyet":0}`. Pozitif adımla alt sınırdan başlanır, üst sınır aşılmaz.
- Aynı kaynak veya yolu iki kararda kullanma. Toplam maliyet sabit gider, adet veya değer başına giderler ve seçilen kuralın giderinin toplamıdır. Maliyetler ve ceza 0–1.000.000.000 arasındadır.
- Sayı kararı modelde bulunan bir `gelis`, `sure` veya `sabir` dağılımının `deger` ya da `ortalama` alanını değiştirebilir. Örneğin `/turler/0/sure/1/ortalama`. `/asamalar/0/sinir` için alt sınır ve adım tam sayıdır.

**Hedef örneği**

`{"olcu":{"ad":"bekleme_ort","tur":null,"kaynak":null,"esik":null},"sinir":"en_cok","deger":8}` ortalama beklemeyi 8 dakikayla sınırlar. Alt sınır istenirse `en_az` kullan. Ölçülerin anlamları [model kılavuzundadır](model.md).

## Dayanak ve eksik bilgi

- `soru` kullanıcının sözüdür. Her sayıyı `dayanak` ile bağla veya kullanılmama nedenini `kullanilmayan` içine yaz.
- Örnek bağ `{"alan":"/arama/kararlar/0/maliyet","soz":"usta başına 900 TL","sira":1,"hesap":"900"}`.
- `soz` sorudaki metnin aynısıdır. `sira` o sözün kaçıncı geçişi olduğunu 1'den başlayarak gösterir. Aynı söz birden çok alanı destekleyebilir. Her alanı yalnız bir kez bağla.
- Model yolları `/model` öneki almaz. Arama yolları `/arama` ile başlar. Liste indisleri 0'dan başlar.
- `hesap` için sayı, dört işlem ve parantez kullan. **Arama sayılarında hesap kesin kesirle yapılır.** Sonuçla alanın sayısal değeri aynı olmalıdır. Yakın değere yuvarlama kabul edilmez.
- Aramada yalnız sıfır değerli maliyetler ve sıfır sabit maliyet dayanaksız kalabilir.
- Söylenmeyen `ufuk`, kararın `alt`, `ust`, `adim` alanları ve duyarlılık yüzdesi gerekçesiyle `varsayim` içine yazılabilir. Kararın modeldeki başlangıç değeri de alt sınıra eşitse varsayılabilir.
- Maliyet, hedef, bilgi değerleri, olasılıklar ve ceza varsayılmaz. Eksikse sor. `eksik` doluyken `model` ve `arama` `null`, `dayanak` ve `varsayim` boş listedir. Eksik için `amac` veya `diger` kodunu kullan.
- Varsayılan arama sayıları, `isinma` ve varsayılan `ufuk` en çok altı anlamlı basamak taşımalıdır. Soruda kişisel numara kullanma.

## Geri arama

`mod` değerini `geri` yap. Tek bir `sayi` kararı yaz. Kararın `maliyet` alanı ve `sabit_maliyet` sıfır, `pareto` ve `bilgi` `null` olmalıdır.

Örneğin 8 ile 20 dakika arasında yarım dakika adımlarla geliş aralığı aranıyorsa yukarıdaki sayı kararını kullan. `yon` değeri `en_kucuk` ise hedefi tutan en küçük aralık aranır. `en_buyuk` ters yönde arar. Adımlar arasındaki değerler için hüküm verme.

## Çalıştırma

1. `eniyi-denetle --dosya taslak.json --yerel-izin` çalıştır. Hesap yapmaz. Okunabilen JSON'da çıkış kodu 0 olsa bile `durum` alanına bak.
2. `duzelt` ise hata yollarını düzelt ve yeniden denetle. `eksik` ise gereken bilgiyi sor. `hazir` ise `okuma` cümlelerini soruyla karşılaştır. Özellikle birim, dağılım, maliyet dönemi ve hedef yönünü kontrol et.
3. `eniyi --dosya taslak.json --yerel-izin --cikti sonuc1` çalıştır. Hazır örnek için `eniyi --ornek` kullan. Onay penceresini kullanıcı yanıtlar.
4. Paylaşım kipinde `eniyi.html` ve `eniyi.json` yazılır. Çevrimdışı sayfa bütün planları, JSON en çok 20 planı gösterir. Adlar takmadır.
5. Sonuç sohbette istenmiyorsa `--yalniz-yerel` ekle. `eniyi.yerel.html`, `rapor.yerel.html` ve `sonuc.yerel.json` yazılır. Ekranda yalnız `bitti` görünür. **Yerel dosyaları yalnız kullanıcı açar.**

## Sonucu anlatma

`sonuc.durum` değerini ve varsa planı, maliyeti, denenmiş plan sayısını, açık kalan seçenekleri ve eşit maliyetli diğer uygun planları birlikte aktar.

| `durum` | Kullanıcıya söylenecek |
|---|---|
| `kanitli` | Bu modelde hedefi tutan en ucuz plan bulundu. Bütün seçenekler hesaplandı. |
| `denemeyle` | Denemelerde hedefi tutan en ucuz plan bulundu. Yaklaşık yüzde 95 güven düzeyini ve istatistiksel belirsizliği belirt. |
| `aday` | Bu planın hedefi tuttuğu görüldü. Daha düşük maliyetli `acik` planda karar verilemedi. |
| `yok_kanitli` | İncelenen planların tamamı hesaplandı. Hiçbiri hedefi tutmuyor. |
| `yok_denemeyle` | Denemelerde hiçbir plan hedefi tutmadı. Yaklaşık yüzde 95 güven düzeyini belirt. |
| `belirsiz` | Hedefi tuttuğu gösterilen plan yok. `acik` planda sonuç belirsiz. Öneri verme. |

Geri aramada maliyet söyleme. Seçilen yönü ve denenen değerleri anlat. `aday` durumunda daha iyi olabilecek değerlerin açık kaldığını söyle.

## Tekrar, aralık ve yük

- Bütün planlar denenir. Kaynak artınca beklemenin mutlaka azalacağı varsayılmaz. En çok **500 plan** kabul edilir.
- Belirli modelde plan başına tek koşu yapılır. Rastgele modelde başlangıç tekrar sayısı `R` 30–250 arasındadır. Aynı tekrar numarasındaki planlar aynı rastgele sayıları kullanır.
- Rastgele modelde yaklaşık yüzde 95 güven için plan, hedef ve üç değerlendirme aşaması birlikte hesaba katılır. Değişken sonuçlarda Student t aralığı kullanılır. Tekrarlar aynı sonucu verirse özel sınırlar uygulanır, üst sınır hesaplanamayabilir.
- Aralığın tamamı hedefi tutuyorsa `saglar`, tamamı dışarıdaysa `saglamaz`, aksi halde `belirsiz` çıkar. Eşitlik hedefi tutar. Eksik ölçü belirsiz kalır. Kaynak adedi kesin değerlendirilir.
- Daha iyi sonuç verebilecek belirsiz planların tekrarları önce `2R`, sonra `4R` düzeyine tamamlanabilir. Ek koşuların toplam bütçesi her aramada 6.000.000 beklenen hizmettir.
- İlk yük, planların beklenen hizmetlerinin tekrar sayısıyla çarpımından oluşur. Model girdisini değiştiren her duyarlılık için iki yön, bilgi için her olası değer ayrıca sayılır. Bir işin işlem gördüğü her aşama ayrı hizmettir.
- **3.000.000 beklenen hizmet aşılırsa** hesap başlamaz. Arama aralığını, süreyi veya tekrarı azalt. `eniyi-denetle` yük sınırını sınamaz.

## Pareto, duyarlılık ve bilginin değeri

- Pareto sınırı maliyetle seçilen ölçüyü birlikte gösterir. `pareto_ort` ilk `R` tekrarın, `hedefler[].ort` ise `tekrar` sayısı kadar tekrarın ortalamasıdır. Hedefi tutmayan planlar da grafiğe girebilir. Grafikte önerilen veya aday plan varsa noktası halkayla işaretlenir. Rastgele modelde "ortalamalara göre" de.
- Duyarlılık örneği `{"yol":"/arama/kararlar/0/maliyet","yuzde":20}`. Yüzde 1–50 arasında tam sayıdır. Her girdiyi ayrı ayrı azaltıp artırarak arama yenilenir. Öneri ve kesinliğin değişip değişmediğini söyle. Her satırın güveni ayrıdır.
- Duyarlılıkta süre, geliş aralığı, sabır, maliyet veya hedef değeri değişebilir. Bilgi yalnız süre, geliş aralığı veya sabır içindir. İkisinde de karar yolu ve bekleme yeri sınırı kullanılamaz.
- Bilgi için 2–5 farklı `degerler` yaz. `olasilik` aynı uzunlukta, pozitif ve toplamı 1 olan listedir. Eşit olasılık açıkça belirtilmişse `null` kullan. `ceza` içinde `olcu` ve `birim` bulunur.
- Bilginin değeri, bütün durumlara tek plan seçmekle durumu önceden bilerek plan seçmek arasındaki beklenen tasarruftur. Bu hesapta hedefler uygulanmaz. Plan maliyetine ölçü başına ceza eklenir.
- "Geliş aralığı önceden bilinse beklenen toplam maliyet yaklaşık X TL azalır" diye anlat; değer 0 ise azalma görülmediğini söyle. Aralık varsa uçlarını belirsizlik olarak belirt, üst ucunu ödeme sınırı gibi aktarma. Üst sınır hesaplanamadıysa bunu belirt. Değer yoksa tahmin uydurma.

## Sınırlar

Sonuç yalnız onaylanan model ve denenen seçenekler için geçerlidir. Denenmeyen bir seçenek daha iyi olabilir. Seyrek ve uzun işler rastgele modelin sonucunu değiştirebilir. Duyarlılık birlikte değişimi, tam bilgi hesabı kısmi ölçümün değerini göstermez. Sonuç saha ölçümünün ve işletme onayının yerine geçmez.
