# CRC kartları

Her satır bir CRC kartıdır. Sınıf sütunu kartın sahibini, sorumluluk sütunu o sınıftan beklenen kararı veya çıktıyı, son sütun bunun için kiminle ve nasıl çalıştığını verir. Kartlar ana çalışma yolunu ve uzatma noktalarını kapsar. Diğer sınıfların tanımları ve kodda adlarıyla görülen ilişkileri [sınıf dizinindedir](SINIF_BAGLARI.md).

| Sınıf | Sorumluluk | İşbirlikçiler ve alışveriş |
|---|---|---|
| `ServiceContainer` | Teknik doğrulayıcıları kurar ve bir bağlam paketini iki görünüme ayırır. | `DefaultTokenParityAdapter` ve `DefaultCritiqueValidatorAdapter` örneklerini turnuvaya verir. `BlindContextAdapter` ile yazara özgü görünümü aynı pakete bağlar. |
| `LocalizationPipelineBuilder` | Partileri sırayla yürütür. Bütçe duruşunu, çözümsüz kayıtları ve son kapıyı koşu sonucunda birleştirir. | `PipelineHooks` üzerinden servis çağırır. `JuryPipelineOptions` ayarlarını okur ve ilerlemeyi `PipelineState` üzerinde tutar. |
| `PipelineHooks` | Satır yükleme, yazma, jüri, rapor ve kapı işlevlerini tek sözleşmede toplar. | Bağlantı katmanındaki `build_orchestrator_hooks` tarafından doldurulur ve builder tarafından çağrılır. |
| `ContextPack` | Harita, dil eki ve anahtara özgü notlardan rolün görebileceği içeriği üretir. | `WriterContextAdapter` ve `BlindContextAdapter` paketin metotlarına farklı görünüm seçimi ile ulaşır. |
| `BlindContextAdapter` | Jüriye sunulacak istemi ve satır alanlarını üretir. | `ContextPack` üzerinde kör görünümü seçer. `BlindContextView` sözleşmesini karşılar. |
| `WriterContextAdapter` | Yazara dil ekini ve anahtara ait yazım notlarını verir. | Aynı pakete `WriterContextView` sözleşmesi üzerinden erişim sunar. |
| `Pass1BatchPlan` | Hazır taslakları, onaylı bellek eşleşmelerini, model girdilerini ve yinelenen anahtarları taşır. | `plan_pass1_batch` planı kurar. `expand_pass1_targets` model yanıtını özgün anahtar sırasına dağıtır. |
| `KeyedBatchTask` | Model görevlerinin paylaştığı parti yürütme ve önbellek akışını tanımlar. | `TranslateTask` ve `JuryScoreTask` gibi alt sınıflar istem ve parti çağrısını özelleştirir. |
| `TierHandler` | Kendi kademesini işler ve durma kararı yoksa denetimi sıradaki işleyiciye verir. | Bir sonraki `TierHandler` başvurusunu tutar. Kademeler aynı `JuryBatchContext` üzerinde çalışır. |
| `JuryBatchContext` | Oyları, kanıtları, bekleyen anahtarları ve kesinleşen kararları parti boyunca toplar. | `EscalationTally` önceki partileri bütçe hesabına katar. J1, J2 ve J3 işleyicileri bu bağlamı günceller. |
| `J1TierHandler` | İlk oyları toplar ve satırı sonuçlandırır veya üst kademeye gönderir. | `JuryBatchContext` içindeki puanlama işlevini kullanır. Kritik sonuçları doğrudan J3 listesine ekler. |
| `DeliberationHandler` | J3 uzlaşmasını karara çevirir, uyuşmazlıkta müzakere sonucunu veya açık durumu kaydeder. | `JuryBatchContext` içindeki J3 oyları ve isteğe bağlı müzakere işleviyle çalışır. |
| `Pass2Tournament` | Seçilmiş satırlar için aday üretir, kör seçimi yürütür ve kabul edilebilir metni belirler. | `TournamentOptions` iki bağlamı ayrı taşır. `CritiqueValidatorPort` ve `TokenParityPort` adayların doğrulanmasına katılır. |
| `Router` | Yapılandırılan rolü ve jüri koltuğunu sağlayıcıya bağlar. | `VendorRegistry` üzerinden sağlayıcıyı kurar, `RoleProvider` üretir ve bütçe abonesini olay kanalına bağlar. |
| `RoleProvider` | Bir rol adına model çağrısı yapar ve uygun hatada yedek modele geçer. | `Router` üzerinden kurulumu alır. `AspectChain` telemetriyi, model seçeneklerini ve yedek çağrıyı sarar. |
| `BudgetLogSubscriber` | Gözlemlenen model çağrısını tüketim kaydına çevirir. | `InMemoryEventBus` üzerinden olay alır ve `BudgetLog` içine yazar. |
| `SqliteTMRepository` | Onaylı çevirileri arar, benzer satırları getirir ve kararları kalıcılaştırır. | Sorgu ve kayıt işlemlerinde `TMQuery` ve `TMSegment` kullanır. Orkestratör bellek seçildiğinde bağlantıyı açar. |
| `AtomicJsonMemoRepository` | Tamamlanan model işlerinin sonuçlarını anahtarla saklar ve yeniden çalıştırmada geri verir. | Toplu iş ve öğe önbellekleri için ayrı örnekler açılır. Görevler saklanan yanıtları kullanır. |
| `TableFormatRegistry` | Dosya uzantısından okuma veya yazma stratejisini seçer. | `TableFormatStrategy` uyumlu CSV, JSON, PO ve Unity stratejilerini kaydeder. |
| `LintChainRunner` | Her satıra sıralı denetimleri uygular ve bulguları toplar. | `Row`, `Rule`, `LintOptions` ve `TokenParityPort` kullanır. Sonuçları `Finding` olarak döndürür. |
| `DefaultFontScannerAdapter` | Son tablodaki karakterlerin verilen font zincirinde karşılığını araştıran taramayı sunar. | `FontScannerPort` üzerinden Faz 3 tarafından çağrılır. Tarama sonucunu kapının okuyacağı alanlara dönüştürür. |
| `LineVerdict` | Tek anahtarın son kademesini, puanını, gerekçesini ve kanıtını taşır. | Birden çok `JurorVote` içerebilir. `JsonVerdictRepository` tipli kararları JSON biçimine bağlar. |
