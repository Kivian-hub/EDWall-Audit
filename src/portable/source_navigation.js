"use strict";

function checkSourceLink(link, packet, result) {
    if (!sourceFields(link, ["schema","module","packet","position","tag","anchor"]) ||
        link.schema !== "edwall.source.v1" || !["Audit","Standard"].includes(link.module) ||
        !Number.isSafeInteger(link.position) || link.position < 1) return "missing";
    const index = link.position - 1, anchor = result.sourceAnchors?.[index];
    const item = packet.payload.rows[index], supplied = link.anchor;
    if (!item || link.tag !== item.id || !anchor || !sourceFields(supplied, Object.keys(anchor)))
        return "missing";
    if (supplied.project !== anchor.project || supplied.site !== anchor.site) return "project";
    if (supplied.revision !== anchor.revision) return "revision";
    if (link.packet !== packet.sha256 || supplied.document !== anchor.document ||
        supplied.source !== packet.payload.inputs[0].sha256 || supplied.source !== anchor.source ||
        supplied.cell !== item.locators[0] || supplied.cell !== anchor.cell) return "document";
    if (supplied.position !== anchor.position || supplied.instance !== anchor.instance ||
        supplied.tag !== anchor.tag) return "missing";
    const standard = anchor.standard;
    if (standard) {
        if (!sourceFields(supplied.standard, Object.keys(standard))) return "missing";
        if (supplied.standard.revision !== standard.revision ||
            supplied.standard.publicationSha256 !== standard.publicationSha256) return "revision";
        if (Object.keys(standard).some(k => supplied.standard[k] !== standard[k])) return "missing";
    } else if (supplied.standard !== null || link.module === "Standard") return "missing";
    return null;
}

