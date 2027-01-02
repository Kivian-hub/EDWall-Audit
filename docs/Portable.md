# EDWall Audit Portable

## Check against a standard

Extract the ZIP and open **Audit-Portable.html** in Edge or Chrome. Work on copies. Under **Check against a standard**, open a published EDWall Standard export in the basic format (1.0.0) or the EDWall 3D format (1.1.0) (XLSX or the original ZIP with CSV tables). Select the project stage. **Download column template** gives you headings for this publication.

Load your CSV or XLSX with one row per equipment tag. Preserve leading zeros by formatting tags as text. Select the worksheet and verify the tag and class columns. Match properties by code or name. Put units in separate columns, such as POWER and POWER_unit. Check the project identifier and enter a register revision. Limits per review are 32 MiB per file, 12,000 equipment rows, 250 columns and 150,000 checks.

**Checking tag names.** Select **Check register**, choose **Needs attention** and enter `Tag` in the search box. Open the cell address to inspect the original row. A class can have several naming patterns. The full name must match at least one. If the standard has no pattern for that class, Audit still checks for missing or duplicate tags, extra spaces at either end and numeric Excel cells. If no pattern matches and Audit cannot interpret one of them, the rule stays open for manual review.

To verify a related schedule, expand **Compare a numeric property with another register**. Load a second register (CSV or XLSX), select an equipment class, a numeric property and the reference, value and unit columns. Each reference must match a single tag of the selected class. Units must match exactly. All comparison rows go into the report. Only the original equipment properties go into the passport. Choose **Remove related register** to clear that input.

Select **Check register**. Use **Needs attention** to review findings. Open a cell, enter a comment and save it. For a document reference, inspect the original yourself. Enter the reviewer, select the matching file and record the check with a comment. Unknown rules require manual review. The check covers mapped data only.

Enter a name and reason. **Request corrections** saves the complete CSV report. Correct the original data outside Audit, give the new file a new revision and run the check again. Once no findings remain, **Download reviewed values for Handover** saves Audit-review.json (up to 10,000 values and 8 MiB). Save the review history separately before closing or replacing it. It restores notes and decisions for reference. Reopen the source files to repeat a check.

### Continue after closing the tab

1. Select **Download results (CSV)**. The file includes every result, even rows hidden by filters.
2. Expand **Review history** at the bottom.
3. For a history without document links, clear **Save document links for all projects with the review history**. Back up the links for each project separately.
4. Select **Save history**.
5. Find `Audit-history.json` in Downloads. Keep this backup separate from files you send to the author.
6. Close the tab.
7. Open `Audit-Portable.html` again.
8. Expand **Review history**.
9. Under **Open history (JSON)** choose your saved file.
10. Check the project, revision, reason and timestamp. To rerun the check, select your original files again.

In the sample you can add a comment to C3, fill in **Reviewed by** and **Reason for the decision**, then select **Request corrections**. Check that the return appears in the history. Use the server for a verified decision. Share only authorized results with the author. Local history can include material from other projects.

## PDF tag check and document links

1. Open a Standard publication under **Check against a standard** or choose **PDF tag check** and load Standard rules there. Add one or more PDFs, choose a folder, or open a draft report from Hub or Handover. Audit also checks PDFs when you register a delivery, attach a document to a tag or choose the original for a document check. Files added before the rules are available wait in this tab. For regular checks, choose a folder and start the schedule if your browser supports folder access. Keep the tab open.
2. Check the project and the Standard revision. Search by document, tag or class. Choose **Review spelling** to find similar names that deviate from a class pattern. Open **Show in PDF** to compare the original text on the page. If the original is no longer available in the tab, select the same file again. Audit verifies its checksum.
3. Check each page under **Review pages**. Green marks match the rules. Red marks need attention. Yellow identifies the selected occurrence. Image-only pages use local English and Russian OCR. Compare similar letters and digits with the original. For a missed label, choose **Draw a box**, drag over one tag and verify the spelling and extraction pattern. Choose **Add to report**. The saved pattern helps find other labels in this publication without changing Standard. Mark each page as reviewed.
4. Enter the reviewer, accept valid tags, and choose **Review** to record individual decisions. For deviations, explain the error and reject the link or propose a valid spelling. A comment alone leaves a finding open. The original spelling stays visible. Add the document comment and save it. Save a draft as JSON to resume later. Keep the original PDF separately.
5. Download the **PDF** for the document system and the **Excel** workbook for filtering. Both show the current status. **Mark as checked** locks this revision and records the links in Audit. After checking you can download both reports again. Only exact matches accepted by the reviewer go to Handover. Export the separate register for 3D and Hub. Under **Document links**, import it in the matching project. Share reports and excerpts only with authorized recipients.

