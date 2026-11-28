# UML görünümleri

Eklenti 3.4.1 için okuma sırası çalışma akışı, sınıf yapısı ve satır durumudur. Sıra diyagramındaki katılımcılar çalışma zamanındaki rollerdir. Sınıf diyagramlarında adlar doğrudan Python tanımlarına karşılık gelir. Kesik üçgen Python protokolüne yapısal uyumu, düz üçgen açık kalıtımı, düz ok tutulan başvuruyu, kesik ok çağrı veya üretim bağımlılığını gösterir.

## Bir partinin jüri akışı

```mermaid
sequenceDiagram
    actor G as Geliştirici
    participant B as LocalizationPipelineBuilder
    participant W as Yazar
    participant J as Kör jüri
    participant T as Pass2Tournament
    participant F as Çalışma dizini
    G->>B: Girdi, hedef dil, çalışma dizini ve seçenekler
    B->>B: Ön kontroller ve bağlam görünümleri
    loop Her parti
        opt Çevrilecek özgün satırlar var
            B->>W: Kaynak ve yazar bağlamı
            W-->>B: Anahtara göre hedef metinler
        end
        B->>F: Pass 1 tablosu ve ayrı kör dilim
        opt Jüriye gidecek özgün kayıtlar var
            B->>J: Hedef metin ve kör bağlam
            J->>J: J1 oylaması ve gerekirse üst kademeler
            J-->>B: Kararlar, bekleyenler ve durma bilgisi
        end
        alt Kademe bütçe sınırı aşıldı
            B->>F: Kararlar ve kısmi değişiklik raporu
            Note over B,F: Döngü biter ve son kapı atlanır
        else Parti devam ediyor
            B->>T: Kararlar, kaynaklar ve ayrı görünümler
            opt Yeniden yazılacak satırlar var
                T->>W: Kaynak ve yazara özgü notlar
                W-->>T: Aday metinler
                T->>J: Karıştırılmış seçenekler ve kör bağlam
                J-->>T: Seçimler
                T->>T: Teknik doğrulama ve koşullu yeniden oylama
            end
            T-->>B: Seçilen veya korunan satırlar
            B->>F: Nihai parti ve değişiklik raporu
        end
    end
    opt Koşu bütçe sınırında durmadı
        B->>B: Faz 3 teknik kontrolleri
    end
    B-->>G: Geçiş durumu ve çözümsüz satır sayısı
```

[Akışın uygulaması](../../skills/game-cultural-localization/scripts/gcl/application/pipeline/builder.py) · [Aday seçimi](../../skills/game-cultural-localization/scripts/gcl/application/rewrite/tournament.py)

## Bağlam ve nesne kurulumu

```mermaid
classDiagram
    LocalizationPipelineBuilder --> PipelineHooks : saklar
    LocalizationPipelineBuilder ..> JuryPipelineOptions : run
    LocalizationPipelineBuilder ..> PipelineState : oluşturur
    ServiceContainer ..> BlindContextAdapter : oluşturur
    ServiceContainer ..> _AnnotatedWriterView : oluşturur
    WriterContextAdapter <|-- _AnnotatedWriterView
    BlindContextAdapter ..|> BlindContextView
    WriterContextAdapter ..|> WriterContextView
    BlindContextAdapter --> ContextPack : ortak paket
    WriterContextAdapter --> ContextPack : ortak paket
    Pass2Tournament --> CritiqueValidatorPort : doğrulayıcı
    Pass2Tournament --> TokenParityPort : teknik eşlik
    Pass2Tournament ..> TournamentOptions
    TournamentOptions --> "0..1" WriterContextView
    TournamentOptions --> "0..1" BlindContextView
```

İki adaptör aynı paketi farklı yetkilerle sunar. Orkestratörün bağlantı işlevi, servis kabından aldığı uygulamaları ve CLI işlevlerini `PipelineHooks` içine yerleştirir. Bu işlev bir sınıf olmadığı için sınıf diyagramında ayrı kutusu yoktur. [Bağlantı kodu](../../skills/game-cultural-localization/scripts/gcl/composition/orchestrator_wiring.py)

## Jüri zinciri ve model görevleri

