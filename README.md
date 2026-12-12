# Defilade_ru - Неофициальная русская локализация Defilade

Проект перевода тактической стратегии **Defilade** (Steam Demo `5592220` и будущая полная версия `5246700`, движок Godot 4.7.1) на русский язык.

## Главные особенности

- **Без изменения файлов игры**: не трогает `Defilade.exe` и `Defilade.pck`. Обновления Steam и проверка целостности файлов не ломают русификатор.
- **Автономная работа**: не требует сторонних мод-лоадеров. Работает через легкий прокси-загрузчик `hid.dll` и папку `defilade_ru/`.
- **Сборка `hid.dll` в облаке**: не нужно устанавливать Visual Studio на ПК - достаточно запушить проект в GitHub и скачать готовый `hid.dll` из вкладки Actions.
- **Контроль качества**: автоматическая проверка плейсхолдеров, BBCode, переносов строк, шаблонов и длины кнопок.
- **Поэтапный перевод**: удобная разбивка на Этап 1 (меню, настройки, обучение, боевой HUD) и Этап 2 (радиопереговоры, сводки и остальной текст).

## Структура проекта

- `docs/PLAN.md` - подробный пошаговый план от настройки до 100% перевода и публикации.
- `docs/translation-guide.md` - правила перевода, стиля и работы с форматами строк.
- `glossary/terms.tsv` - единый военный и интерфейсный глоссарий (можно открывать в Excel/редакторе).
- `data/defilade.pot` - полный каталог оригинальных английских строк (6 157 записей).
- `data/ru.po` - главный файл русского перевода (можно править скриптами или в программе Poedit).
- `data/patterns.json` - ручные регулярные шаблоны для динамических строк игры.
- `data/sinks.json` - список точек отрисовки саморисуемого HUD/интерфейса.
- `mod/defilade_ru/` - GDScript-модуль перевода, патчера и подключения кириллического шрифта `Noto Sans`.
- `loader/win/` - исходники прокси-загрузчика `hid.dll` на C/ASM (MIT License).
- `.github/workflows/build.yml` - автоматическая облачная сборка `hid.dll` и готового архива.
- `scripts/` - утилиты для партий перевода, проверки качества, сборки и установки в игру.
- `.agents/skills/defilade-ru-translator/` - скилл для ИИ-агента Antigravity.

## Быстрый старт (основные команды)

Все команды запускаются в PowerShell из папки `C:\Users\nik82\Projects\Defilade_ru`:

1. **Установить Python-зависимости (один раз)**:
   ```powershell
   uv sync
   ```
2. **Посмотреть прогресс перевода по этапам**:
   ```powershell
   uv run scripts/translate_batch.py status
   ```
3. **Выгрузить партию строк Этапа 1 для перевода (по 100 строк в файле)**:
   ```powershell
   uv run scripts/translate_batch.py export --stage 1 --batch-size 100 --out temp/batches
   ```
4. **Импортировать переведенный TSV-файл обратно в `data/ru.po`**:
   ```powershell
   uv run scripts/translate_batch.py import temp/batches/stage1_batch_001.tsv
   ```
5. **Проверить качество перевода**:
   ```powershell
   uv run scripts/verify.py --allow-untranslated --show-warnings
   ```
6. **Собрать файлы перевода (и скачать шрифт `Noto Sans`)**:
   ```powershell
   uv run scripts/build.py --download --allow-untranslated --data-only
   ```
   *(Если `dist\hid.dll` уже скачан с GitHub Actions, уберите `--data-only` - соберется готовый ZIP-архив.)*
7. **Установить русификатор в папку игры Steam**:
   ```powershell
   .\scripts\deploy.ps1
   ```
   - Временно вернуть английский: `.\scripts\deploy.ps1 -Lang en`
   - Полностью удалить русификатор: `.\scripts\deploy.ps1 -Uninstall`

## Лицензия и благодарности

Код загрузчика, рантайма и пайплайна адаптирован на базе открытого MIT-проекта [Defilade_zh](https://github.com/Minidoracat/Defilade_zh) (Copyright (c) 2026 Minidoracat) и распространяется по [MIT License](LICENSE). Шрифт Noto Sans распространяется по лицензии SIL Open Font License 1.1.
