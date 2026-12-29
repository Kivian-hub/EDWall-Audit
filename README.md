# EDWall Audit

[Русский](#русский) · [Help](SUPPORT.md) · [Releases](https://github.com/Kivian-hub/EDWall-Audit/releases/latest)

EDWall Audit checks equipment tag names and engineering data against the project standard. Load the register as the supplier sent it, even if the headings differ from yours or some values are missing. Each finding points to the source cell and shows which requirement the supplier needs to address.

**[Download Audit Portable (ZIP)](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/EDWall-Audit-Portable.zip)**

**This is an early alpha version of the product, tested on synthetic data.** Portable works offline in Edge or Chrome without an installer, Python or a server.

## What the review covers

- **Tag naming rules.** Audit Portable checks each tag against the naming pattern published for its equipment class. It also flags missing tags, duplicates and leading or trailing spaces. [See the naming rule, the original tag and the source cell](docs/images/tag-names-en.png).
- **Equipment and project stage.** Match the supplier’s columns to the published definitions. Audit uses the equipment class and selected stage to determine which values are required, optional or inapplicable.
- **Data quality.** Find unknown classes, missing properties, incorrect units and values outside the permitted range or list. Columns without a match are listed separately so you know what the check left out.
- **Cross-check a second register.** Compare one numeric property and its unit using the equipment tag. Audit flags conflicting values, missing or ambiguous references and links to the wrong class.
- **Evidence for corrections.** Open a finding to see the original row, the cell address and the expected value. Leave a comment and return a CSV report to the supplier. Recheck the revised register to see which findings remain.
- **PDF drawings, diagrams and tables.** Check the text layer against Standard class patterns. Review exact matches and similar spellings on the original page. Add comments and propose corrections. Exchange the draft or the document register with 3D, Hub and Handover. [How to check PDF tags](docs/Portable.md#pdf-tag-check-and-document-links).
- **Handover.** Once all findings are resolved, record who reviewed the data and why. Save the reviewed values, units and source references for [Handover](https://github.com/Kivian-hub/EDWall-Handover) to prepare equipment passports. The original register stays intact.

## Quickstart

1. Extract the ZIP and open `Audit-Portable.html`. **Check against a standard** opens first. Choose **Try a sample register** to explore without preparing files.
2. For your own data, open a published [EDWall Standard](https://github.com/Kivian-hub/EDWall-Standard) export (Excel or a ZIP of CSV tables) and choose the project stage. Open the incoming CSV or Excel register, check the worksheet and enter the register revision.
3. Confirm the tag, class, property and unit columns. Select **Check register** and filter by **Needs attention**. Click a cell address to see the source row.

![Loading the project requirements and register, inspecting findings and tracing a value back to the source](docs/images/audit-review-en.gif)

[Published requirements and incoming register](docs/images/register-en.png) · [Check results](docs/images/findings-en.png) · [Original row](docs/images/source-en.png) · [Formats, limits and review history](docs/Portable.md)

A reference to a document still needs a person to inspect it. Audit records the file and the reviewer’s note. If a rule is outside the supported profile, it remains open for manual review. Save the history before closing the tab. Filters affect the screen only, and exports include the full review.

## Which download do I need?

- **Check registers locally** with Portable. It also registers incoming files by revision, previews fields extracted from JSON, TXT, XLSX, XML, DOCX and a limited subset of text PDFs and reconciles records from several tables.
- **Prepare equipment passports** with the [complete suite](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip). Open `EDWall.html` and save the review from Audit as `Audit-review.json` for Handover.
- **Record an independent decision** with separate author and reviewer accounts. The [Python package](https://github.com/Kivian-hub/EDWall-Audit/releases/latest) needs Python 3.12 or later and separate access to `edwall-contracts==0.1.4`. The public download alone cannot run the server. [Installation](TEST-INPUTS.md#installation-for-a-clean-checkout) · [Review process](docs/Review.md) · [Package exchange](docs/Exchange.md)

[Checksums](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/SHA256SUMS.txt) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)

## Русский

EDWall Audit проверяет имена тегов оборудования и инженерные данные на соответствие стандарту проекта. Загрузите реестр в том виде, в каком его прислал поставщик, даже если столбцы названы по-разному, а часть характеристик пропущена. Для каждого замечания Audit показывает исходную ячейку и требование, которое нарушено.

**[Скачать Audit Portable (ZIP)](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/EDWall-Audit-Portable.zip)**

**Ранняя альфа-версия продукта, протестированная на синтетических данных.** Для работы без интернета достаточно Edge или Chrome. Установка, Python и сервер не нужны.

### Что даёт проверка

- **Проверка имён тегов.** Audit Portable сверяет имя каждого тега с шаблоном, заданным в стандарте для его класса оборудования. Он также находит пустые ячейки в столбце тегов, повторы и пробелы в начале или конце имени. [Посмотреть правило, исходный тег и адрес ячейки](docs/images/tag-names-ru.png).
- **Требования для конкретного оборудования.** Сопоставьте столбцы реестра со свойствами из стандарта. По классу оборудования и стадии проекта Audit определит, какие данные уже обязательны, какие можно уточнить позже и какие здесь неприменимы.
- **Проверка характеристик.** Audit находит неизвестные классы, пропуски, неверные единицы измерения и значения за пределами диапазона или допустимого перечня. Отдельно видны столбцы, которые остались вне проверки.
- **Проверка данных из другой ведомости.** Сравните числовую характеристику и единицу измерения по тегу оборудования. Audit покажет расхождения, отсутствующие и неоднозначные связи, а также ссылки на оборудование другого класса.
- **Обоснованные замечания поставщику.** Из результата можно открыть исходную строку, увидеть адрес ячейки и сравнить значение с требованием. Добавьте комментарий, верните отчёт в CSV и проверьте следующую редакцию реестра. Так видно, какие замечания устранены.
- **Чертежи, схемы и таблицы в PDF.** Audit ищет в текстовом слое теги по маскам классов из Standard. Сверьте точные и похожие обозначения с оригиналом на нужной странице, оставьте замечание или предложите исправление. Черновой отчёт и реестр связей можно передать в 3D, Hub и Handover. [Как проверить теги в PDF](docs/Portable.md#теги-в-pdf-и-связи-с-документами).
- **Данные для паспортов.** Когда замечаний больше нет, укажите, кто проверил реестр и на каком основании принял решение. Проверенные значения вместе с единицами и ссылками на источники можно передать в [Handover](https://github.com/Kivian-hub/EDWall-Handover#русский). Исходный файл останется без изменений.

### Как проверить реестр

1. Распакуйте архив, откройте `Audit-Portable.html` и выберите **RU**. Сразу откроется **Проверка по стандарту**. Если своих файлов пока нет, нажмите **Открыть учебный реестр**.
2. Для своего проекта загрузите опубликованную редакцию [EDWall Standard](https://github.com/Kivian-hub/EDWall-Standard#russian) в Excel или ZIP с таблицами CSV. Выберите стадию, откройте полученный реестр в CSV или Excel, проверьте лист и укажите редакцию реестра.
3. Проверьте, какие столбцы соответствуют тегу, классу, характеристикам и единицам. Нажмите **Проверить реестр**, выберите **Требуют внимания** и откройте исходную строку по адресу ячейки.

![Загрузка требований и реестра, отбор замечаний и переход к исходной строке](docs/images/audit-review-ru.gif)

[Загрузка файлов](docs/images/register-ru.png) · [Результаты](docs/images/findings-ru.png) · [Исходная строка](docs/images/source-ru.png) · [Форматы, ограничения и история](docs/Portable.md#русский)

Если в реестре указан документ, его содержание проверяет инженер. Audit сохраняет сведения о файле и комментарий. Правила, которые программа не умеет проверить автоматически, остаются открытыми. Перед закрытием вкладки скачайте историю. Выгрузка включает все результаты независимо от фильтра.

### Какую версию выбрать

- **Portable** подходит для локальной проверки. В нём также можно вести учёт поступивших файлов по редакциям, извлекать по шаблонам данные из JSON, TXT, XLSX, XML, DOCX и простых текстовых PDF и сверять записи из разных таблиц.
- Для подготовки паспортов скачайте [комплект приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip) и откройте `EDWall.html`. В Audit нажмите **Скачать проверенные данные для Handover** и откройте полученный файл `Audit-review.json` в Handover.
- Для [независимого согласования](docs/Review.md) нужны отдельные учётные записи автора и проверяющего. [Серверный пакет](https://github.com/Kivian-hub/EDWall-Audit/releases/latest) требует Python 3.12 или новее и отдельного доступа к `edwall-contracts==0.1.4`. В публичную поставку эта зависимость не входит.

[Обмен пакетами](docs/Exchange.md#русский) · [Контрольные суммы](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/SHA256SUMS.txt) · [Помощь](SUPPORT.md)