```mermaid
classDiagram
    TierHandler --> "0..1" TierHandler : sonraki
    TierHandler ..> JuryBatchContext : işler
    TierHandler <|-- J1TierHandler
    TierHandler <|-- J2TierHandler
    TierHandler <|-- RoundtripEnricherHandler
    TierHandler <|-- J3TierHandler
    TierHandler <|-- DeliberationHandler
    JuryBatchContext --> EscalationTally : koşu toplamı
    KeyedBatchTask <|-- TranslateTask
    KeyedBatchTask <|-- BacktranslateTask
    KeyedBatchTask <|-- JuryScoreTask
    KeyedBatchTask <|-- PairwiseChoiceTask
    KeyedBatchTask <|-- DeliberateManyTask
    KeyedBatchTask <|-- Pass2CandidateTask
    KeyedBatchTask <|-- BlindPickTask
```

İki hiyerarşinin görevi farklıdır. İşleyici bir satırın hangi jüri kademesine gideceğine karar verir. Görev sınıfı ise modele gönderilen partinin istemini, yanıtını ve anahtarlarını işler. Puanlama işlevi jüri bağlamına enjekte edilir. [Jüri zinciri](../../skills/game-cultural-localization/scripts/gcl/application/jury/escalation_chain.py) · [Görev sınıfları](../../skills/game-cultural-localization/scripts/gcl/application/tasks/concrete_tasks.py)

## Sağlayıcı ve gözlem ilişkileri

```mermaid
classDiagram
    Router --> VendorRegistry : sağlayıcı seçimi
    Router ..> RoleProvider : oluşturur
    RoleProvider --> Router
    Member --> RoleProvider : koltuk
    RoleProvider ..> AspectChain : çağrı başına
    AspectChain --> CallAspect : sıralı zincir
    BudgetTelemetryAspect ..|> CallAspect
    ThinkingEffortAspect ..|> CallAspect
    FallbackModelAspect ..|> CallAspect
    Router --> InMemoryEventBus
    BudgetLogSubscriber --> BudgetLog
    InMemoryEventBus --> EventSubscriber : aboneler
    BudgetLogSubscriber ..|> EventSubscriber
```

Bir jüri koltuğu bir rol sağlayıcısına bağlıdır. Aynı model çağrısının tüketimi olay üzerinden kaydedilir. [Sağlayıcı kurulumu](../../skills/game-cultural-localization/scripts/gcl/infrastructure/providers/factory.py) · [Olay aboneleri](../../skills/game-cultural-localization/scripts/gcl/aspects/event_bus.py)

## Tablo biçimleri ve kalite denetimi

```mermaid
classDiagram
    TableFormatRegistry --> TableFormatStrategy : uzantıya göre
    CsvTableFormat ..|> TableFormatStrategy
    JsonTableFormat ..|> TableFormatStrategy
    PoTableFormat ..|> TableFormatStrategy
    UnityTableFormat ..|> TableFormatStrategy
    TableFormatStrategy ..> Row : okur
    TableFormatStrategy ..> ExportResult : döndürür
    LintChainRunner --> LintCheck : sıralı denetimler
    LintChainRunner ..> Row
    LintChainRunner ..> Finding : üretir
    LintChainRunner ..> TokenParityPort
```

CSV ve TSV aynı stratejiyi kullanır. Bir satır birden fazla bulgu üretebilir. [Biçim kaydı](../../skills/game-cultural-localization/scripts/gcl/infrastructure/formats/registry.py) · [Kalite denetim zinciri](../../skills/game-cultural-localization/scripts/gcl/application/gates/lint_chain.py)

## Bir satırın alan modeli

```mermaid
stateDiagram-v2
    [*] --> DraftedState
    DraftedState --> SettledPassState: settle_pass
    DraftedState --> FlaggedForRewriteState: flag_rewrite
    FlaggedForRewriteState --> RewrittenState: accept_rewrite
    FlaggedForRewriteState --> KeptOriginalState: keep_original
    FlaggedForRewriteState --> UnresolvedState: mark_unresolved
    SettledPassState --> [*]
    RewrittenState --> [*]
    KeptOriginalState --> [*]
    UnresolvedState --> [*]
```

Geçişler yeni bir durum nesnesi döndürür. Gerçek metin değişikliği ilk ve son hedef metnin eşitsizliğiyle ölçülür. Bu görünüm alan modelini tarif eder. Partiler arası dosya aktarımında ayrıca JSON sözlükleri kullanılır. [Satır durumları](../../skills/game-cultural-localization/scripts/gcl/domain/line_state.py)
