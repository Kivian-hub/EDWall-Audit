# EDWall Audit

**Alpha build for testing.** This repository contains the source code and development releases. This version is not intended for production use. Use only approved synthetic data.

[Test distributions for workstations](https://github.com/Kivian-hub/EDWall-Audit-Test/releases/latest) · [IT review](SECURITY.md)

[Portable ZIP](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v0.1.0-rc.8/EDWall-Audit-Portable-0.1.0rc8.zip) · [Server and Python packages](https://github.com/Kivian-hub/EDWall-Audit/releases/latest) · [Русский](#русский)

When a total looks wrong, select the row to see which records contributed to it. Audit keeps the source files and their revisions so a reviewer can trace a value back to the document or spreadsheet cell.

## Quickstart

Extract the Portable ZIP and open `Audit-Portable.html` in Edge or Chrome. To send results directly to Handover, use the [complete Suite](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v0.3.5/EDWall-Hub-0.3.5-Portable-Suite.zip).

1. Select the input files. For each workbook, choose the sheet beside its file name. Audit selects the sheet automatically when there is only one.
2. Calculate the reconciliation. Select a row to inspect its sources. If you reuse a saved profile with several assignment files, keep them in the original order.
3. Download the details as CSV or select **Send to Handover**. The transfer includes the entire reconciliation even if you filtered the view.
4. Keep both tabs open to discuss discrepancies. Save the packet and history before you close either tab.

Use **Save project copy** to move original documents and inventories together. Treat the copy as private. On the receiving device, choose **Open project copy**.

## Reviewing a publication

![Jobs in Audit Server](docs/images/audit-jobs-light.png)

Portable lets you inspect and discuss the calculation. For a formal decision, install the two wheels in the Server ZIP using the enclosed instructions. An author submits the requirements and observations. A different account reviews the sources, records a reason and publishes the approved values for Handover. A receipt alone cannot authorize an issue to the customer.

Scanned PDFs require manual review. Audit does not perform OCR.

## Русский

**Альфа-версия для тестирования.** Здесь опубликованы исходный код и сборки для разработчиков. Эта версия не предназначена для промышленной эксплуатации. Используйте только согласованные учебные данные.

[Дистрибутивы Test для рабочего места](https://github.com/Kivian-hub/EDWall-Audit-Test/releases/latest) · [Проверка ИТ](SECURITY.md)

[Скачайте Portable](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v0.1.0-rc.8/EDWall-Audit-Portable-0.1.0rc8.zip), распакуйте архив и откройте `Audit-Portable.html` в Edge или Chrome. Выберите лист рядом с каждой книгой Excel. Если лист один, Audit выберет его сам. При повторном расчёте с сохранённым профилем оставьте файлы в прежнем порядке.

Выберите строку результата, чтобы проверить исходные значения. Команда «Передать в Handover» отправит все строки, даже если часть из них скрыта фильтром. Сохраните пакет и историю обсуждения до закрытия вкладок. Для официального согласования в Server нужны отдельные учётные записи автора и проверяющего.

Для сканированных документов потребуется ручная проверка. Audit не распознаёт текст на изображениях.
