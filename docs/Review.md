# Audit Server · Review and export agreed data

This guide covers local review with training data. Use a separate database for each organization. The recipient selects the published requirements and inspection rules before starting the server. If the database belongs to another organization, use its original settings or open a separate database.

1. Sign in as the author. Choose **Review and export agreed data**, then select the published requirements and the observations. The two files together may be up to 15 MiB. Submit up to 2,000 observations at a time.
2. Check the organization, scope and revisions. Expand an object to see its revision, source code, other identifiers and observation time. A source code can be shared by different equipment instances. Check the site, position and instance before using a value.
3. Sign in as a different reviewer. Compare each value with the original document. A data sheet cannot replace a required certificate. If a check fails, enter a reason and choose **Request changes**. The author should submit a corrected revision. Earlier decisions stay in the register.
4. For a complete inspection, choose **Select checked observations**. Enter your reason, choose **Approve and issue data**, then confirm. Approval is separate from delivery and customer acceptance.
5. Open the issued revision as a reader, author or reviewer. **Download supporting records (CSV)** lists the approved values and supporting documents for a reviewed set with property checks. Import identifiers as text in your spreadsheet to preserve leading zeros. **Download agreed data (ZIP)** saves the fixed exchange package. The original documents and downloaded reports can contain private data.

If your session changes, sign in again before downloading. For a failed action, open **Review details for support**. You can close the preview or save just the displayed text. Nothing is sent automatically. The preview tells you whether the reference can be looked up on the server. A file rejected by the browser has no server entry.

The server keeps the latest 1,000 review refusals in its local database, including after restart. Each entry contains only a reference, time, action and reason category. With local database access, the administrator can run `python -m tectum.audit.review_support audit.sqlite 123456-123456-123456` using the actual database and reference. A missing entry can mean a different database, a browser-only failure or an older record. This reference cannot confirm a review decision.

# Audit Server · Согласование и выгрузка данных

Для локальной проверки используйте учебные данные. Используйте отдельную базу для каждой организации. До запуска сервера получатель выбирает опубликованные требования и правила проверки. Если база принадлежит другой организации, верните её исходные настройки или откройте отдельную базу.

1. Войдите как автор. В разделе **Согласование и выгрузка данных** выберите опубликованные требования и наблюдения. Общий размер двух файлов не должен превышать 15 МиБ. За один раз можно передать до 2 000 наблюдений.
2. Сверьте организацию, область и редакции. Раскройте объект, чтобы проверить редакцию, код источника, другие обозначения и время наблюдения. У разных экземпляров оборудования может совпадать код источника. Сверьте площадку, позицию и экземпляр.
3. Войдите под отдельной учётной записью рецензента. Сравните каждое значение с оригиналом. Если требуется сертификат, технического паспорта недостаточно. При замечании укажите причину и нажмите **Запросить исправления**. Автору нужно передать исправленную редакцию. Предыдущие решения сохранятся в реестре.
4. После полной проверки нажмите **Выбрать проверенные наблюдения**. Запишите обоснование, выберите **Согласовать и выпустить данные** и подтвердите действие. Доставка и приёмка заказчиком требуют отдельных решений.
5. Откройте выпущенную редакцию как читатель, автор или рецензент. Команда **Скачать подтверждения (CSV)** доступна для выпусков с проверкой свойств. В таблице будут согласованные значения и подтверждающие документы. При импорте таблицы выберите текстовый формат идентификаторов, чтобы сохранить ведущие нули. Команда **Скачать согласованные данные (ZIP)** сохраняет неизменяемый пакет обмена. Оригиналы и отчёты могут содержать конфиденциальные данные.

При смене сеанса войдите заново перед выгрузкой. Если действие не удалось, выберите **Проверить сведения для поддержки**. Предпросмотр можно закрыть или сохранить только показанный текст. Автоматической отправки нет. На экране указано, доступен ли поиск номера на сервере. Если браузер отклонил файл до отправки, в журнале сервера записи нет.

После перезапуска в локальной базе доступны последние 1 000 отказов при согласовании. У каждого есть только номер, время, действие и категория причины. Администратор с доступом к базе может выполнить `python -m tectum.audit.review_support audit.sqlite 123456-123456-123456 --ru`, подставив нужную базу и номер. Если запись отсутствует, проверьте выбранную базу. Номер мог остаться в браузере или выйти за пределы хранимой истории. Номер обращения не подтверждает согласование.
