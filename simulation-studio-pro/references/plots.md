# Grafik kontrol takımı

`plots.bundle()` 17 sabit örnek döndürür. `plots.validate(kimlik, örnek)` etiketi, birimi, sıra ve değerleri yeniden üretilen kaynakla karşılaştırır. Grafik 129 için ana girişte [izinli yatırım girdisi](yenilikler.md) seçilebilir. Diğer 16 grafik sabit kontrol verisiyle çalışır. `plots.validate` yalnız varsayılan örnekler içindir. Tarayıcıdaki kaynak kopyası aktarım tutarsızlığını yakalar. Kasıtlı değişikliklere karşı güvenlik sağlamaz.

`const v = window.mountStudioPlots(element, veri)` çağrısından sonra `v.show("149.9")` görünümü açar. `v.select(2)` üçüncü satırı seçer. İşarete veya kayıt numarasına basın. Kaynak satırına git düğmesi odağı tabloya taşır. Tabloda sayılar Türkçe biçimlenir. Mobilde tablo ve çizim yatay kayar.

## Veriyi okuma

- **129** tek talep yolunda `horizon.plan(horizon.oku())` çıktısını kullanır. Yedi planın bugünkü maliyetini kıyaslayın. Yıllık bütçe ve hizmet sınırlarını `examples/five.json` içindeki `butce` ve `azami_acik` belirler. İşin karşılanmaması ile parasal açığı ayrı izleyin. İhlal olasılığı hesaplanmaz.
- **149.1–3, 6** için kaynak `scripts/plots.py` içindeki ayrık akış, grup ve stok dizileridir. Havuzun iki tarafı 100'er iş. Alan ve açılar alt gruptaki iş sayısını izler. Stokta son çubuk toplamdır.
- **149.8–9** için ömürler kurgusaldır. Weibull örneği sansürsüz sıra olasılığını (i−0,3)/(n+0,4) ile kurar, log dönüşümü sonrası doğrusal uyum kullanır. Çizgi model değerlerini birleştirir. Kaplan–Meier örneği aynı sürelerde üç sağ sansür varsayar. Olayda sağkalım önceki değer × (1−olay/riskte) olur. Sansürde değer korunur. Güven aralığı veya uygunluk testi yoktur.
- **149.10–14, 16–17** için kurgusal puan, süre, gider, talep ve aday noktaları kullanılır. Keman genişliği Gauss çekirdeklerinin toplamına orantılıdır. Ham noktalar kutu ve kemanın altında görünür. Kontrol sınırları örnekten öğrenilmez. Pareto sınırında hiçbir aday her iki ölçütte daha iyi veya eşit olup birinde daha iyi olamaz.
- **149.18–20** coğrafi ağda kurgusal koordinatlar, 3B görünümde 30° yükselişli paralel izdüşüm kullanılır. Renk eşikleri ve birimler grafiğin üstündedir. Özel karşılaştırma öncesinde gösterilen kaynak değerleri ve amacı doğrulayın. Onay yalnız açık görünüm için geçerlidir.

`python -B tests/test_plots.py -v` ile kontrol edin. Tüm örnekler yereldir. Örneklerin dışına genelleme ve saha önerisi yapılamaz.