**Limits.** The panel accepts up to 128 MiB and 500 pages per PDF. Verify unsupported class rules and unreadable pages manually. Explain any manual checks in the document comment. OCR can miss labels, especially rotated or low-contrast text. Protected documents require an accessible copy. Source deliveries and field extraction have separate limits.

**Sharing.** A reviewed register can include the document history for its exact tags. Clear the option before export to omit excerpts and notes. The review history can include links from all your projects. Save it before switching tabs or projects. If the history exceeds 8 MiB, save each project's links separately and clear the history option. For a reconciliation, check the separate option to share links with Handover. Only model tags and model attributes are received from 3D. Start document review here with the original. Only matching tags are included. Save that register separately before replacing the calculation. Neither transfer includes the original PDFs.

## Reconcile records from several tables

Select **Reconciliation** for the following workflow.

1. Extract the archive and open **Audit-Portable.html** in Edge or Chrome. No installation or internet connection is needed.
2. Select the source and assignment tables in CSV or XLSX. For workbooks, check the sheet names. Check the scope and time, then select **Calculate**.
3. Select a group, filter by key and choose a row. **Open source cell** shows the original value. Use the return button or Escape to go back to that row.
4. Under **Download results**, choose **Row reconciliation (CSV)** for a readable copy. Import keys as text to keep leading zeros in a spreadsheet. The exchange files retain the original field names and include all rows.
5. Choose **Discuss this row**, enter a comment and select **Add locally**. Save the profile and history before closing or changing your inputs. Confirm that the files were downloaded. To continue, reopen the saved profile and the same inputs in the same order. Calculate again, restore any review choices, then choose **Discuss this row** and **Open history**.
6. To deliver a packet, use **Save packet** and open it in Handover. For direct transfer, use the complete Suite or place a verified Handover.html alongside Audit-Portable.html. Keep both windows open while exchanging comments.
7. When the source includes project, site, position, equipment, document, revision and tag, you can choose **Allow source links for this calculation** before sending it to Handover. Keep the three windows open. From EDWall, open the source and check the highlighted cell. **Original table fields** shows the unmodified row. Press Escape to return. Clear the checkbox to stop further visits from that window.
8. For a saved link, repeat the calculation with the same files, sheets, profile, scope, time and review choices. Allow links and select **Open a link from EDWall**. If a reference differs, select the original files or request a new link. The index limit is 32 MiB. You can send the calculation without links. Saved copies and links remain private and cannot be recalled.

**Extraction preview** uses JSON templates and registered originals. It supports JSON Pointer, UTF-8 text reports, XML with explicit namespaces, a named XLSX sheet with two header rows, and DOCX paragraphs and tables. PDF support is limited to simple PDF 1.4 pages with individually positioned ASCII text. There is no OCR. Check the preview against the original. Local preview notes last until you change the selection or repeat extraction. Use Server for independent review and approval.

Keep original files, project copies and downloads private. If a result looks wrong, verify the source and template version before using it.

Filter by distribution or key to see the **Filtered source subtotal**. It counts each matching source row once across all pages, even if the row has multiple assignments or none. Each unit has its own subtotal. **Full reconciliation** always covers all rows. Printing includes the current page of the table and both summaries when the filter has matches. Use **Row reconciliation (CSV)** to keep every row.

