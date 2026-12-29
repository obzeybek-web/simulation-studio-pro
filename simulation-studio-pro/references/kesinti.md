# Bir kaynak geçici olarak kapanırsa

0.6.2-dev ile eklenen, 0.12.3-dev paketinde değişmeyen yerel ve sentetik P3 deneyi. Her işin farklı rotadan geçtiği gün için [rota deneyini](rota.md) kullanın. Python 3.12 ile bu paketin skill dizininde çalıştırın.

```powershell
python -B -X utf8 scripts/lab.py kontrol
python -B -X utf8 scripts/lab.py kaynak kesinti1
python -B -X utf8 scripts/lab.py kaynak-dogrula kesinti1
```

Yeni klasör için kullanılmamış bir ad seçin. Yalnız paket içindeki [örnek saha](../examples/site.json) ve [sentetik geçmiş](../examples/archive.json) okunur. Dış dosya ve gerçek saha bağlantısı yoktur. Doğrulama, kayıt ve ekranı yeniden üretip iki dosyayı bayt bayt karşılaştırır. Doğrulama başarısızsa sonucu kullanmayın. Tek başına `kesinti.html` çevrimdışı izlenebilir. Yeniden doğrulama için iki dosyayı orijinal klasörde saklayın.

## Karşılaştırma

Y, yatırım ve ekip aktarımı yapılmayan düzeni gösterir. D13'te ekip aktarımı yapılır ve ilk ve üçüncü yıllarda ek hatlar sipariş edilir. D12'de ikinci sipariş bir yıl öne gelir. Yıl denetimi seçilen planın o yılki hizmet sınırına bakar. Alt şerit ise 22 takvimi beş yılın her birindeki hizmet ve yatırım bütçesi koşullarıyla sayar.

Her işin 15 adımın tamamından geçtiği örnekte tavan, o gün en az iş yapabilen kaynağın kapasitesidir. Kapasite birimi iş/gündür. Seçtiğiniz kaynaktaki kayıp, seçtiğiniz yılın ilk gününden başlar. Tam kapamada kaynak sıfırlanır. Bu, bütün araçların ya da gerçek bir atölyenin mutlaka duracağı anlamına gelmez. Örnek bütün işlerin aynı rotasını varsayıyor.

Ortak kesinti açıksa her yıl ilk 10 gün sistem tavanından bir iş daha çıkarılır. Kapasite sıfırın altına inmez. Ortak kesinti tek başına temel hesaba dahildir. Ek açık, seçili kaynağın kaybıyla oluşan yıllık açık farkıdır. Kesinti günü sıfırsa hiçbir değişiklik yapılmaz. En uzun süre göstergesi seçili kayıp uygulanırsa yıllık 12 iş sınırı içinde kalacak en büyük gün sayısını verir. Başlangıçta uygunsuz yılda kayıtta -1 bulunur.

## Kayıt biçimi ve sınırlar

`kesinti.json` içindeki `kaynak_deney` beş yıllık saha deneyinin kimliğidir. `matris` 22 plan için yıllık kaynak envanterini, günlük ihtiyaçları, bütçe kontrolünü ve ilk açıkları içerir. `egri` sırasıyla plan, yıl dizini, kaynak, kayıp dizini ve ortak kesinti seçimiyle okunur. Kayıp seçenekleri 0, 1, 2, 3, 4 ve tam kapamadır. Her üçlü ortak günlerdeki günlük ek açığı, diğer günlerdeki günlük ek açığı ve en uzun süreyi taşır. Ortak kesinti kapalıyken yalnız ikinci katsayı kullanılır. Günlük farklar toplanır ve ilk açık eklenir. Sınır boşluğu, bir günlük artımla ve bağımsız günlük sayımla sınanır.

Talep yıl içinde sabittir. Bekleyen iş ertesi güne aktarılmaz. Açık birimi iş adedidir. Olasılık, parasal etki, güncellenmiş yatırım sıralaması, gerçek iş rotası ve vardiya uygunluğu bu deneyin kapsamı dışındadır. Bağlayıcı saha kararı yoktur. T09b, T11b ve T13b açık kalır.