function initializeSourceNavigation({fresh, getPacket, showRow, repaint}) {
    Object.assign(en, {
        sourceLinkPermission: "Allow source links for this calculation",
        sourceLinkInfo: "Sending to Handover will also share project, site, position, equipment, document, revision and requirement references with Handover and EDWall. Turn this off to stop new visits. Saved files remain available.",
        sourceLinkFile: "Open a link from EDWall",
        sourceLinkBack: "Back to EDWall",
        sourceLinkRows: "Rows with complete references",
        sourceLinkSize: "The link index exceeds 32 MiB. Split the tables or clear the checkbox to send the reconciliation without links.",
        sourceLinkKey: "Each row key must have 1 to 240 characters and no control characters. Clear the checkbox to send without links.",
        linkDenied: "Links are off. Allow access here and send the calculation again to open it from EDWall.",
        linkProject: "The link belongs to a different project or site. Select the original tables.",
        linkRevision: "The revision differs. Select the revision used to create the link.",
        linkDocument: "The document, cell or report differs. Check the files, date and review choices.",
        linkMissing: "The link does not match the selected row or equipment. Save a new link in EDWall.",
        linkUnavailable: "Close the open cell or wait for the current check, then try again.",
    });
    Object.assign(ru, {
        sourceLinkPermission: "Разрешить переходы к источникам этой сверки",
        sourceLinkInfo: "При передаче в Handover сведения о проекте, площадке, позиции, оборудовании, документе, редакции и требовании станут доступны в Handover и EDWall. Снимите отметку, чтобы запретить новые переходы. Сохранённые файлы останутся доступны.",
        sourceLinkFile: "Открыть ссылку из EDWall",
        sourceLinkBack: "Вернуться в EDWall",
        sourceLinkRows: "Строк с полными адресами",
        sourceLinkSize: "Указатель источников превышает 32 МиБ. Разделите таблицы или снимите отметку, чтобы передать сверку без ссылок.",
        sourceLinkKey: "Для перехода нужен ключ строки длиной от 1 до 240 символов без управляющих знаков. Снимите отметку, чтобы передать сверку без ссылок.",
        linkDenied: "Переходы отключены. Для перехода из EDWall разрешите доступ и передайте сверку повторно.",
        linkProject: "Ссылка относится к другому проекту или площадке. Выберите исходные таблицы.",
        linkRevision: "Редакция отличается. Выберите редакцию, на которую указывает ссылка.",
        linkDocument: "Документ, ячейка или отчёт отличаются. Сверьте файлы, дату и отметки проверки.",
        linkMissing: "Ссылка не соответствует строке или оборудованию. Сохраните новую ссылку в EDWall.",
        linkUnavailable: "Закройте открытую ячейку или дождитесь окончания проверки и повторите переход.",
    });
    const panel = byId("source-link-panel"), permission = byId("source-link-permission");
    const input = byId("source-link-open");
    const labels = {denied:"linkDenied", project:"linkProject", revision:"linkRevision",
        document:"linkDocument", missing:"linkMissing", unavailable:"linkUnavailable"};
    let connection, pending, opened, waiting, failure, warningMessage, generation = 0;
    function paint() {
        const rows = report?.sourceAnchors;
        const issue = report?.sourceLinkIssue;
        panel.hidden = !rows && !issue;
        byId("source-link-file").hidden = !permission.checked || !!issue;
        byId("source-link-info").textContent = rows ? [text("sourceLinkInfo"),
            text("sourceLinkRows") + " " + rows.filter(Boolean).length + " / " + rows.length].join(" ") :
            issue && !permission.checked ? text(issue) : "";
        const warning = issue && permission.checked ? issue : labels[failure];
        if (warningMessage?.text !== warning)
            warningMessage = warning ? {text:warning, tone:"error"} : null;
        status("source-link-status", warningMessage);
    }
    function revoke(reason) {
        generation++;
        if (connection) {
            connection.postMessage({revoke:reason});
            connection.close();
            connection = null;
        }
        if (opened) {
            opened.cancelled = true;
            reviewFocus.dismiss();
        }
        input.value = "";
        failure = null;
    }
    function reset(reason) {
        revoke(reason);
        permission.checked = false;
    }
    function connect(packet) {
        if (connection) revoke("missing");
        if (!permission.checked || !fresh() || !report.sourceAnchors) return null;
        const {port1, port2} = new MessageChannel();
        connection = port1;
        port1.onmessage = event => {
            if (connection !== port1 || event.ports.length !== 1) return;
            visit(event.data, event.ports[0], packet);
        };
        return {port:port2, anchors:report.sourceAnchors};
    }
    function open(row, evidence, request) {
        const {port} = request;
        const workspace = document.querySelector("main nav button[aria-pressed=true]");
        const before = {report, selected, page, filter:byId("filter").value,
            key:byId("key-filter").value, focus:document.activeElement, x:scrollX, y:scrollY};
        opened = request;
        byId("workspace-reconciliation").click();
        showRow(row.id);
        reviewFocus.display(row, evidence, () => {
            opened = null;
            if (report === before.report) {
                byId("filter").value = before.filter;
                byId("key-filter").value = before.key;
                page = before.page;
                selected = before.selected;
                draw();
                workspace?.click();
                const focus = before.focus?.isConnected ? before.focus :
                    byId("register").querySelector("button[aria-pressed=true]");
                focus?.focus({preventScroll:true});
                window.scrollTo(before.x, before.y);
            }
            if (!request.cancelled) port?.postMessage({back:true});
            port?.close();
            request.finish();
        }, port ? "sourceLinkBack" : "backToQueue");
        window.focus();
    }
    async function visit(link, port, packet) {
        const ticket = generation, snapshot = report;
        const request = {port, cancelled:false};
        request.done = new Promise(resolve => { request.finish = resolve; });
        function cancel() {
            request.cancelled = true;
            if (pending === request) pending = null;
            if (opened === request) reviewFocus.dismiss();
            else request.finish();
            port.close();
        }
        if (port) {
            port.onmessage = ({data}) => {
                if (sourceFields(data, ["cancel"]) && data.cancel === true) cancel();
            };
            port.onmessageerror = cancel;
        }
        const current = () => !request.cancelled && generation === ticket && snapshot === report &&
            permission.checked && fresh();
        const reject = reason => {
            if (request.cancelled) return;
            if (port) {
                port.postMessage({selected:false, reason});
                port.close();
            } else if (ticket === generation) {
                warningMessage = null;
                failure = reason;
                paint();
            }
        };
        const dialog = byId("source-fragment");
        const previous = opened || pending;
        // A replacement request and the cancellation of its predecessor travel
        // on different ports. Wait for close and restoration, never replace a
        // dialog opened directly by the operator or queue arbitrary requests.
        if (previous?.port && port && !waiting) {
            waiting = request;
            await Promise.race([previous.done, new Promise(resolve => setTimeout(resolve, 150))]);
            waiting = null;
        }
        // The browser dispatches close after removing the open attribute. Give
        // the previous selection a chance to restore before a rapid second visit.
        if (opened && !dialog.open) await new Promise(resolve =>
            dialog.addEventListener("close", resolve, {once:true}));
        if (!current()) return reject("denied");
        if (pending || opened || dialog.open) return reject("unavailable");
        pending = request;
        try {
            if (!port) {
                const file = input.files[0];
                input.value = "";
                if (!file || file.size > 65536) return reject("missing");
                try {
                    const raw = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
                    link = sourceJson(raw);
                } catch { return reject("missing"); }
                if (!current()) return reject("denied");
                if (link?.module !== "Audit") return reject("missing");
                packet = await getPacket();
            }
            if (!current()) return reject("denied");
            const reason = checkSourceLink(link, packet, snapshot);
            if (reason) return reject(reason);
            const row = snapshot.reconciliation.contributions[link.position - 1];
            const evidence = await reviewFocus.readOriginal(row);
            // Parsing can block the event loop on a large table. Process queued
            // cancellations before revealing the row or authorizing Standard.
            if (port) await new Promise(resolve => setTimeout(resolve, 0));
            if (!current()) return reject("denied");
            if (JSON.stringify(evidence.anchor) !== JSON.stringify(snapshot.sourceAnchors[link.position - 1]))
                return reject("document");
            if (byId("source-fragment").open) return reject("unavailable");
            failure = null;
            paint();
            if (link.module === "Audit") open(row, evidence, request);
            port?.postMessage({selected:true});
            if (link.module === "Standard") port.close();
        } catch { reject(current() ? "document" : "denied"); }
        finally {
            if (pending === request) pending = null;
            if (opened !== request) request.finish();
        }
    }
    permission.onchange = () => {
        if (!permission.checked) revoke("denied");
        failure = permission.checked || report?.sourceLinkIssue ? null : "denied";
        repaint();
    };
    function blocked() {
        return Boolean(permission.checked && report?.sourceLinkIssue);
    }
    input.onchange = () => { if (input.files.length) visit(); };
    return {connect, revoke, reset, paint, blocked};
}
