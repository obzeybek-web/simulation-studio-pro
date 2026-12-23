# Simulation Studio Pro 0.6.6

Kararlı yerel paket. Yalnız sentetik veri, çevrimdışı çalışma. Başlangıç: [BASLA.md](BASLA.md).

## Kapsam

- Beş yıllık filo büyümesinde sipariş takvimi: varsayılan hızlı kip B, kullanıcının açık seçimiyle geniş tarama C, taze geleceklerde ek tekrar ve C'de bağımsız teyit.
- Aynı kayıttan iki 3B sahalı etkileşimli sayfa, yönetici özeti, fizibilite raporu ve düzenlenebilir sunum.
- Önceki sürümlerin bütün komutları ve örnekleri: bakım rotası, aylık risk, kaynak kesintisi, güvenilirlik, tahmin, optimizasyon, grafikler ve laboratuvar.

## 0.6.6-dev'e göre değişen dört ifade

Hesap dosyaları aynıdır. B ve C kayıtlarında yalnız sürüm, kod ve deney kimliği farklıdır, 8.568 ve 17.694 değerin gerisi aynıdır ([karşılaştırma](Kanit/dev-karsilastirma.json)).

| Yer | Önce | Şimdi |
|---|---|---|
| Koşul tablosunda "Başka gelecekler" satırı, öteki satırlar taban seçimiyle kıyaslanırken ([dev](Kanit/ifade-1-dev.png), [yeni](Kanit/ifade-1-yeni.png)) | Neyle kıyaslandığı yazmıyordu | "seçilen planla kıyas" |
| Yarım kayıtta "Ek tekrar yok" ([dev](Kanit/ifade-2-dev.png), [yeni](Kanit/ifade-2-yeni.png)) | Her durumda "süre yetmedi" | "gerek görülmedi", "taban yarım, gerek belirlenmedi" veya "süre veya bellek yetmedi" |
| Taban seçimine ait tutar notları ve fizibilite sütunu ([dev](Kanit/ifade-3-dev.png), [yeni](Kanit/ifade-3-yeni.png)) | "Karar" | "Taban seçimi" |
| Teyidin doğrulamadığı seçimin başlığı ([dev](Kanit/ifade-4-dev.png), [yeni](Kanit/ifade-4-yeni.png)) | Sınanmayan rakibi veya eşitliği söylüyordu | "Teyit seçimi doğrulamadı, karar açık" |

Aynı küçük kayıtlar ve aynı test dosyası (`tests/test_ifade.py`) iki sürümde koştu: 0.6.6-dev'de 6 test kaldı, 0.6.6'da 7 testin tamamı geçti ([önce ve şimdi](Kanit/duzeltmeler.json)).

## Test özeti

| Denetim | Sonuç |
|---|---|
| Birim testleri | 431 test, 426 geçti, 0 kaldı, 5 isteğe bağlı paket (docx, ortools, highspy) olmadığı için atlandı |
| Kayıtların ayrı hesabı, önbelleksiz yeniden üretim, paket, ret ve eski komut eşliği | 36 geçti, 0 kaldı ([ayrıntı](Kanit/testler.json)) |
| Chrome, masaüstü ve telefon | 46 geçti, 0 kaldı, dış istek 0 ([ayrıntı](Kanit/tarayici.json)) |
| PowerPoint'te açılan sunum | 30 sunum, 0 bulgu ([ayrıntı](Kanit/sunum.json)) |

Süre ve bellek 0.6.6-dev adayında ölçüldü, bu sürümde yinelenmedi: B 30 sn ve 407 MiB (12 plan), C 250 sn ve 1043 MiB (50 plan ve teyit). O sırada bilgisayarda başka işler de koşuyordu ([ölçüm](Kanit/olcum-dev.json)).

## Kimlik

- ZIP: 130 dosya, SHA-256 `99d32e3be71a3d4e38f41b26647e21f13b31203a57f53df9b8f1fbd5c92f6837`. Kilit: 129 dosya, `kontrol` komutuyla denetlenir. Kilit yayın imzası değildir.
- B deneyi `d5bc384d540c95bc`, C deneyi `db32440819ee9a2f`. İkisi de `yatirim-dogrula` ile bayt bayt yeniden üretilir.

## Açık kabuller ve riskler

- **T09b, T11b, T13b**, saklı bağımsız **T03 ve T05** ile P3'ün genel saha, uzman ve emniyet kabulü açıktır. Gerçek yatırım için sonuç her zaman GİTME'dir.
- Önceki bir geliştirme koşusunda bir kez görülen nedensiz **çıkış 2** çözülmüş sayılmaz. Olası bir neden giderildi, ama o olayın nedeni olduğu kanıtlanmadı.
- En çok 3 rakip ek tekrara, en çok 7 rakip teyide girer. Sınanmayan rakip adıyla yazılır, ikinci bir ek tekrar yapılmaz.
- Değişim hesabı taban geleceklerindedir. Ek tekrar seçimi değiştirirse yeni seçim için dönüm noktası hesaplanmaz.
- Süre ve bellek sınırı işletim sistemi kotası değildir, başlamış iş bitirilir. Kayıt hangisinin dolduğunu ayırmaz.
