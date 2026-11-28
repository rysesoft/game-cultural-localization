# Game Cultural Localization yazılım tasarım belgesi

**Sürüm 3.4.1 · 28 Kasım 2026 · İncelenen kod `168615f`**

Eklenti, bir oyun metnini kullanıldığı sahne, konuşmacı ve arayüz öğesine göre 15 hedef dil ve bölge için yerelleştirir. Yazar kaynak metni görür. Jüri hedef metni oyuncunun okuyacağı biçimde değerlendirir. Son aşamada yazılım, iyi puan almış bir çeviride bile bozuk bir yer tutucuyu veya eksik bir glifi yakalayabilir. Geliştirici, önerilen değişikliklerin oyun biçiminde dışa aktarılmasına karar verir.

| Tasarım sorusu | Belge |
|---|---|
| Bir parti hangi sırayla işlenir ve bir satır hangi durumlara geçer? | [UML diyagramları](UML.md) |
| Bir karar hangi sınıfın sorumluluğundadır ve hangi nesnelere ihtiyaç duyar? | [CRC kartları](CRC.md) |
| Bir sınıf nerede tanımlanır, hangi sınıftan türer ve kodunda hangi tipler görünür? | [Sınıf ve ilişki dizini](SINIF_BAGLARI.md) |

## Sistem sınırı ve çalışma ortamı

Ajanlarla yürütülen süreç, dışarıdaki oyun projesini salt okunur kaynak kabul eder. Bağlam izcileri kodu, sahneleri, prefabları ve dizgeleri inceler. Haritacı bulguları birleştirir ve anlam belirsizse oyun ekibine sorar. Çıktılar proje dışında bir çalışma dizininde tutulur. CLI araçları Python 3.15 ve standart kütüphane ile çalışır. Yerel çalıştırıcı, dosyalar, isteğe bağlı SQLite belleği ve canlı modda yapılandırılmış model hizmetleri sistemin çalışma ortamını oluşturur. Model rolleri ile aileleri depodaki yapılandırma belirler. API anahtarları ortam değişkenlerinden alınır. [Ajan yönergesi](../../AGENTS.md) · [Sağlayıcı yapılandırması](../../skills/game-cultural-localization/scripts/providers.config.json)

Ana kullanım yolu üç aileli jüridir. Alternatif sağlayıcı arayüzü ilk yazım, kör eleştiri ve düzeltmeyi eski akış üzerinden çalıştırır. İki yol son teknik kontrolleri paylaşır. Bağlam keşfi ve geliştiricinin dışa aktarma kararı jüri builder'ının dışında gerçekleşir. [CLI giriş noktası](../../skills/game-cultural-localization/scripts/orchestrator_stub.py) · [Eski akış](../../skills/game-cultural-localization/scripts/gcl/composition/legacy_pipeline.py)

## Katmanlar ve değişim sınırları

| Katman | Sahip olduğu karar | Bağımlılık sınırı |
|---|---|---|
| `domain` | Satır ve oy tipleri, durum geçişleri, dil bilgileri ve uzlaşma kuralları | Standart kütüphane ve kendi katmanı |
| `ports` | Model, biçim, bellek, olay ve bağlam sözleşmeleri | Alan tiplerini kullanabilir |
| `aspects` | Çağrı çevresindeki bütçe, geri dönüş ve önbellek davranışı | Portlar ve alan tipleri |
| `application` | Çeviri, jüri, aday seçimi, kalite kapısı ve raporlama politikası | Alan, portlar ve çağrıları saran bileşenler |
| `infrastructure` | SQLite, JSON, HTTP, Unity tarayıcısı, fontlar ve sağlayıcı uyarlayıcıları | Alan, portlar ve çağrıları saran bileşenler |
| `composition` | Uygulama işlevlerine somut bağımlılıkları verir | Uygulama ve altyapıyı birleştirir |

Uygulama ve altyapı birbirini içe aktaramaz. Örneğin yeni bir tablo biçimi kayıt defterine bir strateji ekleyerek bağlanır. Yeni bir jüri politikası ise karar zincirinde değişir. Dış CLI dosyaları mevcut komutları ve çağrı biçimlerini korur. [Katman sözleşmesi](ARCHITECTURE_MEMORY.md) · [Modül haritası](NAVIGATION.md) · [Mimari karar kayıtları](adr/)

