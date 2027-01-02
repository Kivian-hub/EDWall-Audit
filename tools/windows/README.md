# Audit · Учебный проект на одном ПК / Training project on one PC

## Администратору

Эти действия относятся к сборке с папкой Projects. В выпуске v2027.01.02.2 кнопки запуска учебного проекта нет. Для самостоятельной проверки примера с двигателем используйте Portable.

Нужны Windows x64, браузер, отдельная локальная папка NTFS с правом записи и комплект учебных данных для обмена между участниками проектирования, закупок и строительства. Попросите у организатора контрольную сумму описи SHA-256 по независимому каналу. Не используйте рабочие данные. Сервер доступен только на этом ПК.

1. Извлеките весь архив в новую папку.
2. Откройте Projects.
3. Откройте New Project.cmd.
4. Выберите SHA256SUMS.txt в корне учебного объекта рядом с папкой 13_Audit. Имя папки объекта должно совпадать с названием проекта в 13_Audit/descriptor.json.
5. Сверьте название проекта и все 64 знака контрольной суммы в окне подготовки. При расхождении закройте окно запуска.
6. Проверьте редактируемый список участников. В каждой строке через пробел указаны имя учётной записи, должность и номер сотрудника. Для разных должностей одного человека укажите один номер.
7. Скопируйте однократный код из окна запуска.
8. Вставьте его в поле «Код из окна установки».
9. Нажмите «Создать профили» в течение пяти минут после открытия формы.
10. Вернитесь к вкладке подготовки. Пароли видны один раз.
11. Нажмите на поле пароля напротив нужного имени.
12. Нажмите Ctrl+A, чтобы выделить только этот пароль.
13. Нажмите Ctrl+C.
14. Передайте каждому только его имя, пароль и адрес входа по защищённому каналу.
15. После передачи последнего пароля очистите буфер обмена.
16. Закройте вкладку с паролями. Оставьте окно запуска открытым.

Для каждого участника откройте свой профиль браузера. Введите адрес из окна запуска. Войдите под своим именем. Права на источники согласует менеджер по управлению данными. Применяет их системный администратор.

Для остановки нажмите Ctrl+C в окне запуска. Сохраните отдельно папку app/.local/Projects и исходный комплект с описью. Для продолжения откройте Open Project.cmd и выберите ту же опись. Если проект уже существует, мастер не заменит его. Для независимой проверки распакуйте программу в новую папку. При отказе проверьте имя папки объекта, исходную опись, её описание проекта и право записи. Если время истекло до создания профилей, снова откройте New Project.cmd.

## For the administrator

These steps apply to a build with a Projects folder. Release v2027.01.02.2 lacks this launcher. Use Portable to try the motor example on your own.

Use Windows x64, a browser, a writable local NTFS folder and a training package for engineering, procurement and construction exchanges. Obtain the inventory SHA-256 checksum separately from the organiser. Use sample data only. The server accepts connections only on this PC.

1. Extract the entire archive to a new folder.
2. Open Projects.
3. Open New Project.cmd.
4. Choose SHA256SUMS.txt next to the 13_Audit folder in the training project. The project folder name must match the project in 13_Audit/descriptor.json.
5. Check the project name and all 64 checksum characters on the setup page. Close the launch window if they differ.
6. Review the editable roster. Each line contains an account name, job title and employee number separated by spaces. Use the same number for all duties held by one person.
7. Copy the single-use code from the launch window.
8. Paste it into Setup code.
9. Select Create accounts within five minutes of opening the form.
10. Return to the setup tab. Passwords appear only once.
11. Click the password field beside the intended account name.
12. Press Ctrl+A to select just this password.
13. Press Ctrl+C.
14. Privately give each participant only their own account name, password and sign-in address.
15. Clear the clipboard after handing out the last password.
16. Close the tab with the passwords. Keep the launch window open.

Use a separate browser profile for each person. Open the address shown in the launch window. Sign in under your own name. The information manager approves source access. The system administrator applies it.

Press Ctrl+C in the launch window to stop. Back up app/.local/Projects and the original training package with its inventory. To resume, open Open Project.cmd and select the same inventory. Setup will not overwrite an existing project. Extract a fresh copy for a separate exercise. If setup fails, check the project folder name, inventory, project description and write access. If the code expires before setup, reopen New Project.cmd.
