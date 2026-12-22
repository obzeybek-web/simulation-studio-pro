# Akış laboratuvarı ve Türkçe komutlar

Python 3.12'de skill klasöründen `python -B -X utf8 scripts/lab.py panel ag.html` çalıştırın. Var olan dosyaya yazılmaz. HTML'yi çevrimdışı açın. Ağ modeli ve grafikler içindedir. Başlangıçtaki görev oynatımının iki 3B sahnesi için `python -B -X utf8 scripts/lab.py dene --ornek ay --cikti yeni-ay` ve `dogrula --kayit yeni-ay` kullanın. Ağda karar değiştirilebilir. 3B rapor geçmişi gösterir.

## Bir müdahaleyi izleme

1. İlk görünümde dakika 24. B hattı seçiliyken **Kaynak ekle** düğmesine basın veya düğmeyi B üzerine bırakın. İşler her iki dakikada bir gelir. A ilk 28 dakika kapalıdır. Başlangıçta B üzerinde tek, A üzerinde iki kaynak vardır.
2. Grafik, aynı talep altındaki bekleyen iş sayısını başlangıçla karşılaştırır. Kesikli çizgi ilk yol, dolgu seçili yoldur. Bir noktaya basarak o dakikaya gidin. Ekranın üstünde o anki giriş, tamamlanma, bekleme ve hazır kapasite gösterilir. Tabloda 90. dakikanın özeti bulunur.
3. B'ye bir kaynak eklemek tamamlanan iş sayısını 33'ten 40'a çıkarır. Sabit A rotasında 28. dakikaya gelindiğinde 14 iş girişte kalır. İki hat birden 10. dakikada 20 dakika durursa 30. dakikada girişte 10 iş olur. Kaynak-dakika oranı, görev karşılama yüzdesini vermez.
4. Önceki zamana dönüp yeni karar verin. O andan daha sonraki müdahaleler eski dalda kalır. Aynı dakika yapılan eylemler giriş sırasını izler. Geri alma ve yineleme dalı değiştirir. İlk dalın ayarları sabit kalır.

## Model

Her işin kendi geliş dakikası, işlem ihtiyacı, konumu ve seçim kuralı vardır. Dakika başında önce müdahaleler, sonra yeni geliş ve rota, ardından hizmet ve çıkış işlenir. Koşu ufku [0,90). İşlem gereği sabit tohumlu doğrusal eşlenik üreteçten 4–8 tam dakika çekilir. Gidiş ve dönüş A için 2 ve 2, B için 4 ve 1 dakikadır. Yol kapasitesi sınırsızdır. Yönlü hat üzerindeki sunucular FIFO hizmeti verir. Rota kuralı açık hatlar arasında yol süresi ve kalan işin kaynak sayısına bölümünün toplamını küçültür. Eşitlikte A seçilir. Bu yerel karar küresel optimumu garanti etmez.

İki bağlantı da kapalıysa iş girişte bekler. Duruş hizmeti duraklatır, yolculuğu kesmez. Görev başlamışsa aynı iş kaldığı yerden sürer. Meşgul bir kaynağın çıkarılması reddedilir. Geliş aralığına müdahale, yeni geliş saatini o andan itibaren kurar. Aynı anda iki yeni iş yaratmaz. Ortalama bekleme, yalnız başlamış işlerde geçen süre eksi yol süresidir. Her adımda giren iş, çıkan, yolda, işlemde ve bekleyen toplamına eşittir. Yoldaki kareler iş sayısını ve yönünü gösterir, fiziksel mesafeyi ölçmez.

Her dakika başında olay listesi, bekleyen işler, kalan iş, kaynaklar, sonraki geliş ve üretecin durumu bellekte saklanır. Dal açılırken o kopya geri yüklenir, aynı andaki işlemler sırayla uygulanır ve kalan dakikalar yeniden hesaplanır. Kayıt dosyasında geçerli dalın müdahale listesi, tohum 143, sürüm, seçilen an ve gösterge düzeni tutulur. Dosya açılırken model sabit başlangıçtan hesaplanır. Anlık bellek kopyası diskte saklanmaz. En çok 32 dal ve dal başına 80 müdahale. Eski dosyayı otomatik dönüştürmeyin.

## İzin ve erişim

- Görünümü özelleştirmek için gösterge kutularını taşıyın veya düzen bölümünden klavyeyle sıralayın. Yalnız etkin dalın o ana kadarki yerel olayları aranır. Birden fazla sözcük, aksansız Türkçe ve tam olay numarası desteklenir. Önceki 0.5.0 dalı da açılır. İkinci ekran düğmesi çevrimdışı eşzamanlı görünüm açar. Pencereyi istediğiniz ekrana taşıyın. Yeni pencere engellenirse ana görünüm kullanılabilir.
- Dosya paylaşımı otomatik yapılmaz. Bir kayıt başka birine verilecekse önce paylaşım iznini kontrol edin. Yerel durum dosyası imzalı değildir. Tanımadığınız kaydı güvenilir karar olarak sunmayın.
- Metin örnekleri “B kaynak ekle”, “A kaynak çıkar”, “A arıza 5”, “geri al”, “yinele”, “oynat” ve “duraklat”. Doğru biçimde olmayan veya olumsuz tüm komutlar reddedilir. Dinleme yalnız açık izin ve cihazda yüklü yerel Türkçe tanıma varsa denenir. İndirme yapılmaz. Metni kullanıcı ayrıca uygular. Seslendirme yerel Türkçe ses gerektirir. Gerçek konuşma ve gürültü başarımı ayrıca ölçülmelidir.
- `yorumla` bir taslaktır. Tek süre, amaç ve olumsuzluk için sınırlı bir Türkçe sözlük kullanır. Serbest metinden izin açmaz. `sor rail "Kaç görev var?"`, `sor ay "Kaç kaynak var?"`, `sor rail "İlk görev ne zaman?"` ve `sor rail "A’yı 12 dakika erkene al ve görevleri karşılaştır"` yalnız yerleşik görev modellerini kullanır. Başka amaçlarda [sözlük](guide.md) ile doğrulanabilen katmanı belirleyin.
- Görev motoru değişmedi. 0.5.1 ana girişi lab.py içinde B için 60 ve C için 600 saniyenin açık veya varsayılan biçimleri aynı kimliğe gider. Eski studio.py doğrudan çağrılırsa bu güvence yoktur. [Türkçe taslak ve uygulama](yenilikler.md). Sayısal JSON ve bazı eski rapor cümleleri noktalı ondalık kullanır.