## Girdiden teslimata

| Aşama | İşlem ve karar | Ürettiği veya tükettiği veri |
|---|---|---|
| Bağlam ve Faz 0 | Tarama, anahtarın nerede ve ne amaçla kullanıldığını çıkarır. Harita ve yazım rehberi hazırlanır. Koşucu dili, girdiyi ve seçenekleri yükler. | `CONTEXT_MAP.md`, isteğe bağlı jüri görünümü, dile özgü ek ve satır notları |
| Faz 1 | Mevcut taslak korunabilir. Uygun onaylı bellek eşleşmesi doğrudan kullanılabilir. Kalan satırlar bağlamlarına göre gruplanır, yazılır ve özgün anahtarlara dağıtılır. | Kaynağı ve hedefi içeren `pass1_batch_NN.json` |
| Faz 2 jüri | Kaynak sütunu çıkarılır. J1 ilk kararı verir. Kritik satır J2'yi atlayarak J3'e gidebilir. Uyuşmazlıkta müzakere çalışabilir veya satır açık kalır. | `blind_<locale>_NN.json` ve `verdicts_<locale>_NN.json` |
| Faz 2 düzeltme | Yazar aday üretir. Jüri karıştırılmış seçenekler arasından seçim yapar. Teknik denetim veya koşullu yeniden oylama başarısızsa başka bir oy almış aday denenebilir veya eski metin korunur. | `rewrites_<locale>_NN.json`, `final_batch_NN.json` ve JSON ile Markdown değişiklik raporları |
| Faz 3 | Dil kuralları, etiketler, yer tutucular, arayüz taşma riski ve font verildiyse glifler denetlenir. Çözümsüz satır da genel başarıyı engeller. | Parti kalite raporları ve genel geçiş durumu |
| Teslim | Dışa aktarıcı nihai partileri şablonla birleştirir. Verilen karar raporunda kabul yeni metni, ret veya boş bırakılmış değişiklik eski metni seçer. Teknik eşliği bozuk anahtar geri tutulur. | Oyun dışında CSV, TSV, JSON, gettext PO veya Unity StringTable çıktısı |

Kör dilimde bir satırın anahtarı, hedefi, konuşmacısı ve kullanım bağlamı bulunabilir. Kaynakla karşılaştırma gerektiren teknik eşlik denetimi bu sınırın dışında yürür. Kesin bellek eşleşmesinden gelen geçişin oy listesi boştur. Raporda J1 etiketi bulunduğunda gerçekten jüri çağrısı yapılıp yapılmadığını kanıt alanı ve oylar gösterir. [Parti planlama](../../skills/game-cultural-localization/scripts/gcl/application/pipeline/dedup.py) · [Dışa aktarma kararları](../../skills/game-cultural-localization/scripts/gcl/infrastructure/formats/export_decisions.py)

## Bellek, maliyet ve hata yönetimi

Çeviri belleği, onay durumunu koruyan uzun ömürlü bir SQLite deposudur. Koşunun `model_batches.json` ve `model_items.json` dosyaları ise aynı model işini tekrar ödememek için kullanılır. `budget.jsonl` çağrıların tüketimini kaydeder. Jüri bütçe sınırı, belirli bir tutardaki faturadan ziyade üst kademeye giden satırların koşu içindeki oranını izler. Sınır aşılırsa o partinin kısmi kararları ve değişiklik raporu yazılır, Faz 3 atlanır ve sonuç başarısız olur. CLI çıkış sözleşmesi temiz sonuç için `0`, bulgu için `1`, kullanım veya girdi hatası için `2` değeridir. [Kademe bütçesi](../../skills/game-cultural-localization/scripts/gcl/application/jury/escalation_chain.py) · [Komut sözleşmeleri](../../skills/game-cultural-localization/scripts/CLI_REFERENCE.md)

## Dil kaynakları ve ölçüm

