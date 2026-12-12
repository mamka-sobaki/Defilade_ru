# План перевода игры Defilade на русский язык

Этот план рассчитан на поэтапную работу без сложной настройки ПК и без правки оригинальных файлов Steam.

---

## Этап 0. Сборка загрузчика `hid.dll` в облаке (1 раз, ~5 минут)

Без файла `hid.dll` игра не подхватит папку `defilade_ru/`. Так как на ПК нет Visual Studio, мы собираем `hid.dll` бесплатно в GitHub Actions:

1. Создать пустой репозиторий на GitHub (можно приватный), например `Defilade_ru`.
2. Выполнить в папке `C:\Users\nik82\Projects\Defilade_ru`:
   ```powershell
   git init
   git add .
   git commit -m "Initial Defilade_ru setup"
   git branch -M main
   git remote add origin https://github.com/<ТВОЙ_ЛОГИН>/Defilade_ru.git
   git push -u origin main
   ```
3. Открыть на GitHub вкладку **Actions** -> выбрать запуск **Build Defilade_ru (Windows)** -> подождать ~1-2 минуты.
4. Скачать артефакт **defilade-ru-hid-dll**, распаковать файл `hid.dll` и положить его в `C:\Users\nik82\Projects\Defilade_ru\dist\hid.dll`.
5. Проверить установку в игру:
   ```powershell
   uv run scripts/build.py --download --allow-untranslated
   .\scripts\deploy.ps1
   ```
6. Запустить Defilade в Steam - внизу главного меню под версией игры должна появиться строка `Русификатор Defilade_ru v0.1.0-dev` и переведенные шаблоны (`ДЕМО · ...`, нижняя строка подсказок).

*(Файл `hid.dll` пересобирать при каждом переводе строк **не нужно** - он собирается один раз и работает для всех последующих обновлений перевода!)*

---

## Этап 1. Интерфейс, меню, настройки, обучение и основной HUD (~2 500 строк)

Цель - быстро получить комфортную играбельную русскую версию и проверить, как выглядит кириллица и длина кнопок в игре.

1. **Выгрузить партии Этапа 1**:
   ```powershell
   uv run scripts/translate_batch.py export --stage 1 --batch-size 100 --out temp/batches
   ```
2. **Перевести партии по порядку** с помощью ИИ-агента Antigravity (скилл `defilade-ru-translator` активируется автоматически):
   - Давать агенту по 1-3 файла (`stage1_batch_001.tsv` и т. д.), либо просить запустить параллельно несколько батчей.
   - При желании открывать любой `.tsv` в Excel / Блокноте / VS Code и править формулировки вручную.
   - По мере появления новых военных терминов пополнять `glossary/terms.tsv`.
3. **Импортировать и проверять каждые 3-5 партий**:
   ```powershell
   uv run scripts/translate_batch.py import temp/batches/stage1_batch_001.tsv
   uv run scripts/verify.py --allow-untranslated --show-warnings
   ```
4. **Проверка в игре (контрольная точка Этапа 1)**:
   - Собрать и установить:
     ```powershell
     uv run scripts/build.py --allow-untranslated --data-only
     .\scripts\deploy.ps1
     ```
   - Зайти в главное меню, настройки, обучение и быструю схватку (Skirmish).
   - Проверить: читаемость шрифта `Noto Sans`, не обрезаются ли длинные кнопки, корректно ли подставляются числа и клавиши.
   - Если где-то остались английские строки, включить в `defilade_ru/config.cfg` параметр `log_missing = true`, поиграть 2 минуты и посмотреть лог пропусков: `%APPDATA%\Godot\app_userdata\Defilade\defilade_ru\misses_ru.tsv`.

---

## Этап 2. Радиопереговоры, боевые сводки, ИИ-статусы и остальной текст (~3 600 строк)

Цель - довести локализацию до 100% покрытия.

1. **Выгрузить партии Этапа 2**:
   ```powershell
   uv run scripts/translate_batch.py export --stage 2 --batch-size 120 --out temp/batches
   ```
2. **Переводить и импортировать по тому же циклу**:
   - Для радиопереговоров (`Assets/Audio/radio/...`) держать живой, короткий, естественный тон бойцов ("Контакт на два часа!", "Перезаряжаюсь!", "Нужен медик!").
   - Для описаний кампании и логистики сверять термины с `glossary/terms.tsv`.
3. **Финальная проверка всего перевода (строгий режим без `--allow-untranslated`)**:
   ```powershell
   uv run scripts/verify.py --show-warnings
   uv run scripts/translate_batch.py status
   ```

---

## Этап 3. Полировка и возможная публикация (GitHub / Nexus Mods)

1. Пройти обучение и 1-2 полноценных боя с `log_missing = true`, доперевести редкие составные фразы (при необходимости добавить правило в `data/patterns.json`).
2. Проверить предупреждения `[wide]` из `verify.py --show-warnings` и сократить слишком длинные подписи на кнопках.
3. Выключить `log_missing = false` в `mod/defilade_ru/config.cfg`.
4. Собрать релизный архив:
   ```powershell
   uv run scripts/build.py --version v1.0.0 --download
   ```
   В папке `dist/` появится готовый архив `Defilade_ru-win64-v1.0.0.zip` и `SHA256SUMS.txt` - его можно выложить на GitHub Releases или Nexus Mods.

---

## Как обновлять перевод после патчей игры в Steam

1. Убедиться, что русификатор установлен в папку игры.
2. Запустить выгрузку новых ресурсов игры:
   ```powershell
   .\scripts\dump_strings.ps1
   ```
3. Обновить каталог строк `data/defilade.pot` (или сравнить изменения в `dump/`), затем синхронизировать `data/ru.po`:
   ```powershell
   uv run scripts/translate_batch.py sync-pot
   ```
4. Перевести только новые/измененные (`fuzzy`) строки через `translate_batch.py export`.
