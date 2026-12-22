# Simulation Studio Pro

**0.5.1 · P2 sağlamlaştırma sürümü** · Türkçe isteklerle görev, kuyruk ve yatırım senaryolarını yerel olarak karşılaştıran bir agent skill ve Python araç takımı.

[Skill paketini indir](./simulation-studio-pro.zip) · [Kullanım kılavuzu](./BASLA.md) · [Kabul sonuçları](./KABUL.md) · [Skill](./simulation-studio-pro/SKILL.md)

## İlk deneyi açın

[Akış Laboratuvarı](./Akis-Laboratuvari.html) dosyasını indirip tarayıcıda açın. Sunucu ve internet gerekmez. Zamanı 24. dakikaya getirin, **B · Güney** için **Kaynak ekle** seçeneğini kullanın ve 90. dakikaya ilerleyin. Sentetik örnekte tamamlanan iş sayısı 33’ten 40’a çıkar, bekleyen iş sayısı 7’den 0’a iner. Zaman çizelgesinden geriye giderek başka bir seçimi deneyebilirsiniz.

## Türkçe isteği sınayın

ZIP’i açın veya depoyu klonlayın. Aşağıdaki komutları `SKILL.md` ile aynı klasörde, Python 3.12 ile çalıştırın. Depoyu klonladıysanız önce `cd simulation-studio-pro` komutuyla iç klasöre geçin.

```powershell
python -B -X utf8 scripts/lab.py kontrol
python -B -X utf8 scripts/lab.py yorumla "Beklemeyi 1,5 saat azalt, bir ekip ekle ama C’yi başlatma."
python -B -X utf8 scripts/lab.py dene --ornek ay --cikti ocak1
python -B -X utf8 scripts/lab.py dogrula --kayit ocak1
```

İlk komut 66 dosyanın özetini kontrol eder. İkinci komut 90 dakikalık bir hedef, ekip ekleme isteği ve kapsamlı deney yasağı içeren bir taslak üretir. Son iki komut ayrı bir örnek çalıştırır ve sonucunu doğrular. Karşılaştırmayı `ocak1/rapor.html` dosyasından açın. Yeni bir koşu için boş bir çıktı yolu seçin.

## Kararın hangi koşulda değiştiğini görün

Aşağıdaki iki sentetik örnekte yalnızca reel iskonto oranı değişir.

| İskonto | Yatırım yılı | Baz plana göre tasarruf | Kayıtlar |
|---|---:|---:|---|
| %10 | 1 | 2.906,62 TL | [Panel](./Akis-Laboratuvari.html) · [Rapor](./Belgeler/karar.pdf) · [Veriler ve düzenlenebilir belgeler](./Belgeler/) |
| %20 | 2 | 810,35 TL | [Panel](./Analiz-20.html) · [Rapor](./Belgeler-20/karar.pdf) · [Veriler ve düzenlenebilir belgeler](./Belgeler-20/) |

## Kapsam ve bilinen sınırlar

- Örnekler sentetiktir. Gerçek bir işletme kararı için girişleri ve modeli bağımsız olarak doğrulayın.
- Türkçe yorumlama sınırlı kalıpları destekler. Süreleri ayraçsız tam dakika yazın. CSV ve `--kesim` girişinde `1.000` değeri 1 okunabilir. `1 500 dakika` ifadesi incelemeye yönelir ancak taslakta 500 görünebilir.
- İkinci fiziksel cihaz ve farklı tarayıcı motoru (T09b), beş yeni kullanıcı (T11b), gerçek mikrofon ve saha doğrulaması açık.
- Temel komutlar standart Python kütüphanesini kullanır. [Ek bağımlılıkların sürümleri](./simulation-studio-pro/references/lock.json) ve [belge üretimi koşulları](./simulation-studio-pro/references/publish.md) ayrı belirtilmiştir. Testleri `python -B -X utf8 -m unittest discover -s tests -v` ile çalıştırın. Ek paketler eksikse ilgili testler atlanır.
- [391 hedef](./simulation-studio-pro/references/scope.csv) ve [143 P2 bağlantısı](./simulation-studio-pro/references/status.csv) geliştirme kapsamını gösterir. Kabul düzeyleri [test kaydında](./KABUL.md) açıklanmıştır.

## Paket bütünlüğü

`simulation-studio-pro.zip` SHA-256

```text
91b99ac55cb1824be198e900012dbaf42e241316b0f6646dcb0f8b513a9f1d06
```

Depo, doğrulanmış 0.5.1 skill dosyalarını ve ZIP’i aynı baytlarla içerir. Yayın kılavuzlarında önceki sürümlere ait yerel bağlantılar çıkarılmıştır. [Three.js lisans bildirimi](./simulation-studio-pro/assets/LICENSE-three.txt) bu bileşene aittir. Proje geneli için ayrıca lisans belirtilmemiştir.

## English summary

Simulation Studio Pro 0.5.1 combines a Turkish-language agent skill with local Python simulations and offline dashboards. Download the HTML panels to explore synthetic scenarios, or unpack the ZIP and run the commands above with Python 3.12. Use integer minutes without grouping separators. Field, microphone, second-device and new-user validation remain open.
