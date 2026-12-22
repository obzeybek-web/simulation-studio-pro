# Simulation Studio Pro 0.5.1

**P2 sağlamlaştırma sürümü** · 22 Aralık 2026 · [Kanıt ve açık kayıtlar](KABUL.md) · [Ana skill](simulation-studio-pro/SKILL.md) · [Taşınabilir paket](simulation-studio-pro.zip)

## Önce bir değişikliği izleyin

1. [Akış Laboratuvarı](Akis-Laboratuvari.html) dosyasını çift tıklayarak açın. İnternet gerekmez. 24. dakikada **B · Güney** için **Kaynak ekle** düğmesine basın.
2. Zamanı 90. dakikaya taşıyın. Aynı 45 girişte tamamlanan işler 33'ten 40'a, kuyruk 7'den 0'a değişir. Beş iş hâlâ sistemdedir. Ortalama bekleme yalnız hizmete başlayanları kapsar.
3. Geçmişe dönüp iki hattı durdurun. Yeni bir dal açılır. Geri alın veya dalı kaydedip yeniden yükleyin. Önceki 0.5.0 dal dosyaları da açılır. Kayıt yalnız seçili dalın yeniden oynatma bilgisini taşır.
4. İki eşzamanlı 3B görev sahnesini açmak için aşağıdaki komutlarla ocak örneğini üretin. Araç gecikse de uygun ikame görevi karşılıyorsa hizmet açığı oluşmaz. ZIP'ten bu raporu yeniden üretme komutları aşağıdadır.

## Neyi değiştirdiğinizde karar değişir?

**Analizler** sekmesinde yatırım grafiğini açın. İki deneyde değişen tek veri yıllık reel iskonto oranıdır. Her satırın belgeleri kendi sonuç kaydına bağlıdır.

| Deney | Seçim | Baz plana göre bugünkü maliyet tasarrufu | Aynı kararın belgeleri |
|---|---|---:|---|
| [%10 paneli](Akis-Laboratuvari.html) | 1. yıl yatırımı | 2.906,62 TL | [PDF](Belgeler/karar.pdf) · [Word](Belgeler/karar.docx) · [Excel](Belgeler/karar.xlsx) · [Sunum](Belgeler/karar.pptx) · [Kayıt](Belgeler/sonuc.json) |
| [%20 paneli](Analiz-20.html) | 2. yıl yatırımı | 810,35 TL | [PDF](Belgeler-20/karar.pdf) · [Word](Belgeler-20/karar.docx) · [Excel](Belgeler-20/karar.xlsx) · [Sunum](Belgeler-20/karar.pptx) · [Kayıt](Belgeler-20/sonuc.json) |

İkinci deneyde üçüncü yıl yatırımı sıradaki seçenektir. 2027 TL ile verilen tutarlar sentetiktir. Gerçek tesis kararı çıkarmayın. Ağ ve diğer 16 grafik kendi örneklerini kullanır. Excel B3 hücresini düzenlemek diğer dosyaları yenilemez. Birlikte değişmeleri için girdiyi düzenleyip paneli ve belgeleri yeniden üretin.

## Türkçe yorumlama

ZIP'i yeni bir klasöre açın. PowerShell'i içteki `simulation-studio-pro` klasöründe başlatın. Çekirdek için Python 3.12 yeterlidir. Komutları tek giriş olan `lab.py` üzerinden çalıştırın. `$simulation-studio-pro` adı skill’i yükleyen istemcide geçerlidir. Kalıcı kurulum yapılmadı.

```powershell
python -B -X utf8 scripts/lab.py kontrol
python -B -X utf8 scripts/lab.py yorumla "Beklemeyi 1,5 saat azalt, bir ekip ekle ama C’yi başlatma."
python -B -X utf8 scripts/lab.py yorumla "Beklemeyi yarıya indir, ekip ekleme"
python -B -X utf8 scripts/lab.py butce --ornek rail --amac "B’Yİ 12 DAKİKA ERKENE AL VE GÖREVLERİ KARŞILAŞTIR"
python -B -X utf8 scripts/lab.py kiyas --dosya examples/enerji.json --yerel-izin
python -B -X utf8 scripts/lab.py dene --ornek ay --cikti ocak1
python -B -X utf8 scripts/lab.py dogrula --kayit ocak1
```

İlk yorumda beklemeyi 90 dakika azaltmak hedeflenir, bir ekip istenir ve C yasaklanır. İkinci yorumda kaynak ekleme yasaktır. Yorumlama yetki vermez. Çelişkili komutlar inceleme gerektirir. B varsayılandır. C için açık onay zorunludur. Doğrulamadan sonra `ocak1/rapor.html` açılabilir.

**Süreleri açık yazın.** `1.000 dakika` incelemeye gider. Bin dakika için `1000 dakika`, bir dakika için `1 dakika` yazın. `1,5 saat` 90 dakikadır. Yapılandırılmış dosyalarda süreleri binlik ayraçsız tam dakika olarak girin.

## Kendi deneyinizi hazırlarken

- [İzinli sektör karşılaştırması, yerel panel ve çözücüler](simulation-studio-pro/references/yenilikler.md) · [20 alanın veri sözlüğü](simulation-studio-pro/references/sectors.md)
- [Belge üretimi](simulation-studio-pro/references/publish.md) · [Tahmin](simulation-studio-pro/references/forecast.md) · [Optimizasyon](simulation-studio-pro/references/optimize.md)
- [P2 izlenebilirliği](simulation-studio-pro/references/status.csv) · [391 özgün hedef](simulation-studio-pro/references/scope.csv)
- Karar dosyaları verileri içerebilir. İzin olmadan paylaşmayın. Yeni bir ad kullanın. Bu depo 0.5.1 sürümünü içerir. Önceki sürümde “bekleme” yanlışlıkla ekip ekleme yasağı sayılabiliyordu.

## English summary

Version 0.5.1 separates a request to add a team from a prohibition, checks conflicts before execution and compares paired synthetic inputs in 20 domains. The two investment examples use different discount rates. The offline dashboards and editable documents remain bound to their respective inputs.
