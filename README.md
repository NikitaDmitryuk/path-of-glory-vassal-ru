# Пути славы для VASSAL

[![Сборка](https://github.com/NikitaDmitryuk/path-of-glory-vassal-ru/actions/workflows/ci.yml/badge.svg)](https://github.com/NikitaDmitryuk/path-of-glory-vassal-ru/actions/workflows/ci.yml)

Неофициальная русская локализация модуля **Paths of Glory 10.8**. Репозиторий хранит перевод и сборщик, который накладывает его на закреплённую версию оригинала и создаёт самостоятельный файл `.vmod`.

Переведены 134 лицевые стороны: 110 основных карт, 20 дополнительных и 4 варианта Bitterwoods. Добавлены русские интерфейс модуля, сообщения, справка, памятки, настройки модуля и полосы карт. Перевод графики мелких жетонов отложен как опциональное улучшение; таблицы размещения подкреплений сохраняют оригинал. Названия географических пунктов на исходном поле и коды стран сохраняются для навигации. Меню самого VASSAL остаётся на языке приложения. Перевод карт подготовлен в этом проекте с опорой на терминологию GaGa; он не является официальным переводом издателя.

## Играть

Готовые сборки публикуются в [Releases](https://github.com/NikitaDmitryuk/path-of-glory-vassal-ru/releases). До первой публикации модуль можно собрать самостоятельно или скачать из **Artifacts** успешного запуска [GitHub Actions](https://github.com/NikitaDmitryuk/path-of-glory-vassal-ru/actions/workflows/ci.yml).

1. Откройте `Paths_of_Glory_10.8_ru.vmod` через **File → Open Module** в VASSAL.
2. Выберите один из трёх встроенных сценариев.
3. Русские правила откройте через **Help → Правила игры на русском**.

Для сетевой партии у обоих игроков должна быть одна и та же сборка. Проверить загруженный файл в Linux можно командой `sha256sum -c Paths_of_Glory_10.8_ru.vmod.sha256` из каталога с модулем и контрольной суммой.

Метаданные оригинала указывают VASSAL 3.7.10. Изображения сборки проверены движком VASSAL 3.8.2 без графического интерфейса; полный игровой прогон и совместимость сохранений требуют ручной проверки перед релизом.

## Язык модуля

Устанавливать русский перевод самого VASSAL не нужно. Сборка использует штатные языковые пакеты модуля с русским содержимым для поддерживаемых языков приложения; настройки пользователя и движок не изменяются. Исходный испанский пакет сохранён внутри архива в `original-localization/`. Проверка установленным движком: `make check-vassal` (при необходимости задайте `VASSAL_LIB`). Это проверка загрузки переводов, а не полный игровой прогон.

## Собрать

Нужны Python 3.10+, Pillow из `requirements.txt`, `rsvg-convert`, Fontconfig и шрифты Noto Sans с кириллицей. Сборка рассчитана на Linux; в других системах требуется установить те же зависимости самостоятельно.

Ubuntu / Debian:

```bash
sudo apt-get update
sudo apt-get install -y python3-venv librsvg2-bin fontconfig fonts-noto-core
```

Arch Linux:

```bash
sudo pacman -S python librsvg fontconfig noto-fonts
```

```bash
git clone --recurse-submodules https://github.com/NikitaDmitryuk/path-of-glory-vassal-ru.git
cd path-of-glory-vassal-ru
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python build_module.py
```

Для уже клонированного репозитория выполните `git submodule update --init`. Результат: `dist/Paths_of_Glory_10.8_ru.vmod`. Каталог `dist/` не хранится в Git.

Исходный модуль подключён как подмодуль [Cattlesquat/PathsOfGlory](https://github.com/Cattlesquat/PathsOfGlory) на ревизии `2bf54158a7eaa1127cf95f7f113f283de466ac72`. Сборка не загружает его автоматически и не меняет подмодуль. Для локальной копии этой ревизии:

```bash
python build_module.py --upstream /path/to/PathsOfGlory --output dist/custom_ru.vmod
```

Пути к шрифтам можно задать через `--regular /path/to/Regular.ttf --bold /path/to/Bold.ttf`. Подробности параметров: `python build_module.py --help`.

## Перевод и проверка

- [localization/ru/cards.json](localization/ru/cards.json) — заголовки и тексты по идентификаторам карт.
- [Источники и словарь](docs/TRANSLATION.md) — редакции, терминология и различия вариантов.
- [docs/rules.pdf](docs/rules.pdf) — правила GaGa Games; файл включается в модуль без изменений.
- [docs/cards-ru.doc](docs/cards-ru.doc) — сохранённый исходный черновик перевода; при расхождениях ориентируйтесь на источники, перечисленные в документации.
- [CONTRIBUTING.md](CONTRIBUTING.md) — порядок правок и ручной проверки перед публикацией.

```bash
python -m unittest discover -s tests -v
```

Тесты действительно собирают модуль: проверяют охват карт, декодирование всех 264 файлов изображений в двух языковых каталогах, правила, сохранность исходных ресурсов и трёх сценариев, отсутствие старого текста в проблемных местах и совпадение двух повторных сборок. Последнее гарантируется в одинаковом окружении: версии шрифтов и `librsvg` могут влиять на результат.

## AI-агенты

[AGENTS.md](AGENTS.md) содержит краткую карту проекта и обязательные инварианты, [docs/AI_WORKFLOW.md](docs/AI_WORKFLOW.md) — рабочий цикл и критерии готовности. Единая проверка: `make check`. Команда собирает модуль, запускает тесты и выгружает все карты в `dist/previews/` для визуальной проверки. `make help` показывает отдельные шаги. Эти же команды используются в CI.

## CI и релизы

Workflow **Build and release** запускает тесты и сборку при push в `main`, в pull request и вручную. В Artifacts сохраняются `.vmod` и SHA-256. Тег `ru-v*` дополнительно публикует GitHub Release после успешных проверок.

После ручной проверки используйте новый номер русской сборки:

```bash
git tag -a ru-v10.8.1 -m "Русская сборка 10.8.1"
git push origin ru-v10.8.1
```

## Авторы и права

Paths of Glory — игра Теда Рэйсера, GMT Games. Русские правила опубликованы GaGa Games. Оригинальный модуль поддерживается авторами [Cattlesquat/PathsOfGlory](https://github.com/Cattlesquat/PathsOfGlory). Условия использования собственного кода и сторонних материалов разделены в [NOTICE.md](NOTICE.md); собственный код распространяется под [MIT](LICENSE).
