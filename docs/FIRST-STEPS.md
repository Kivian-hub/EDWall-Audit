# EDWall Audit · Первый запуск / First steps

[Русский](#ru) · [English](#en) · [Все версии / All downloads](DOWNLOADS.md) · [Windows & Portable v2027.01.02.2](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v2027.01.02.2)

<a id="ru"></a>

## Найдите ошибку в реестре

Загрузите опубликованные требования и ведомость поставщика. Например, найдите пропуск мощности двигателя M-102 и укажите автору исходную ячейку. Результат проверки можно вернуть поставщику.

### Первая задача в Portable

1. Скачайте [архив Portable](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v2027.01.02.2/EDWall-Audit-Portable.zip).
2. В Проводнике нажмите **Извлечь все**.
3. Выберите новую папку с правом записи.
4. Откройте `Audit-Portable.html` в Microsoft Edge.
5. Выберите русский язык.
6. Нажмите **Открыть учебный реестр**.
7. Нажмите **Проверить реестр**.
8. Выберите **Требуют внимания**.
9. Нажмите **C3** в строке M-102.
10. Сверьте значение исходной строки с требованием в таблице.

У M-102 не заполнена мощность в C3. Для четырёх строк получены пять успешных проверок и три замечания. В C4 проверьте единицу мощности, в E5 — предел напряжения.

![У M-102 не заполнена мощность в C3. Для четырёх строк получены пять успешных проверок и три замечания. В C4 проверьте единицу мощности, в E5 — предел напряжения.](images/windows-practice-ru.png)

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

Сохраните отчёт и исходную ведомость раздельно. Для повтора откройте те же требования и ту же редакцию ведомости. Передайте автору отчёт с адресом ячейки. После ответа повторите проверку новой редакции. В Handover направляйте только принятые совпадения. В архиве Readers откройте tools/register_reader.html. Выберите tools/examples/Example.json для исправного реестра или Duplicate.json для проверки повтора. Для проверки листов служит tools/sheets_reader.html.

### [Windows x64](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v2027.01.02.2/EDWall-Audit-Server-Windows.zip)

Для администратора сборки с папкой Projects доступна [инструкция по созданию локального учебного проекта](../tools/windows/README.md). В указанном выпуске доступен запуск читателя.

1. Распакуйте весь архив сервера в папку с правом записи.
2. Откройте `EDWall-Audit/Start.cmd`.
3. Задайте отдельный учебный пароль длиной от 12 символов.
4. Повторите пароль.
5. Войдите как `reader`.
6. Оставьте окно запуска открытым. Откроется пустой проект North. У читателя нет прав загружать реестр. Для упражнения с C3 воспользуйтесь Portable.
7. После работы нажмите **Ctrl+C** в окне запуска. Сохраните папку `%LOCALAPPDATA%\EDWall\Audit\Training`.

### [Все пять приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip)

1. Распакуйте EDWall-Portable.zip в отдельную папку.
2. Откройте EDWall.html рядом с папкой Apps.
3. Нажмите **Подключить папку Apps**.
4. В окне выбора укажите соседнюю папку Apps. Проверьте, что найдены четыре приложения.
5. Откройте нужное приложение из Hub. Если доступна только **Проверить копию папки**, повторите проверку после каждого изменения.

Audit.html и Standard.html в корне открывают примеры. Не переименовывайте папки в Apps. У Audit имя папки rc8 сохранено для переходов из 3D. Само приложение в этом комплекте имеет версию rc10.

### Если что-то пошло не так

Если виден текст страницы, выберите **Открыть с помощью → Microsoft Edge**. Если файл не найден, распакуйте весь архив заново. Проверьте **Загрузки** через **Ctrl+J**. При отказе в доступе сообщите администратору проект и редакцию. Пароль или ключ не пересылайте.

### Совместная проверка и обновление

Portable работает без сети после скачивания. Для именного решения нужен доступ к серверу организации. Передайте разрешённый файл через согласованный канал. Получатель входит под своим именем, сверяет проект и редакцию, возвращает квитанцию и отдельное решение. Сохраните их вместе с исходной редакцией. Отзыв серверных прав не удаляет скачанные копии.

Перед обновлением закройте приложение. Скопируйте рабочие данные отдельно. Распакуйте новую версию в другую папку. Откройте копию и сверьте знакомый тег, редакцию и вложение. Сохраните прежнюю версию для возврата. Чтобы удалить Portable, удалите только папку программы после проверки копии.

[Администратору](Assigned-registers.md) · [Разработчику](../CONTRIBUTING.md)

<a id="en"></a>

## Trace a finding to its source

Compare a supplier register with the published standard. Find the missing power value for motor M-102 and show the supplier which cell needs attention.

### First task in Portable

1. Download the [Portable ZIP](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v2027.01.02.2/EDWall-Audit-Portable.zip).
2. In File Explorer, choose **Extract All**.
3. Choose a new writable folder.
4. Open `Audit-Portable.html` in Microsoft Edge.
5. Select **Try a sample register**.
6. Select **Check register**.
7. Filter by **Needs attention**.
8. Select **C3** on the M-102 row.
9. Compare the original row with the requirement in the results table.

The power value for M-102 is missing in C3. Four rows give five passes and three findings. Check the power unit in C4 and the voltage limit in E5.

![The power value for M-102 is missing in C3. Four rows give five passes and three findings. Check the power unit in C4 and the voltage limit in E5.](images/windows-practice-en.png)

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

Keep the report separate from the source workbook. Reopen the same standard and register revision to repeat the check. Send the author the report with the cell reference. Recheck the new revision after their reply. Only accepted matches belong in Handover. In Readers, open tools/register_reader.html. Choose tools/examples/Example.json for a valid register or Duplicate.json to see a duplicate. Open tools/sheets_reader.html for sheet exports.

### [Windows x64](https://github.com/Kivian-hub/EDWall-Audit/releases/download/v2027.01.02.2/EDWall-Audit-Server-Windows.zip)

Administrators using a build with a Projects folder can [set up a local training project](../tools/windows/README.md). The linked release starts with a reader account.

1. Extract the server ZIP to a writable folder.
2. Open `EDWall-Audit/Start.cmd`.
3. Choose a training password of at least 12 characters.
4. Repeat the password.
5. Sign in as `reader`.
6. Leave the launch window open. North opens with empty registers. The reader cannot upload a workbook. Use Portable for the C3 exercise.
7. When finished, press **Ctrl+C** in that window. Keep the `%LOCALAPPDATA%\EDWall\Audit\Training` folder.

### [All five applications](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip)

1. Extract EDWall-Portable.zip to a separate folder.
2. Open EDWall.html beside Apps.
3. Select **Connect Apps folder**.
4. Choose the adjacent Apps folder. Check that all four applications appear.
5. Open an application from Hub. If only **Check a folder copy** is available, repeat the check after any changes.

Audit.html and Standard.html at the top level are examples. Keep the Apps folder names intact. The rc8 folder name preserves the link from 3D. The bundled Audit application is rc10.

### Troubleshooting

If the file opens as text, choose **Open with → Microsoft Edge**. For missing files extract the full ZIP again. Check **Downloads** with **Ctrl+J**. If access is denied, tell your administrator the project and revision. Keep passwords and keys private.

### Review and updates

Portable works offline after download. Named decisions require access to your organization’s server. Use the approved channel to send the permitted file. The recipient signs in, checks the project and revision, and returns a receipt and a separate decision. Keep both with the source revision. Revoking server access cannot recall downloaded copies.

Close the app before updating. Back up working data separately. Extract the new version to a different folder. Open a copy and check a known tag, revision and attachment. Keep the original version for recovery. To uninstall Portable, remove only the program folder after checking the backup.

[Administration](Assigned-registers.md) · [Development](../CONTRIBUTING.md)

---

## Linux · v2027.01.02.1

**v2027.01.02.1 · Linux PC · Edge or Chrome · Training data only**

1. Open Audit-Portable.html for a sample. Load the published standard and register, map the tag, class and properties, then run the check. Trace exceptions to the original cell or document page.
2. For named reviews install the included wheel in a clean Python 3.12+ environment with `python -m pip install --no-index ./edwall_audit-0.1.0rc10-py3-none-any.whl`. Run `python -m tectum.audit.web --help` for project and scope settings.
3. Route findings to the author. A different reviewer must check the revised source before releasing accepted matches to Handover. For a supply dossier use Hub supply delivery and the corresponding Handover output.
4. In the Readers archive open tools/register_reader.html. For the Handover to Hub register check, use Example.json and Equipment.json from tools/examples. Both should pass. Duplicate.json and Missing revision.json demonstrate rejection. Format.json describes the format. Open tools/sheets_reader.html to inspect a sheet export from Audit. These viewers do not approve records.

Keep original files and work in a new folder. Before installing, compare each download with SHA256SUMS.txt from the same release. If your administrator has already started the server, open the supplied address in your browser. Use your own account. The exchange checks are included.

## Первые шаги

**v2027.01.02.1 · ПК с Linux · Edge или Chrome · Учебные данные**

1. Для знакомства откройте `Audit-Portable.html` из архива Portable, выберите RU и учебный пример. Для своего проекта загрузите опубликованный стандарт и реестр. Сопоставьте столбцы тега, класса и свойств. Нажмите **Проверить реестр** и выберите **Требуют внимания**.
2. Сверьте значение с исходной ячейкой или страницей документа. Для скана проверьте обозначение по оригиналу. Регистрацию сведений по документам начинайте здесь. Для модели принимайте только разрешённые теги и атрибуты.
3. Для независимой проверки нужен сервер. Установите wheel в чистую среду Python 3.12 или новее командой `python -m pip install --no-index ./edwall_audit-0.1.0rc10-py3-none-any.whl`. Выполните `python -m tectum.audit.web --help` для выбора базы, проекта и области. Используйте разные учётные записи проверяющего и автора.
4. Выдайте адресное замечание. После ответа автора проверьте новую редакцию и зафиксируйте решение. Для поставок выберите выдачу Hub и соответствующий файл Handover. В Handover передавайте только принятые совпадения завершённой проверки.
5. Распакуйте архив Readers и откройте `tools/register_reader.html`. В поле «Файл реестра» выберите из папки `tools/examples` сначала Example.json, затем Equipment.json. Оба реестра для передачи из Handover в Hub проходят проверку. Duplicate.json показывает повтор, а Missing revision.json — пропущенную редакцию. Format.json описывает структуру. Для листов откройте `tools/sheets_reader.html` и выберите выгрузку Audit. По ссылкам на листы нельзя подтвердить пустоту ячеек O и P. Для этого нужны данные книги. Решения остаются в Audit.

Сохраните оригиналы, работайте в новой папке. Если сервер уже развёрнут, откройте адрес от администратора и используйте свою учётную запись. Проверки обмена встроены. При самостоятельной установке скачайте файлы одного выпуска и проверьте их командой `sha256sum -c SHA256SUMS.txt`. Для полной проверки в каталоге должны быть все файлы из описи.

## Spatial Studio

In the comparison, select a finding and check the original sheet or PDF fragment. After changing a filter, select the item again before issuing a finding. Under **Model properties**, search by name or value. Saving a comparison retains every property. Links for 3D are available only for a confirmed release with matching documents.

В сверке откройте расхождение и проверьте исходный лист или фрагмент PDF. После смены фильтра заново выберите запись перед выдачей замечания. В разделе **Свойства модели** ищите по названию или значению. В файл сверки входят все свойства. Связи для 3D можно сохранить, когда есть выпуск и совпадающие документы.

## Releases · Выпуски

[Standard](https://github.com/Kivian-hub/EDWall-Standard/releases/tag/v2027.01.02.1) · [Audit](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v2027.01.02.1) · [3D](https://github.com/Kivian-hub/EDWall-3D/releases/tag/v2027.01.02.1) · [Handover](https://github.com/Kivian-hub/EDWall-Handover/releases/tag/v2027.01.02.1) · [Hub](https://github.com/Kivian-hub/EDWall-Hub/releases/tag/v2027.01.02.1)
