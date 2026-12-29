# EDWall Audit

**This is an early alpha version of the product, tested on synthetic data.**

[Portable ZIP](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/EDWall-Audit-Portable.zip) · [IT review](SECURITY.md) · [Server package for Python](https://github.com/Kivian-hub/EDWall-Audit/releases/latest) · [Русский](#русский)

When a total looks wrong, select the row to see which records contributed to it. Audit keeps the source files and their revisions so a reviewer can trace a value back to the document or spreadsheet cell.

## Quickstart

Extract the Portable ZIP and open `Audit-Portable.html` in Edge or Chrome. To send results directly to Handover, use the [complete Suite](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip).

1. Select the input files. For each workbook, choose the sheet beside its file name. Audit selects the sheet automatically when there is only one.
2. Calculate the reconciliation. Filter by distribution or key to see the original amounts summed across all matching rows, separately for each unit. Select a row to inspect its sources. If you reuse a saved profile with several assignment files, keep them in the original order.
3. Download the details as CSV or select **Send to Handover**. The transfer includes the entire reconciliation even if you filtered the view.
4. Keep both tabs open to discuss discrepancies. Save the packet and history before you close either tab.

Use **Save project copy** to move original documents and inventories together. Treat the copy as private. On the receiving device, choose **Open project copy**.

![Filtered source contributions](docs/images/audit-portable-atlas.png)

## Reviewing a publication

![Jobs in Audit Server](docs/images/audit-jobs-light.png)

Portable lets you inspect and discuss the calculation. For a formal decision, use Audit Server. Install the Audit wheel with Python 3.12 or later and a separately authorized copy of edwall-contracts 0.1.4. See [installation](TEST-INPUTS.md#installation-for-a-clean-checkout) and [review instructions](docs/Review.md). Portable works without these packages. An author submits the requirements and observations. A different account reviews the sources, records a reason and publishes the approved values for Handover. A receipt alone cannot authorize an issue to the customer.

In **Package exchange**, an author selects **Incoming** or **Outgoing**, chooses the original JSON package and previews the records and limitations. **Register package** keeps the original and the receipt together. If a reply is lost, refresh the journal or retry the same file. If this revision already has different contents, check the original or request a new revision. For model links, register the matching model facts first. Outgoing files and returns for correction are available only with training data. Registration leaves decisions unchanged.

Scanned PDFs require manual review. Audit does not perform OCR.

## Русский

**Ранняя альфа-версия продукта, протестированная на синтетических данных.**

[Проверка ИТ](SECURITY.md) · [Серверный пакет Python](https://github.com/Kivian-hub/EDWall-Audit/releases/latest)

[Скачайте Portable](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/EDWall-Audit-Portable.zip), распакуйте архив и откройте `Audit-Portable.html` в Edge или Chrome. Выберите лист рядом с каждой книгой Excel. Если лист один, Audit выберет его сам. При повторном расчёте с сохранённым профилем оставьте файлы в прежнем порядке.

В фильтре по распределению или ключу видна сумма исходных значений всех подходящих строк отдельно по каждой единице. Выберите строку результата, чтобы проверить её источник. Команда «Передать в Handover» отправит все строки, даже если часть из них скрыта фильтром. Сохраните пакет и историю обсуждения до закрытия вкладок. Для согласования в Server нужны отдельные учётные записи автора и проверяющего. Установите пакет Audit для Python 3.12 или новее и отдельно полученный пакет edwall-contracts 0.1.4 из разрешённого источника. [Инструкция по согласованию](docs/Review.md). В Portable оба пакета не требуются.

![Вклады исходных строк](docs/images/audit-portable-eims.png)

В разделе «Обмен пакетами» автор выбирает «Входящие» или «Исходящие», открывает исходный пакет в формате JSON и проверяет записи и ограничения на предпросмотре. Команда «Зарегистрировать пакет» сохраняет оригинал и квитанцию. Если ответ потерян, обновите журнал или повторно передайте тот же файл. Если под этой ревизией уже записаны другие данные, проверьте оригинал или запросите новую ревизию. Перед связями с моделью зарегистрируйте данные соответствующей модели. Исходящие файлы и возвраты на исправление доступны только в учебном режиме. Принятые решения сохраняются без изменений.

Для сканированных документов потребуется ручная проверка. Audit не распознаёт текст на изображениях.
