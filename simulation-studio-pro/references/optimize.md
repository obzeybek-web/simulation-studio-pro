# OPT2 · Bir günlük sentetik vardiya deneyi

Paket kökünde `python -B -X utf8 scripts/optimize.py` örneği JSON olarak verir. Kendi sentetik dosyanı `--dosya examples/optimize.json --yerel-izin` ile seç. UTF-8 JSON sınırı 32 KiB. Örnek alanları zorunlu, ek alan kabul edilmez. Her vardiyada talep 1–500, ek yük 0–500 iş. Bütçe 0–10000 TL, servis 1–100 yüzde, iş değeri 1–1000 TL. Deneme 1–1000, süre 0–60000 ms, tohum 0–2147483647. Sayılar tam sayı. `python -B -X utf8 tests/test_optimize.py` ile yeniden dene.

194 numaralı soruyu isteğe bağlı olarak CP-SAT veya HiGHS ile doğrulamak için [ek çözücüler](yenilikler.md) bölümünü kullanın.

## Model

Karar sırasıyla iki vardiyanın personel sayısı (1–3), bakım vardiyası (0 yok, 1 veya 2), yedek stok (0/1), kısa rota (0/1), yatırım (0 yok, 1 otomatik hat, 2 hızlı araç). Başlangıç [1,2,0,0,0,0]. İlk üç kişi hazır, fazlası kişi başı 30 TL. Bakım 15, yedek 10, kısa yol 12, hat 45, araç 55 TL. Tüm giderler ilave ve aynı bütçeden.

İki ayrı 200 dakikalık pencerede bütün işler açılışta gelir. Her vardiyada ilk duruş 22 dk, bakım varsa iki vardiyada da 9 dk ve bakım yapılan vardiyada ayrıca 2 dk. Yedek yoksa her birine 10 dk eklenir. Bunlar varsayım. Bakım kararı gün başında iki vardiyayı da etkiler. İş başına 10 dk, kısa yolda 1, hızlı araçla 2 dk düşer. Her kişi bir kanal, otomatik hat her iki vardiyaya birer kanal ekler. Her kanal açık süreye sığan tam işleri bitirir. Pencere sonunu aşan iş servise sayılmaz. Bekleme ölçümü için sıra pencere sonrasında da kuramsal olarak sürer, vardiyalar arası aktarım yoktur. Sıfırdan başlayan sıra numarasını kanal sayısına böl, aşağı yuvarla, iş süresiyle çarp ve ilk duruşu ekle.

## Kanıt ve sınırlar

`cevaplar` ve Pareto her zaman 324 aday üzerinden hesaplanır. Eşitlikte düşük gider sonra karar dizisi sırası geçerli. `amac_alt` küçültülen amacın kesin değeridir, enbüyüklemede işaret ters çevrilir. Uygunsuzlukta seçim ve optimum boş kalır. Soruların her birinde bütçe geçerli, ek hedefler yalnız belirtilen sorulara uygulanır.

| Anahtar | Kanıt ve sınır |
|---|---|
| 159 | `test_yontemler` ile 194 için 37 TL. En az 25 TL bakım ve stok zorunlu. 37 altındaki tek etkili kombinasyon olan bakım ve stokla 2+1 ekip en fazla 56 iş yapar, 57 gerekir. |
| 160 | Gider ve toplam bekleme azalırken hizmet artar. Bütçeye uyanlar arasında üçlü karşılaştırma. |
| 161 | `kisitli` sonlu alanlarda zorunlu bakım ve yedeği yayar, en ucuz tamamlaması pahalı dalları budar. |
| 162 | `test_surekli` tek aralıkta 2x ve (x−5,5)² için analitik LP ve dışbükey NLP. Genel çözücü kapsam dışı. |
| 163 | Altı tamsayı kararı. `denetle` iki hedefi, kapasiteyi ve bütçeyi ayrı hesaplar. |
| 164 | En iyi adayın tek bileşenli komşularından rastgele seç, tükenince yeniden başlat. |
| 165 | En iyi altı bireyden iki ebeveyn, tek kesimli çaprazlama ve tek mutasyon. Tekrarda rastgele yeni aday. |
| 166 | Kategorik özelliklerde standart normal doğrusal önsel, birim gürültü, ardışık Gauss güncellemesi ve Thompson seçimi. Gerçek amaç her seçili noktada tekrar hesaplanır. |
| 167 | `agac` normal ve ek yüklü dallarda eşit olasılıkla ortalama hizmeti ençoklar. Olasılık varsayımdır. |
| 168 | `saglam` iki dalda da hedefi sağlayan en düşük gideri verir. Örnekte 67 TL. |
| 170 | Vardiya başına 1–3 ayrı kişi. Dinlenme kuralları ve isim bazlı çizelge yok. |
| 171 | Bakım yok veya iki olası pencere. Arıza dağılımı yok. |
| 172 | Ortak tek yedek senaryosu. Tedarik takvimi yok. |
| 173 | `kapasite` iki ayrı tam iş sınırı. |
| 174 | İki sabit güzergâh seçimi. Yol ağı çözümü yok. |
| 175 | `brut_tl` baz üstü hizmet × iş değeri. `net_tl` tüm ek gider sonrası. Aynı gün, sıfır iskonto ve kalıntı. |
| 176 | ROI net / yatırım, yatırım yoksa boş. Örnek 195/45, günlük sentetik oran. |
| 177 | `duyarlilik` Pareto içinden TL + iş-dakika − ağırlık × hizmeti küçültür. Ağırlık 10 ve 30 puan/iş. |
| 178 | `agac` gün başında tek karar, sonra iki talep dalı. Dal görülünce yeniden karar verilmez. |
| 180 | `test_pareto` tüm uygun çiftleri ortalama beklemeyle ayrıca denetler. Eşit vektörler korunur. |
| 191 | 380/400 dk için bakım ve stok yeterli, 25 TL. Servis paydası ayrı, 60 iş. |
| 192 | Diğer kararlar sabit. Kişi eksiltmeden altı kadro denenir. 177 dk ortalamayı en çok 88,5 dk yapmak için 3+2 kişi. |
| 193 | 60 iş. Bütçeye 30 TL eklemenin farkı sıfır. |
| 194 | İki hedef için 2+1, bakım, stok, kısa rota ile 37 TL. 36 TL bütçede çözüm yok. |
| 195 | Sermaye yatırımı olmadan ek personel ve işletme gideriyle doygun kapasite 117 iş/gün. |
| 196 | Pozitif yatırım koşuluyla otomatik hat, net 195 TL. Negatif sonuçta da bu soru yalnız yatırım seçeneklerini sıralar. |
| 197 | Üç kişiyi 2+1 dağıt, ek gider olmadan 36 yerine 48 iş. |

`aramalar` yalnız 194 için ayrı deneyler. İlk dolan deneme veya süre sınırında adım arasında durur. Kesintide 25 TL alt sınır, bulunan uygun aday üst sınırdır. Örnekte 36 denemede sırasıyla 70, 70, 70, 55, 55 TL bulunur. Yalnız kalan uzay tükenince kesinlik bildirilir. Her yöntem için tam tarama, ulaşılamayan hedef ve sıfır süre sınanır. Saha kararı, gerçek fiyat, genellenebilir performans veya süre garantisi çıkarılamaz.
