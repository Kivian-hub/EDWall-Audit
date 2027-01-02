# EDWall Audit

### Найдите ошибку в реестре

Загрузите опубликованные требования и ведомость поставщика. Например, найдите пропуск мощности двигателя M-102 и укажите автору исходную ячейку. Результат проверки можно вернуть поставщику.

**[Скачать для Windows](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v2027.01.02.2/EDWall-Audit-Server-Windows.zip) · [Запустить без установки](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v2027.01.02.2/EDWall-Audit-Portable.zip) · [Все пять приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip) · [Другие версии](docs/DOWNLOADS.md) · [Первый запуск](docs/FIRST-STEPS.md#ru)**

[![У M-102 не заполнена мощность в C3. Для четырёх строк получены пять успешных проверок и три замечания. В C4 проверьте единицу мощности, в E5 — предел напряжения.](docs/images/windows-practice-ru.png)](docs/FIRST-STEPS.md#ru)

У M-102 не заполнена мощность в C3. Для четырёх строк получены пять успешных проверок и три замечания. В C4 проверьте единицу мощности, в E5 — предел напряжения.

Для знакомства выберите отдельный Portable. Для работы с коллегами получите адрес сервера и личные права. Учебные данные храните отдельно.

### Trace a finding to its source

Compare a supplier register with the published standard. Find the missing power value for motor M-102 and show the supplier which cell needs attention.

**[Download for Windows](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v2027.01.02.2/EDWall-Audit-Server-Windows.zip) · [Run without installing](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v2027.01.02.2/EDWall-Audit-Portable.zip) · [All five applications](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip) · [Other versions](docs/DOWNLOADS.md) · [First steps](docs/FIRST-STEPS.md#en)**

[![The power value for M-102 is missing in C3. Four rows give five passes and three findings. Check the power unit in C4 and the voltage limit in E5.](docs/images/windows-practice-en.png)](docs/FIRST-STEPS.md#en)

The power value for M-102 is missing in C3. Four rows give five passes and three findings. Check the power unit in C4 and the voltage limit in E5.

Choose Portable for practice. Ask the administrator for the server address and individual permissions for team work. Keep practice data separate.

**Инженеру** — [пример](docs/FIRST-STEPS.md#ru) и [файлы всех версий](docs/DOWNLOADS.md). **Администратору** — [настройка доступа](docs/Assigned-registers.md). **Разработчику** — [сборка и проверки](CONTRIBUTING.md). Для запуска не нужны исходники, тесты или файлы автоматизации.

**Engineers** can use the [worked example](docs/FIRST-STEPS.md#en). **Administrators** manage [server access](docs/Assigned-registers.md). **Developers** use [build and test instructions](CONTRIBUTING.md). Source files, tests and automation are optional for engineers.

[Linux v2027.01.02.1](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v2027.01.02.1)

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
- **PDF drawings, diagrams and tables.** Check text and scans against Standard class patterns. Download PDF and Excel reports. Review exact matches and similar spellings on the original page. Add comments and propose corrections. Start document review in Audit. A model can supply tags and attributes from 3D. Documents and links in 3D stay there. Send reviewed links from Audit to 3D, Hub and Handover. [How to check PDF tags](docs/Portable.md#pdf-tag-check-and-document-links).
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
- **Record an independent decision** with separate author and reviewer accounts. The [Python package](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v2027.01.02.1) needs Python 3.12 or later. The wheel includes offline exchange checks. [Installation](TEST-INPUTS.md#installation-for-a-clean-checkout) · [Review process](docs/Review.md) · [Package exchange](docs/Exchange.md)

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
- **Чертежи, схемы и таблицы в PDF.** Audit ищет теги в тексте и сканах по маскам Standard и формирует отчёты PDF и Excel. Сверьте точные и похожие обозначения с оригиналом на нужной странице, оставьте замечание или предложите исправление. Начинайте проверку документа в Audit. Из 3D поступают теги и атрибуты модели. Документы и связи из 3D не передаются. Реестр из Audit можно загрузить в 3D, Hub и Handover. [Как проверить теги в PDF](docs/Portable.md#теги-в-pdf-и-связи-с-документами).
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
- Для [независимого согласования](docs/Review.md) нужны отдельные учётные записи автора и проверяющего. [Серверный пакет](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v2027.01.02.1) требует Python 3.12 или новее. Проверки пакетов обмена встроены в сервер.

[Обмен пакетами](docs/Exchange.md#русский) · [Контрольные суммы](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/SHA256SUMS.txt) · [Помощь](SUPPORT.md)

## Scheduled PDF review

Start the Audit server with the options below. Use an existing database with a reviewer account, a local input folder and a published Standard workbook or CSV ZIP. Keep the server running. It uses a separate headless Edge or Chromium process for local recognition. The operator can close the browser.

    python -m tectum.audit.web --db Audit.db --project North --scope Local serve --pdf-folder Incoming --pdf-standard Standard.xlsx --pdf-at 02:00 --pdf-outbox Exchange

The first check catches up with the last scheduled time. Use --pdf-minutes 15 instead of --pdf-at for interval checks. The server includes subfolders and retains the original PDF for each revision. Sign in as a reviewer and open **Data review** → **PDF review queue**. Open a report marked **In progress**. Follow the [review steps](docs/Portable.md#pdf-tag-check-and-document-links). Checking commits the review and the Audit register together. The server writes separate JSON files for 3D, Hub and Handover in the exchange directory. The default is the database filename with .exports appended. Use a private local folder supporting hard links. Import the relevant file under **Document links** in the receiving project. Only accepted matches are included for Handover. Back up the database and protect access to both directories.

## Проверка PDF по расписанию

В команде выше укажите существующую базу с учётной записью проверяющего, папку входящих PDF и публикацию Standard в Excel или ZIP с таблицами CSV. Сервер должен оставаться запущенным. Для локального распознавания сервер самостоятельно запускает фоновый процесс Edge или Chromium. Браузер инженера можно закрыть.

При первом запуске сервер выполняет пропущенную проверку. Время 02:00 указано по местным часам. Для проверки с интервалом замените --pdf-at 02:00 на --pdf-minutes 15. Сервер обходит подпапки и сохраняет оригиналы всех редакций. Войдите как проверяющий, откройте **Нормоконтроль PDF** на странице проверки данных. Выберите отчёт **В работе** и пройдите [этапы проверки](docs/Portable.md#теги-в-pdf-и-связи-с-документами). Кнопка **Проверен** одновременно сохраняет результат и связи в Audit. Сервер запишет файлы JSON для 3D, Hub и Handover в отдельные папки получателей. По умолчанию к имени базы добавляется .exports. Для обмена используйте закрытую локальную папку с поддержкой жёстких ссылок. Откройте соответствующий файл в разделе **Связи с документами** проекта-получателя. В Handover передаются только принятые совпадения. Сохраняйте резервную копию базы и ограничьте доступ к обеим папкам.

## Sharing a project

**With Hub.** On the same computer, configure one project per server and set the process variable `EDWALL_HUB_CONFIG` to that module's private connection file. Use the same project name throughout. Restart the server. Restoring the connection retries pending changes. Check the displayed connection status before using cached data.

**Without Hub, including Portable.** In Audit, review the PDF and mark it as checked. Choose **Excel** or **CSV** under **Register format**. Save confirmed links for Handover separately. In the receiving module, open **Document links**, load the register, check the project and confirm. Transfer the original file without editing or resaving it. Use the PDF or Excel review report for comments. Documents and links created in 3D stay there. Export model tags separately for Audit. Keep all files in storage authorized for the project.

## Обмен данными проекта

**С Hub.** На одном компьютере настройте один проект на каждый сервер. Задайте каждому процессу свою переменную `EDWALL_HUB_CONFIG` с путём к закрытому файлу подключения этого модуля. Название проекта должно совпадать. Перезапустите сервер. При восстановлении связи сервер повторит передачу. Перед работой с сохранёнными записями проверьте состояние подключения.

**Без Hub, в том числе в Portable.** В Audit завершите проверку PDF и нажмите «Проверен». В поле «Формат реестра» выберите **Excel** или **CSV**. Отдельно сохраните подтверждённые связи для Handover. В принимающем модуле откройте «Связи с документами», выберите файл, проверьте проект и подтвердите загрузку. Передавайте исходную выгрузку без правок и пересохранения. Для замечаний используйте отчёт в PDF или Excel. Документы и связи из 3D остаются в 3D. Теги модели для Audit можно сохранить отдельно. Храните файлы только в разрешённой папке проекта.

## Project selection and revisions

Choose the project before opening a PDF. Set the document number and revision, then save them before comparing editions. If the file name changes, reuse the document number. A checked revision retains its own decisions even if a later drawing has no tags. Review the alternative OCR reading at the highlighted location. Check each page and download PDF or Excel before marking the report as checked.

## Выбор проекта и ревизии

Перед загрузкой PDF выберите проект. Задайте и сохраните номер документа и ревизию. При смене имени файла укажите тот же номер документа. Решения по проверенной ревизии сохраняются, даже если на новом чертеже нет тегов. Сверьте альтернативное чтение OCR по подсветке. Проверьте страницы, скачайте отчёт PDF или Excel и нажмите «Проверен».
