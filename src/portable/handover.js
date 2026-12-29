"use strict";

function initializeHandover() {
    Object.assign(ru, {
        handoverReply: "Замечание к выбранной строке (от 1 до 1000 символов)",
        handoverReplySend: "Отправить замечание",
        handoverHeading: "Handover Portable",
        handoverLimit: "Передаются все строки сверки и получатели. Согласование инженером и приёмка заказчиком выполняются отдельно.",
        handoverChoice: "Добавить мою локальную отметку о проверке (необязательно)",
        handoverReviewer: "Проверяющий", handoverReason: "Основание проверки",
        handoverSend: "Передать в Handover", handoverSave: "Сохранить пакет",
        handoverReceipt: "Сохранить квитанцию", handoverReturn: "Открыть квитанцию Handover для этого пакета",
        handoverStart: "Сначала рассчитайте сверку.",
        handoverClean: "Готово к передаче. Строк",
        handoverBlocked: "Только для проверки. Есть нерешённые вопросы. Строк",
        handoverSuite: "Откроется Handover из этого комплекта. Используйте только проверенный комплект.",
        handoverSibling: "Поместите проверенный Handover.html рядом с файлом Audit. Можно также сохранить пакет и открыть его в Handover вручную.",
        handoverNoteRequired: "Укажите проверяющего и основание или снимите отметку.",
        handoverPreparing: "Подготовка пакета…",
        handoverWaiting: "Ожидание квитанции Handover…",
        handoverSaved: "Запрошено скачивание пакета. В Handover выберите «Открыть пакет Audit».",
        handoverReceived: "Handover подтвердил получение. Строк",
        handoverDuplicate: "Этот пакет уже есть в Handover. Строк",
        handoverRejected: "Handover отклонил пакет. Проверьте данные и совпадения области и времени.",
        handoverBadReceipt: "Квитанция не соответствует текущему пакету.",
        handoverUnavailable: "Handover недоступен. Проверьте путь и разрешение на открытие окна или сохраните пакет.",
        handoverUnconfirmed: "Получение не подтверждено. Перед повтором проверьте окно Handover.",
        handoverInvalid: "Проверьте идентификаторы, поля и суммы. Пакет не сформирован.",
        handoverSizeLimit: "Пакет превышает 128 МиБ. Разделите исходные данные.",
        handoverRowsLimit: "Нужно от 1 до 100 000 строк.",
        handoverStale: "Изменены входные данные. Повторите расчёт.",
        handoverCheckView: "Проверка витрины…",
        handoverCommentHeading: "Комментарий из Handover", handoverShowRow: "Показать исходную строку",
        handoverSaveComment: "Сохранить комментарий", handoverReturnComment: "Открыть комментарий к этому пакету",
        handoverCommentReceived: "Получен комментарий из Handover",
        handoverBadComment: "Комментарий не соответствует текущему пакету или строке.",
    });
    Object.assign(en, {
        handoverStart: "Calculate the reconciliation first.",
        handoverClean: "Ready to send. Rows",
        handoverBlocked: "Review only. Unresolved issues remain. Rows",
        handoverSuite: "Opens Handover in this suite. Use a verified suite only.",
        handoverSibling: "Place a verified Handover.html beside Audit. You can also save the packet and open it manually in Handover.",
        handoverNoteRequired: "Enter the reviewer and reason or clear the review checkbox.",
        handoverPreparing: "Preparing packet…",
        handoverWaiting: "Waiting for a Handover receipt…",
        handoverSaved: "Download requested. In Handover choose Open Audit packet.",
        handoverReceived: "Handover confirmed receipt. Rows",
        handoverDuplicate: "Handover already has this packet. Rows",
        handoverRejected: "Handover rejected the packet. Check the data and any duplicate scope and timestamp.",
        handoverBadReceipt: "The receipt does not match this packet.",
        handoverUnavailable: "Handover is unavailable. Check the file location and pop-up settings or save the packet.",
        handoverUnconfirmed: "Receipt unconfirmed. Check Handover before retrying.",
        handoverInvalid: "Check identifiers, fields and amounts. The packet could not be prepared.",
        handoverSizeLimit: "The packet exceeds 128 MiB. Split the inputs.",
        handoverRowsLimit: "A packet requires 1 to 100,000 rows.",
        handoverStale: "Inputs changed. Calculate again.",
        handoverCheckView: "Checking the detail view…",
        handoverCommentReceived: "Comment received from Handover",
        handoverBadComment: "The comment does not match this packet or its rows.",
    });

    const field = name => byId("handover-" + name);
    const fileInputs = () => [byId("source").files[0], ...byId("right").files];
    const snapshot = () => [...fileInputs(), byId("profile").files[0],
        ...["scope", "asOf", "sourceSheet", "rightSheet"].map(id => byId(id).value)];
    let inputs, expectedView, operation, packet, receipt, message, issuedNonce;
    let channel, comment;
    const attest = field("attest"), reviewer = field("reviewer"), reason = field("reason");

    const drafts = new Map(), reply = field("reply");
    const navigation = initializeSourceNavigation({fresh, showRow, repaint:paint, getPacket: () =>
        packet ?? buildHandoverPacket(report, fileInputs(), issues(), note(), documentLinks.selected(report))});
    const thread = reviewThread({prefix: "handover", role: "Audit", fresh, select: showRow,
        incoming: item => {
            comment = {type: "edwall.audit.comment.v1", nonce: "", sha256: packet.sha256,
                id: item.id, comment: item.comment};
            if (!reply.value && !selected) selected = item.id;
            message = {text: "handoverCommentReceived", tone: "ok"};
            paint();
        },
        save: value => saveFile("audit-history.json", JSON.stringify(value), "application/json;charset=utf-8"),
        change: rowChanged});
    function replyId() {
        return selected ?? comment?.id ?? packet?.payload.rows[0].id;
    }
    function rowChanged() {
        const id = replyId();
        field("compose").hidden = !packet;
        byId("case-discussion").hidden = !packet;
        field("reply-id").textContent = packet ? id : "";
        const draft = packet ? drafts.get(id) ?? "" : "";
        if (reply.value !== draft) reply.value = draft;
        const valid = packet && handoverString(draft.trim(), 1000);
        field("reply-send").disabled = !valid || !thread.connected();
        field("history-add").disabled = !valid;
    }
    reply.oninput = () => {
        if (reply.value) drafts.set(replyId(), reply.value);
        else drafts.delete(replyId());
        rowChanged();
    };
    function submit(send) {
        if (!fresh()) return stale();
        const id = replyId();
        if (thread.add(id, reply.value, send)) {
            drafts.delete(id);
            rowChanged();
        }
    }
    field("reply-send").onclick = () => submit(true);
    field("history-add").onclick = () => submit(false);

    function fresh() {
        const now = snapshot();
        return report && inputs && inputs.length === now.length &&
            inputs.every((v, i) => v === now[i]) && expectedView === byId("view").files[0];
    }
    function issues() {
        return handoverIssues(report, comparison, Boolean(expectedView));
    }
    function paint() {
        navigation.paint();
        thread.paint();
        rowChanged();
        const pending = expectedView && !comparison && !viewMessage;
        const flags = report ? issues() : [];
        const count = report?.reconciliation.contributions.length;
        const enabled = report && count > 0 && count <= 100000 && !pending;
        let summary = "handoverStart";
        if (report) summary = pending ? "handoverCheckView" : !enabled ? "handoverRowsLimit"
            : flags.length ? "handoverBlocked" : "handoverClean";
        const label = field("summary");
        label.textContent = [text(summary), ...(enabled ? [count, ...flags.map(flag => text(flag) === flag ? text("reviewIssue") : text(flag)), scopeLabel(report)] : [])].join(" · ");
        label.dataset.tone = !report || pending ? "" : !enabled ? "error" : flags.length ? "review" : "ok";
        field("location").textContent = text(handoverInSuite() ? "handoverSuite" : "handoverSibling");
        field("choice").hidden = !enabled || flags.length > 0;
        field("review").hidden = field("choice").hidden || !attest.checked;
        field("save").disabled = !enabled || Boolean(operation);
        field("send").disabled = field("save").disabled || navigation.blocked();
        field("import").hidden = !packet || Boolean(operation);
        field("comment-file").hidden = false;
        field("feedback").hidden = !comment;
        field("comment").textContent = comment?.comment ?? "";
        field("comment-id").textContent = comment?.id ?? "";
        field("receipt").hidden = !receipt;
        field("proof").hidden = !packet;
        field("proof").textContent = packet ? "SHA-256 · " + packet.sha256 : "";
        field("panel").hidden = !report && !message;
        status("handover-status", message);
    }
    function clear(reason = "document") {
        navigation.reset(typeof reason === "string" ? reason : "document");
        thread.bind(null);
        drafts.clear();
        operation?.session?.close();
        channel?.close();
        channel = comment = null;
        operation = packet = receipt = message = issuedNonce = null;
        field("load-receipt").value = "";
        field("load-comment").value = "";
    }
    function reset(cause) {
        clear(cause);
        inputs = expectedView = undefined;
        attest.checked = false;
        reviewer.value = reason.value = "";
    }
    function viewChanged() {
        clear();
        expectedView = byId("view").files[0];
        attest.checked = false;
        reviewer.value = reason.value = "";
    }
    function note() {
        if (!attest.checked) return null;
        for (const input of [reviewer, reason]) {
            if (!handoverString(input.value, 512)) {
                input.focus();
                throw new Error("handoverNoteRequired");
            }
        }
        return {reviewer: reviewer.value.trim(), reason: reason.value.trim()};
    }
    function finish(task, key, tone = "") {
        if (operation !== task) return;
        operation.session?.close();
        operation = null;
        message = {text: key, step: task.step, tone};
        paint();
    }
    function received(task, value) {
        if (operation !== task) return;
        if (task.session) {
            channel = task.session;
            task.session = null;
        }
        receipt = value;
        finish(task, (value.status === "duplicate" ? "handoverDuplicate" : "handoverReceived") +
            " · " + value.count, "ok");
    }
    function receiveComment(value, imported = false) {
        if (!packet || value.sha256 !== packet.sha256 || !fresh()) return false;
        thread.legacy(value, imported);
        comment = value;
        message = {text: "handoverCommentReceived", tone: "ok"};
        paint();
        return true;
    }
    function stale() {
        invalidate();
        message = {text: "handoverStale", tone: "error"};
        paint();
    }

    async function prepare(send, local = false) {
        if (operation || !report || (send && navigation.blocked())) return;
        if (!fresh()) return stale();
        const task = operation = {step: send ? "handoverSend" : "preparePacket"};
        try {
            const review = note();
            if (send) {
                navigation.revoke("missing");
                thread.detach();
                channel?.close();
                channel = receipt = comment = issuedNonce = null;
                task.session = openHandoverSession({
                    onReceipt: value => received(task, value),
                    onError: code => { navigation.revoke("missing"); finish(task, code, "error"); },
                    onComment: receiveComment, onThread: thread.connect, fresh, navigation,
                });
                issuedNonce = task.session.nonce;
            }
            message = {text: "handoverPreparing"};
            paint();
            const built = await buildHandoverPacket(report, fileInputs(), issues(), review, documentLinks.selected(report));
            if (operation !== task) return;
            if (!fresh()) return stale();
            packet = built;
            thread.bind(packet);
            if (local) {
                finish(task, "localDiscussion");
            } else if (!send) {
                saveFile("audit-review.json", JSON.stringify(packet), "application/json;charset=utf-8");
                finish(task, "handoverSaved");
            } else {
                message = {text: "handoverWaiting"};
                paint();
                task.session.send(packet);
            }
        } catch (error) {
            finish(task, error.message?.startsWith("handover") ? error.message : "handoverInvalid", "error");
        }
    }

    field("send").onclick = () => prepare(true);
    field("save").onclick = () => prepare(false);
    field("receipt").onclick = () => {
        if (!fresh()) return stale();
        if (receipt) saveFile("handover-receipt.json", JSON.stringify(receipt), "application/json;charset=utf-8");
    };
    field("show-row").onclick = () => { if (comment) showRow(comment.id); };
    function showRow(id) {
        if (!fresh()) return stale();
        const rows = report.reconciliation.contributions;
        let index = visibleRows(rows).findIndex(row => row.id === id);
        if (index < 0) {
            index = rows.findIndex(row => row.id === id);
            if (index < 0) return;
            byId("filter").value = "all";
            byId("key-filter").value = "";
        }
        page = Math.floor(index / pageSize);
        selected = id;
        draw();
        byId("register").querySelector('[aria-pressed="true"]')?.focus();
    };
    field("save-comment").onclick = () => {
        if (!fresh()) return stale();
        if (comment) saveFile("handover-comment.json", JSON.stringify(comment), "application/json;charset=utf-8");
    };
    field("load-comment").onchange = async event => {
        const file = event.target.files[0];
        event.target.value = "";
        if (!file || !packet || operation) return;
        if (!fresh()) return stale();
        const current = packet;
        try {
            handoverCheck(file.size <= 65536);
            const data = sourceJson(await file.text());
            if (current !== packet || operation) return;
            if (!fresh()) return stale();
            handoverCheck(data.nonce === "" || (issuedNonce && data.nonce === issuedNonce));
            receiveComment(verifyHandoverComment(data, current, data.nonce), true);
        } catch {
            if (current !== packet || operation) return;
            message = {text: "handoverBadComment", tone: "error", step: "checkComment"};
            paint();
        }
    };
    field("load-receipt").onchange = async event => {
        const file = event.target.files[0];
        event.target.value = "";
        if (!file || !packet || operation) return;
        if (!fresh()) return stale();
        const task = operation = {step: "checkReceipt"};
        try {
            handoverCheck(file.size <= 4096);
            const data = sourceJson(await file.text());
            if (operation !== task) return;
            if (!fresh()) return stale();
            handoverCheck(data.nonce === "" || (issuedNonce && data.nonce === issuedNonce));
            received(task, verifyHandoverReceipt(data, packet, data.nonce));
        } catch {
            finish(task, "handoverBadReceipt", "error");
        }
    };
    for (const input of [attest, reviewer, reason]) {
        input.addEventListener("input", () => {
            clear();
            paint();
        });
    }
    window.addEventListener("pagehide", clear);
    window.addEventListener("pageshow", event => { if (event.persisted) paint(); });
    async function discuss() {
        if (!packet) await prepare(false, true);
        if (packet && fresh()) reply.focus();
        else {
            field("status").tabIndex = -1;
            field("status").focus();
        }
    }
    return {reset, rowChanged, snapshot, linksChanged() {clear(); paint();}, bind(value) { inputs = value; }, viewChanged, paint, discuss};
}
