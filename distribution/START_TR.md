# Game Cultural Localization

Oyun metinlerini hedef dilde doğal, oyun içindeki anlamına uygun ve teknik olarak sağlam hale getiren bir yerelleştirme eklentisi. Mevcut çeviriyi denetleyebilir veya kaynak tablodan başlayabilirsiniz. Python 3.15 gerekir.

## Eklenti olarak kullanın

ZIP dosyasını açın. Antigravity kullanıyorsanız açılan klasörün üst dizininde aşağıdaki komutu çalıştırın ve yeni bir sohbet başlatın.

```sh
agy plugin install ./game-cultural-localization
```

Örneğin şu isteği verin.

> /game-cultural-localization Bu oyunun görev tablosundaki Türkçe taslakları incele. Önce metinlerin nerede gösterildiğini çıkar. Belirsiz konuşmacıları bana sor. Değişiklikleri ve gerekçelerini oyun klasörünün dışında bir rapora yaz.

Ajan oyun kodunu ve tablolarını okuyarak bağlam haritasını hazırlar. Bir duyuruyla çalışırken duyurunun sesini ve biçim kurallarını, bir görevle çalışırken karakter ilişkilerini ve görev koşullarını taşır. Jüri yalnızca hedef metni ve kör bağlamı görür.

## Terminalden ilk kontrol

Bir CSV tablosunun sütunları `key,en,tr-TR` olsun. Aşağıdaki komutu paketin kökünden çalıştırın. Bu kontrol model çağırmaz.

```sh
python gcl.py check examples/sample.csv --locale tr-TR --src-field en --dst-field tr-TR --fail-on-error
```

`gcl.py run` jüri akışını yürütür. `--dry-run` dosya ve iş akışını sahte modellerle sınar. Gerçek dil değerlendirmesi için `--live` ve yapılandırılan sağlayıcıların ortam anahtarları gerekir. Mevcut çeviriyi incelemek için taslak sütununu verin. Örnekte `job` oyun dizininin dışında seçilmiş bir çalışma klasörüdür. Harita önce hazırlanmış olmalıdır.

```sh
python gcl.py run ../game/strings.csv --locale tr-TR --draft-field tr-TR --context-map ../job/context/CONTEXT_MAP.md --workdir ../job/trial/tr-TR --dry-run
```

Canlı koşu için ayrı bir çalışma dizini kullanın. Kesilen canlı koşuya devam ederken aynı dizini verin. İsteğe bağlı `--input-token-budget N` bir jüri sürecinde gönderilen tahmini toplam girişi sınırlar. `gcl.py budget` kullanım kayıtlarını okur. `gcl.py export` incelenen kararları oyunun biçiminde ayrı bir dizine yazar. Her komutun seçenekleri için `--help` kullanın. Ayrıntılı başvuru paketteki `skills/game-cultural-localization/scripts/CLI_REFERENCE.md` dosyasındadır.