If a step fails, select **Review details for support** next to the message. Check the application version, reference, time, action and reason. **Save details as text** saves just this preview on your device. Nothing is sent automatically. Use the reference when contacting support. Keep documents and access details private.

OCR reads Cyrillic and Latin together. It outputs Latin tag codes, for example Р-101 becomes P-101. Check the source excerpt and the highlighted area, especially when the designation uses other Cyrillic characters. Selectable PDF text and published Standard rules keep their original spelling.

## Русский

### Проверка по стандарту

Распакуйте архив и откройте **Audit-Portable.html** в Edge или Chrome. Выберите **RU**. Работайте с копиями файлов. В разделе **Проверка по стандарту** откройте выгрузку опубликованной редакции из EDWall Standard в базовом формате (1.0.0) или формате EDWall 3D (1.1.0). Подходит XLSX или исходный архив ZIP с таблицами CSV. Выберите стадию проекта. Команда **Скачать шаблон столбцов** сохранит заголовки для этой редакции.

Откройте CSV или XLSX, в котором одному тегу оборудования соответствует одна строка. Для сохранения ведущих нулей записывайте теги как текст. Проверьте лист, столбцы тега и класса и соответствие свойств по коду или названию. Выделите для единиц отдельные столбцы, например POWER и POWER_unit. Уточните код проекта и редакцию реестра. За один раз можно проверить до 12 000 строк оборудования, 250 столбцов и 50 000 условий. Каждый файл должен быть не больше 32 МиБ.

**Проверка имён тегов.** Нажмите **Проверить реестр**, выберите **Требуют внимания** и введите `Tag` в поле поиска. Нажмите на адрес ячейки, чтобы открыть исходную строку. Для одного класса стандарт может задавать несколько шаблонов. Имя целиком должно соответствовать хотя бы одному из них. Даже без шаблона Audit отмечает пропуски, повторы, пробелы по краям и теги, сохранённые в Excel как числа. Если совпадений нет и хотя бы один шаблон программе неизвестен, правило остаётся открытым для ручной проверки.

Для проверки связанной ведомости раскройте **Сверить числовую характеристику с другим реестром**. Откройте второй реестр в CSV или XLSX. Выберите класс оборудования, числовое свойство и столбцы ссылки на тег, значения и единицы. У каждой ссылки должно быть одно соответствие в выбранном классе. Единицы должны совпадать точно. Строки сравнения попадут в отчёт. Для паспорта сохраняются только характеристики исходного реестра оборудования. Команда **Убрать связанный реестр** отключает проверку второй ведомости.

Нажмите **Проверить реестр** и выберите **Требуют внимания**. Откройте ячейку, добавьте и сохраните замечание. Если в реестре указан документ, сами изучите его содержание. Укажите проверяющего, выберите файл с соответствующим именем, добавьте комментарий и зафиксируйте проверку. Для неподдерживаемых правил нужна отдельная проверка. Учитываются только сопоставленные данные.

Укажите имя и основание решения. **Вернуть на исправление** сохранит полный отчёт в CSV. Исправьте исходные данные вне Audit, присвойте файлу новую редакцию и повторите проверку. После устранения замечаний нажмите **Скачать проверенные данные для Handover**. В файл Audit-review.json помещается до 10 000 значений и 8 МиБ. До закрытия вкладки сохраните историю отдельно. Из неё можно восстановить замечания и решения. Для новой проверки понадобятся исходные файлы.

### Как продолжить работу после закрытия

1. Нажмите **Скачать результаты (CSV)**. Файл содержит все строки проверки, включая скрытые фильтром.
2. Разверните **История проверки** внизу страницы.
3. Если сохраняете историю без связей с документами, снимите флажок **Сохранить в истории связи с документами всех проектов**. Сохраните нужные связи отдельно для каждого проекта.
4. Нажмите **Сохранить историю**.
5. Найдите в загрузках `Audit-history.json`. Храните свою резервную копию отдельно от файлов для автора.
6. Закройте вкладку.
7. Снова откройте `Audit-Portable.html`.
8. Разверните **История проверки**.
9. В поле **Открыть историю (JSON)** выберите сохранённый файл.
10. Сверьте проект, редакцию, основание и время записи. Для повторной проверки заново выберите исходные файлы.