Yerel oyun metni örnekleri kaynak manifestinden filtrelenir. Lisansı yerel kullanımla sınırlı malzeme paketin `local/` dizininde kalır. Başlangıç örnekleri hedef dile ve anlatım biçimine göre seçilir. Karşılaştırma seti ve kör eleştirmen kalibrasyonu, jüri değerlendirmesinin insan etiketleriyle uyumunu ölçmeye yarar. Geri çeviri ise uygun satırlarda kaynak ifadeye aşırı bağlılık için ek kanıt üretir. Bunlar her satırda çalışan zorunlu kontroller değildir. [Dil paketi ve değerlendirme araçları](../../skills/game-cultural-localization/scripts/CLI_REFERENCE.md)

## İncelemede öne çıkan bulgular

| Öncelik | Gözlenen davranış | Tasarım açısından sonucu |
|---|---|---|
| Yüksek | Jüri koşucusu harita verilmediğinde bunu kayda alıp devam eder. `--require-juried-context` yalnızca dil eki olup ayrı jüri görünümü eksik olduğunda durdurur. | Ajan iş akışındaki zorunlu bağlam kuralı doğrudan CLI kullanıldığında çağıranın sorumluluğunda kalır. [Koşu hazırlığı](../../skills/game-cultural-localization/scripts/gcl/application/pipeline/builder.py) |
| Yüksek | Onaylı tam bellek eşleşmesi dil, normalleştirilmiş kaynak, kategori ve konuşmacıya bakar. Sahne ve anahtara özgü harita notu bu sorguya girmez. Eşleşme teknik eşlikten geçince model oyu atlanır. | Aynı konuşmacının iki sahnede farklı anlamda kullandığı bir sözcük için eski çeviri doğrudan seçilebilir. Bu, koddan çıkarılan bir risk senaryosudur. [Bellek sorgusu](../../skills/game-cultural-localization/scripts/gcl/infrastructure/persistence/sqlite_tm.py) · [Jüriyi atlama koşulu](../../skills/game-cultural-localization/scripts/gcl/application/pipeline/dedup.py) |
| Orta | Pass 2 çağrısındaki herhangi bir `TypeError` eski çağrı imzasıyla yeniden denemeyi tetikler. | İlk çağrının içindeki bir programlama hatası da uyumluluk sorunu gibi yorumlanabilir. Hata model çağrısından sonra oluşursa iş tekrarlanabilir. [Düzeltme çağrısı](../../skills/game-cultural-localization/scripts/gcl/application/pipeline/builder.py) |
| Kapsam sınırı | Font verilmediğinde kapı `glyphs_checked` değerini kapalı tutarak geçebilir. | Başarılı koşu tek başına oyun fontunun bütün karakterleri göstereceğini kanıtlamaz. [Kapı hesabı](../../skills/game-cultural-localization/scripts/gcl/composition/legacy_pipeline.py) |

## Doğrulama ve izlenebilirlik

| Tasarım özelliği | Karşılığını sınayan test |
|---|---|
| Katman yönü, döngüler, kör bağlam ve kayıt defteri | [Mimari sözleşmeler](../../tests/test_architecture_contracts.py) |
| Kaynak sütununun ayrılması ve eleştiri şeması | [Kör dilim testleri](../../tests/test_blind_slice_and_critique.py) |
| Kademe geçişleri ve bütçe duruşu | [Jüri testleri](../../tests/test_jury.py) |
| Kör aday seçimi, eşlik ve eski metnin korunması | [Pass 2 testleri](../../tests/test_pass2.py) |
| Tam koşu, çözümsüz satırlar ve çıktı dosyaları | [Orkestratör testleri](../../tests/test_orchestrator_jury.py) |
| İnsan kararının özgün oyun biçimine uygulanması | [Dışa aktarma testleri](../../tests/test_export.py) |

İncelenen sürümde mimari doğrulayıcı ve çevrimdışı 390 test Python 3.15.2 üzerinde geçti. Bu doğrulama yerel iş akışını ve sahte sağlayıcılarla model sözleşmelerini kapsar. Canlı modellerin çeviri kalitesi ve oyunun gerçek ekranındaki görünüm ayrı değerlendirme gerektirir.
