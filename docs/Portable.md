# EDWall Audit Portable

## Check against a standard

Extract the ZIP and open **Audit-Portable.html** in Edge or Chrome. Work on copies. Under **Check against a standard**, open a published EDWall Standard export in the basic format (1.0.0) or the EDWall 3D format (1.1.0) (XLSX or the original ZIP with CSV tables). Select the project stage. **Download column template** gives you headings for this publication.

Load your CSV or XLSX with one row per equipment tag. Preserve leading zeros by formatting tags as text. Select the worksheet and verify the tag and class columns. Match properties by code or name. Put units in separate columns, such as POWER and POWER_unit. Check the project identifier and enter a register revision. Limits per review are 32 MiB per file, 2,000 equipment rows, 250 columns and 50,000 checks.

**Checking tag names.** Select **Check register**, choose **Needs attention** and enter `Tag` in the search box. Open the cell address to inspect the original row. A class can have several naming patterns. The full name must match at least one. If the standard has no pattern for that class, Audit still checks for missing or duplicate tags, extra spaces at either end and numeric Excel cells. If no pattern matches and Audit cannot interpret one of them, the rule stays open for manual review.

To verify a related schedule, expand **Compare a numeric property with another register**. Load a second register (CSV or XLSX), select an equipment class, a numeric property and the reference, value and unit columns. Each reference must match a single tag of the selected class. Units must match exactly. All comparison rows go into the report. Only the original equipment properties go into the passport. Choose **Remove related register** to clear that input.

Select **Check register**. Use **Needs attention** to review findings. Open a cell, enter a comment and save it. For a document reference, inspect the original yourself. Enter the reviewer, select the matching file and record the check with a comment. Unknown rules require manual review. The check covers mapped data only.

Enter a name and reason. **Request corrections** saves the complete CSV report. Correct the original data outside Audit, give the new file a new revision and run the check again. Once no findings remain, **Download reviewed values for Handover** saves Audit-review.json (up to 10,000 values and 8 MiB). Save the review history separately before closing or replacing it. It restores notes and decisions for reference. Reopen the source files to repeat a check.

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

## Русский

### Проверка по стандарту

Распакуйте архив и откройте **Audit-Portable.html** в Edge или Chrome. Выберите **RU**. Работайте с копиями файлов. В разделе **Проверка по стандарту** откройте выгрузку опубликованной редакции из EDWall Standard в базовом формате (1.0.0) или формате EDWall 3D (1.1.0). Подходит XLSX или исходный архив ZIP с таблицами CSV. Выберите стадию проекта. Команда **Скачать шаблон столбцов** сохранит заголовки для этой редакции.

Откройте CSV или XLSX, в котором одному тегу оборудования соответствует одна строка. Для сохранения ведущих нулей записывайте теги как текст. Проверьте лист, столбцы тега и класса и соответствие свойств по коду или названию. Выделите для единиц отдельные столбцы, например POWER и POWER_unit. Уточните код проекта и редакцию реестра. За один раз можно проверить до 2 000 строк оборудования, 250 столбцов и 50 000 условий. Каждый файл должен быть не больше 32 МиБ.

**Проверка имён тегов.** Нажмите **Проверить реестр**, выберите **Требуют внимания** и введите `Tag` в поле поиска. Нажмите на адрес ячейки, чтобы открыть исходную строку. Для одного класса стандарт может задавать несколько шаблонов. Имя целиком должно соответствовать хотя бы одному из них. Даже без шаблона Audit отмечает пропуски, повторы, пробелы по краям и теги, сохранённые в Excel как числа. Если совпадений нет и хотя бы один шаблон программе неизвестен, правило остаётся открытым для ручной проверки.

Для проверки связанной ведомости раскройте **Сверить числовую характеристику с другим реестром**. Откройте второй реестр в CSV или XLSX. Выберите класс оборудования, числовое свойство и столбцы ссылки на тег, значения и единицы. У каждой ссылки должно быть одно соответствие в выбранном классе. Единицы должны совпадать точно. Строки сравнения попадут в отчёт. Для паспорта сохраняются только характеристики исходного реестра оборудования. Команда **Убрать связанный реестр** отключает проверку второй ведомости.

Нажмите **Проверить реестр** и выберите **Требуют внимания**. Откройте ячейку, добавьте и сохраните замечание. Если в реестре указан документ, сами изучите его содержание. Укажите проверяющего, выберите файл с соответствующим именем, добавьте комментарий и зафиксируйте проверку. Для неподдерживаемых правил нужна отдельная проверка. Учитываются только сопоставленные данные.

Укажите имя и основание решения. **Вернуть на исправление** сохранит полный отчёт в CSV. Исправьте исходные данные вне Audit, присвойте файлу новую редакцию и повторите проверку. После устранения замечаний нажмите **Скачать проверенные данные для Handover**. В файл Audit-review.json помещается до 10 000 значений и 8 МиБ. До закрытия вкладки сохраните историю отдельно. Из неё можно восстановить замечания и решения. Для новой проверки понадобятся исходные файлы.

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