В учебном примере можно добавить замечание к C3 и нажать **Вернуть на исправление** после заполнения полей **Кто проверил** и **Основание решения**. В истории появится запись «Возвращено на исправление». Для именного решения нужен сервер. Автору передавайте только разрешённые сведения. В локальной истории могут быть материалы других проектов.

### Теги в PDF и связи с документами

1. Откройте публикацию Standard в разделе **Проверка по стандарту** или выберите **Теги в PDF** и загрузите правила там. Добавьте PDF, выберите папку или откройте черновой отчёт из Hub или Handover. Audit также проверяет PDF при регистрации поставки, привязке файла к тегу и выборе оригинала для проверки документа. До загрузки правил файлы ожидают в открытой вкладке. Если браузер поддерживает доступ к папке, для повторных проверок включите расписание и оставьте вкладку открытой.
2. Сверьте проект и редакцию Standard. Найдите документ, тег или класс. Фильтр **Проверить написание** покажет обозначения, похожие на теги, но нарушающие маску класса. Выберите **Показать в PDF** и сравните написание с оригиналом на указанной странице. Если оригинала во вкладке уже нет, выберите тот же файл. Audit сверит контрольную сумму.
3. Нажмите **Просмотреть страницы**. Зелёным выделены совпадения, красным — отклонения, жёлтым — выбранный тег. На страницах без текста работает локальное распознавание на русском и английском. Сверьте с оригиналом похожие буквы и цифры. Для пропуска нажмите **Обвести тег**, выделите одно обозначение, сверьте текст и маску, нажмите **Добавить в отчёт**. Сохранённая маска помогает найти похожие обозначения в этой публикации. Правила Standard не меняются. На каждой странице нажмите **Страница просмотрена**.
4. Укажите проверяющего. Нажмите **Принять валидные теги**. Для отдельного решения нажмите **Проверить**. Объясните каждое нарушение и отклоните связь или предложите правильное написание. Одно замечание оставляет вопрос открытым. Исходное написание сохраняется. Добавьте и сохраните комментарий к документу. Для продолжения работы позже сохраните черновик в JSON. Храните исходный PDF отдельно.
5. Скачайте **PDF** для СТДО и **Excel** для отбора замечаний. Оба файла показывают текущий статус. Нажмите **Проверен**, чтобы зафиксировать редакцию и внести связи в Audit. После этого можно повторно скачать оба отчёта. Для Handover есть отдельная выгрузка принятых точных совпадений. Для 3D и Hub сохраните полный реестр и импортируйте его в нужный проект в разделе **Связи с документами**. Передавайте отчёты и фрагменты только уполномоченным получателям.

**Ограничения.** Панель принимает PDF до 128 МиБ и 500 страниц. Нечитаемые страницы и неподдерживаемые маски проверьте вручную и опишите результат в комментарии к документу. OCR может пропускать повёрнутые или плохо различимые обозначения. Для защищённого файла понадобится доступная копия. У регистрации поставок и извлечения полей свои ограничения.

**Передача.** В проверенные данные для Handover можно включить историю связей для точных совпадений тегов. Чтобы исключить фрагменты и замечания, снимите флажок перед выгрузкой. История проверки может включать связи всех ваших проектов. Сохраните её перед сменой вкладки или проекта. Если история превышает 8 МиБ, выгрузите реестр каждого проекта отдельно и снимите флажок сохранения связей в истории. Для сверки таблиц включите передачу связей в Handover отдельно. Из 3D приходят только теги и атрибуты модели. Начните проверку документа здесь с загрузки оригинала. Программа передаёт связи только для совпадающих тегов. Перед новым расчётом сохраните этот реестр отдельно. Оригиналы PDF в выгрузки не входят.

### Сверка записей из нескольких таблиц

Откройте раздел сверки для работы с несколькими таблицами.

