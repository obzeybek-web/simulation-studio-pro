# Canlı deney

Sözle anlatılan modeli tek dosya 3B tarayıcı sayfasına çevirir; kullanıcı istediği dakikada hat kapatıp ekip ekleyerek etkiyi anında görür.

## Ne zaman `canli`, ne zaman `model`

- İkisi de `references/model.md` kurallarıyla yazılan aynı `taslak.json` (`taslak-1` / `model-1`) dosyasını kullanır.
- Yalnız sayısal sonuç, tablo veya sabit kıyas yetiyorsa ya da sahne çok büyükse (`CANLI · Sahne çok büyük. Ufku kısaltın.`) `model` kullan.
- Kullanıcı akışı 3B sahnede izlemek, iki seçeneği yan yana görmek veya dakikayı seçip hat kapatma / ekip ekleme denemek istiyorsa `canli` kullan.
- `canli` yalnız `model-1` içindir; `atolye` ay modeli için kullanılmaz.

## Çalıştırma

1. `references/model.md` kurallarına göre `taslak.json` yaz (UTF-8).
2. `model-denetle --dosya taslak.json --yerel-izin` çalıştır. `duzelt` veya `eksik` ise `model.md`deki gibi tamamla; `hazir` ise `okuma` cümlelerini soruyla karşılaştır.
3. `canli --dosya taslak.json --yerel-izin` çalıştır (`--cikti KLASÖR` yoksa yerel klasöre yazar; sonuç sohbette istenmiyorsa `--yalniz-yerel`; hazır örnek: `canli --ornek`).

Seçenekler, yük sınırı ve onay penceresi `model` komutununkidir. Onay penceresi şu satırı ekler: **Paylaşılabilir canlı sayfa yazılacak. Sayfa modelin sayılarını taşır, adları taşımaz.** Pencere açılınca kullanıcıya bildir; yanıtı sen seçme.

## Çıktılar, gizlilik ve yasaklar

- Paylaşım kipinde `canli.html` (takma adlı, tek dosya, internetsiz açılır) ve `model.json` yazılır; ekrandaki JSON (`model-sonuc-1`) ek olarak `sayfa` ve `gelecek` (`G`) alanlarını verir.
- Yerel kipte `canli.yerel.html` (gerçek adlı) ve yerel kayıt dosyaları yazılır.
- **Yapay zekâ `canli.yerel.html` dosyasını açmaz, okumaz, yazdırmaz ve özetlemez.** Gerçek adları taşıyan bu dosyayı yalnız kullanıcı tarayıcısında açar.
- **Sayfa modelin sayılarını taşır, adları taşımaz:** Paylaşılan `canli.html` gerçek adları takma ada çevirir; `soru`, `soz` ve `neden` girmez. Tarayıcıda yeniden hesap için model sayıları ve gelecek çekimleri sayfadadır. Gizlenmesi gereken değer ya da `isinma` / varsayım `ufuk` alanında altıdan çok anlamlı basamak saptanırsa sayfa yazılmaz (çıkış 2). Soruya kimlik, IBAN veya telefon yazılmamasını hatırlat.

## Kullanıcıya ne söylenir

Komut bitince açılacak dosyayı bildir ve şu yönlendirmeyi ver: **Sayfayı açın, dakikayı seçin, Kapat ya da Ekle ile deneyin.**

- Solda müdahalesiz, sağda müdahaleli sahne aynı saatte yan yana çalışır. Karar varsa önerilen seçenek sağda, en yakın uygun rakip (yoksa öteki kıyas seçeneği) solda açılır; müdahale yalnız sağa uygulanır.
- Zaman çubuğundan dakika seçilir; kaynağa sahnede tıklayarak veya listeden seçerek en çok 8 müdahale eklenir (`Geri al` son ekleneni kaldırır).

## Müdahale kuralları

- **Kapat:** Kaynağın tamamını kapatır, Adet kutusu boş ve pasif kalır. Seçilen dakikadan itibaren verilen süre boyunca (boşsa sonuna kadar) kaynağın hiçbir biriminde (eklenenler dahil) yeni iş başlamaz; başlamış iş biter. Kapanış önceden bilinmez (`tasma` kapalıyken yetişme yine vardiya sonuna göredir). Süre bitince bekleyen işler atanır.
- **Ekle:** Seçilen dakikada kaynağa 1–20 ek birim katılır ve atama tetiklenir. Süre bitince boştakiler ayrılır; çalışan ek birim işini bitirince ayrılır, yeni iş almaz. Vardiya kaynağınkidir.
- `doluluk` paydası açık süredeki gerçek kapasiteyi (eklenenler dahil, kapalı aralıklar hariç) kullanır; `kaynak_adedi` seçenekteki adettir.

## Sonuç, az gelecek uyarısı ve kendi denetimi

- **Az gelecek uyarısı:** Sayfa en çok 100 gelecek (`G`) gömer. `G < 20` ise sonuçta *"Gelecek sayısı az, yön güvenilir değil."* yazar. `gelecek` 20'den küçükse kullanıcıya da bunu açıkça söyle; yönü kesin kanıt gibi sunma.
- **Belirsiz seçenek uyarısı:** `oneri.uyari` ve `oneri.belirsiz`, önerilenden daha iyi olabilecek bir seçenekte koşulların belirsiz kaldığını ve o seçenek numaralarını gösterir; sayfada başlığın altında görünür. Varsa öneriyle birlikte aktar, belirsiz seçenekleri söyle, öneriyi kesin gibi sunma.
- Başlık kesin fark, belirsiz fark, uygun seçenek olmaması, belirsizlik, amaç verilmemesi ve karar olmaması durumlarını ayırır; öneri yoksa öneri uydurma. Amaç `kaynak_adedi` veya `doluluk` ise müdahale kıyası ayrı kıyas ölçüsüyle yapılır.
- **Kendi denetimi:** Sayfa açılışta gömülü gelecekleri koşup tabanla doğrular. Uyuşmazlık, bozuk veri veya bozuk 3B modelde *"Sayfa kendi denetiminden geçmedi. Sonuç gösterilmiyor."* uyarısı çıkar, kontroller kapanır; bu sonuca güvenilmez.
- 3B sahnedeki biçimler adlardan değil sıradan seçilir; çizimdeki biçim gerçek varlık türünün kanıtı değildir.
- Modeller, motor ve çizici bu paketin özgün üretimidir (`scripts/blender_modeller.py`, `scripts/paket_3b.py`); dışarıdan model yoktur.
- `/ufuk` varsayımsa ve `isinma`: ondalık yazımı on haneye ulaşan sayı (100.000.000 ve üstü) reddedilir, çünkü çıktıda telefon numarasına benzer.
