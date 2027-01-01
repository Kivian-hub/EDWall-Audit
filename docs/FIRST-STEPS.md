# EDWall Audit · First steps

**v2027.01.01.2 · Linux PC · Edge or Chrome · Training data only**

1. Open Audit-Portable.html for a sample. Load the published standard and register, map the tag, class and properties, then run the check. Trace exceptions to the original cell or document page.
2. For named reviews install the included wheel in a clean Python 3.12+ environment with `python -m pip install --no-index ./edwall_audit-0.1.0rc10-py3-none-any.whl`. Run `python -m tectum.audit.web --help` for project and scope settings.
3. Route findings to the author. A different reviewer must check the revised source before releasing accepted matches to Handover. For a supply dossier use Hub supply delivery and the corresponding Handover output.
4. In the Readers archive open tools/register_reader.html. For the Handover to Hub register check, use Example.json and Equipment.json from tools/examples. Both should pass. Duplicate.json and Missing revision.json demonstrate rejection. Format.json describes the format. Open tools/sheets_reader.html to inspect a sheet export from Audit. These viewers do not approve records.

Keep original files and work in a new folder. Before installing, compare each download with SHA256SUMS.txt from the same release. If your administrator has already started the server, open the supplied address in your browser. Use your own account. The exchange checks are included.

## Первые шаги

**v2027.01.01.2 · ПК с Linux · Edge или Chrome · Учебные данные**

1. Для знакомства откройте `Audit-Portable.html` из архива Portable, выберите RU и учебный пример. Для своего проекта загрузите опубликованный стандарт и реестр. Сопоставьте столбцы тега, класса и свойств. Нажмите **Проверить реестр** и выберите **Требуют внимания**.
2. Сверьте значение с исходной ячейкой или страницей документа. Для скана проверьте обозначение по оригиналу. Регистрацию сведений по документам начинайте здесь. Для модели принимайте только разрешённые теги и атрибуты.
3. Для независимой проверки нужен сервер. Установите wheel в чистую среду Python 3.12 или новее командой `python -m pip install --no-index ./edwall_audit-0.1.0rc10-py3-none-any.whl`. Выполните `python -m tectum.audit.web --help` для выбора базы, проекта и области. Используйте разные учётные записи проверяющего и автора.
4. Выдайте адресное замечание. После ответа автора проверьте новую редакцию и зафиксируйте решение. Для поставок выберите выдачу Hub и соответствующий файл Handover. В Handover передавайте только принятые совпадения завершённой проверки.
5. Распакуйте архив Readers и откройте `tools/register_reader.html`. В поле «Файл реестра» выберите из папки `tools/examples` сначала Example.json, затем Equipment.json. Оба реестра для передачи из Handover в Hub проходят проверку. Duplicate.json показывает повтор, а Missing revision.json — пропущенную редакцию. Format.json описывает структуру. Для листов откройте `tools/sheets_reader.html` и выберите выгрузку Audit. По ссылкам на листы нельзя подтвердить пустоту ячеек O и P. Для этого нужны данные книги. Решения остаются в Audit.

Сохраните оригиналы, работайте в новой папке. Если сервер уже развёрнут, откройте адрес от администратора и используйте свою учётную запись. Проверки обмена встроены. При самостоятельной установке скачайте файлы одного выпуска и проверьте их командой `sha256sum -c SHA256SUMS.txt`. Для полной проверки в каталоге должны быть все файлы из описи.

## Spatial Studio

Choose **Spatial Studio**. In the comparison, select a finding and check the original sheet or PDF fragment. After changing a filter, select the item again before issuing a finding. Under **Model properties**, search by name or value. Saving a comparison retains every property. Links for 3D are available only for a confirmed release with matching documents.

Выберите **Spatial Studio**. В сверке откройте расхождение и проверьте исходный лист или фрагмент PDF. После смены фильтра заново выберите запись перед выдачей замечания. В разделе **Свойства модели** ищите по названию или значению. В файл сверки входят все свойства. Связи для 3D можно сохранить, когда есть выпуск и совпадающие документы.

## Releases · Выпуски

[Standard](https://github.com/Kivian-hub/EDWall-Standard/releases/tag/v2027.01.01.2) · [Audit](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v2027.01.01.2) · [3D](https://github.com/Kivian-hub/EDWall-3D/releases/tag/v2027.01.01.2) · [Handover](https://github.com/Kivian-hub/EDWall-Handover/releases/tag/v2027.01.01.2) · [Hub](https://github.com/Kivian-hub/EDWall-Hub/releases/tag/v2027.01.01.2)