1. Распакуйте архив и откройте **Audit-Portable.html** в Edge или Chrome. Установка и подключение к интернету не требуются.
2. Выберите исходную таблицу и таблицу назначений в формате CSV или XLSX. Проверьте названия листов, область и время. Нажмите **Рассчитать**.
3. Выберите группу, отфильтруйте строки по ключу и нажмите на нужную строку. Команда **Открыть исходную ячейку** покажет значение в оригинале. Вернитесь к той же строке кнопкой возврата или клавишей Escape.
4. В разделе **Скачать результаты** выберите **Сверка строк (CSV)** для чтения. Чтобы сохранить ведущие нули, импортируйте ключи в электронную таблицу как текст. Файлы для обмена сохраняют исходные названия полей и содержат все строки.
5. Нажмите **Обсудить строку**, введите текст и выберите **Добавить локально**. Перед закрытием или сменой исходных данных сохраните профиль и историю. Проверьте, что файлы скачаны. Для продолжения откройте сохранённый профиль и те же файлы в прежнем порядке. Повторите расчёт и прежний выбор при проверке. Нажмите **Обсудить строку**, затем **Открыть историю**.
6. Выберите **Сохранить пакет** и откройте его в Handover. Для прямой передачи используйте полный комплект Suite или положите проверенный Handover.html рядом с Audit-Portable.html. Во время обмена комментариями оставьте оба окна открытыми.
7. Если в таблице указаны проект, площадка, позиция, экземпляр оборудования, документ, редакция и тег, перед отправкой в Handover можно выбрать **Разрешить переходы к источникам этой сверки**. Оставьте три окна открытыми. Из EDWall перейдите к источнику и сверьте выделенную ячейку. Раздел **Исходные поля таблицы** показывает строку без изменений. Для возврата нажмите Escape. Снимите отметку, чтобы запретить новые переходы из этого окна.
8. Для сохранённой ссылки повторите расчёт с теми же файлами, листами, профилем, областью, временем и отметками проверки. Разрешите переходы и выберите **Открыть ссылку из EDWall**. При несовпадении сведений выберите исходные файлы или запросите новую ссылку. Указатель ограничен 32 МиБ. Сверку можно отправить без ссылок. Храните копии и ссылки в защищённом месте. Сохранённые файлы отозвать нельзя.

Для предпросмотра извлечения зарегистрируйте оригинал и выберите шаблон JSON. Поддерживаются JSON Pointer, текстовые отчёты UTF-8, XML с явно заданными пространствами имён, именованный лист XLSX с двумя строками заголовков, абзацы и таблицы DOCX. Для PDF 1.4 поддерживается только простой текст ASCII с явно заданными позициями. Сканированные страницы не распознаются. Сверьте результат с оригиналом. Ручные отметки в предпросмотре остаются в текущем окне до смены выбора или повторного извлечения. Для независимого согласования нужен Server.

Храните оригиналы, копии проекта и выгрузки в защищённом месте. Если результат вызывает сомнения, проверьте исходный документ и версию шаблона.

Выберите распределение или введите ключ. **Сумма исходных значений по фильтру** учитывает каждую подходящую строку один раз по всем страницам, даже если у неё несколько назначений или нет ни одного. Для каждой единицы показана отдельная сумма. **Вся сверка** сохраняет итоги по всем строкам. Печать включает текущую страницу таблицы и обе сводки, если под фильтр попали строки. Чтобы сохранить все строки, выберите **Сверка строк (CSV)**.

При ошибке выберите **Проверить сведения для поддержки** рядом с сообщением. Сверьте версию приложения, номер обращения, время, действие и причину. Команда **Сохранить сведения в текстовый файл** сохранит на устройстве только показанный текст. Автоматической отправки нет. При обращении в поддержку укажите номер. Храните документы и данные для входа в защищённом месте.

OCR читает кириллицу и латиницу вместе и выводит теги латиницей. Например, в обозначении «Р-101» кириллическая «Р» становится латинской «P». Сверяйте результат с исходным фрагментом и подсветкой, особенно если в обозначении есть другие кириллические буквы. Написание в текстовом слое PDF и правила Standard сохраняются.
