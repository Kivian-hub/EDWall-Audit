# EDWall Audit

[Русский](#русский) · [Help](SUPPORT.md) · [Releases](https://github.com/Kivian-hub/EDWall-Audit/releases/latest)

An order for €12.34 shows up as €24.68 after you join two spreadsheets. Which number should you use? Audit shows the original amount, the matches that doubled it and the exact cell to check.

**[Download Audit Portable (ZIP)](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/EDWall-Audit-Portable.zip)**

**This is an early alpha version of the product, tested on synthetic data.** Portable works offline in Edge or Chrome without an installer, Python or a server.

## Quickstart

1. Extract the ZIP and open `Audit-Portable.html`. Save the two example files below as CSV. On GitHub, open each file and choose **Download raw file**.
2. Under **Source**, select [Orders.csv](examples/Orders.csv). Under **Assignments**, select [Teams.csv](examples/Teams.csv). Leave the other fields as they are and click **Calculate**.
3. Select **Ambiguous** and open row `001`. Two teams, North and West, match that order. The original amount is €12.34. The joined rows add up to €24.68.
4. Choose **Open source cell** to check `Orders.csv`, cell B2. Press **Esc** to return. Confirm who should receive the cost before assigning it.

![Order 001 matches two teams. Audit shows the source amount and the joined amount side by side](docs/images/audit-portable-atlas.png)

[See the original cell](docs/images/source-en.png) · [Use your own CSV or Excel files](docs/Portable.md)

For Excel files, check which sheet is selected. Keep assignment files in the same order when reusing a saved profile. A filter changes the visible rows. **Send to Handover** includes the whole calculation, so check all rows before sharing. Save the packet and discussion before closing the tabs.

## Which download do I need?

- **Review a calculation locally** — use Portable above. Scanned pages need manual review. Audit does not read text from images.
- **Discuss the results with a recipient** — [download the complete suite](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip) and open `EDWall.html`. You can also save a packet and open it in [Handover](https://github.com/Kivian-hub/EDWall-Handover).
- **Record an independent decision** — the [Python package](https://github.com/Kivian-hub/EDWall-Audit/releases/latest) needs Python 3.12 or later and separate access to `edwall-contracts==0.1.4`. The public download alone cannot run the server. [Installation](TEST-INPUTS.md#installation-for-a-clean-checkout) · [Review process](docs/Review.md) · [Package exchange](docs/Exchange.md)

[Checksums](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/SHA256SUMS.txt) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)

## Русский

В заказе указано 12,34 евро. После объединения двух таблиц получилось 24,68. В Audit можно увидеть, откуда взялась вторая сумма, и открыть исходную ячейку.

**[Скачать Audit Portable (ZIP)](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/EDWall-Audit-Portable.zip)**

**Ранняя альфа-версия продукта, протестированная на синтетических данных.** Для работы без интернета достаточно Edge или Chrome. Установка, Python и сервер не нужны.

### Проверьте сумму в примере

1. Распакуйте архив, откройте `Audit-Portable.html` и выберите **RU**. Скачайте [Orders.csv](examples/Orders.csv) и [Teams.csv](examples/Teams.csv). На странице каждого файла нажмите **Download raw file**.
2. В поле **Исходные CSV или XLSX** выберите `Orders.csv`, в поле **Назначения CSV или XLSX** — `Teams.csv`. Остальные поля оставьте как есть. Нажмите **Рассчитать**.
3. Нажмите **Спорно** и выберите строку `001`. К заказу подошли сразу два исполнителя, North и West. При объединении таблиц сумма 12,34 евро попала в расчёт дважды.
4. Нажмите **Открыть исходную ячейку**. В ячейке B2 файла `Orders.csv` вы увидите исходные 12,34 евро. Нажмите **Esc**, чтобы вернуться. Прежде чем распределять затраты, уточните исполнителя.

![Для заказа 001 найдены два назначения. В таблице видны исходная сумма и сумма после соединения](docs/images/audit-portable-eims.png)

[Как выглядит исходная ячейка](docs/images/source-ru.png) · [Работа с файлами](docs/Portable.md)

В книгах Excel проверьте выбранный лист. Если загружаете сохранённый профиль, оставьте файлы назначений в прежнем порядке. При работе со сканами сверяйте текст вручную. Распознавания текста на изображениях в Audit нет.

Для обсуждения скачайте [комплект приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip) и откройте `EDWall.html`. Команда **Передать в Handover** отправляет весь расчёт, включая скрытые фильтром строки. До закрытия вкладок сохраните пакет и историю обсуждения.

Для [согласования](docs/Review.md) нужны отдельные учётные записи автора и проверяющего. [Серверный пакет](https://github.com/Kivian-hub/EDWall-Audit/releases/latest) требует Python 3.12 или новее и отдельного доступа к `edwall-contracts==0.1.4`. В публичную поставку эта зависимость не входит.

[Обмен пакетами](docs/Exchange.md#русский) · [Контрольные суммы](https://github.com/Kivian-hub/EDWall-Audit/releases/latest/download/SHA256SUMS.txt) · [Помощь](SUPPORT.md)
