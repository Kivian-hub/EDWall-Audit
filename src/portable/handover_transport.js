"use strict";

function handoverInSuite() {
    return /\/Apps\/Audit\/EDWall-Audit-Portable-0\.1\.0rc5\/[^/]+$/i.test(location.pathname);
}

function openHandoverSession({onReceipt, onError, onComment, fresh}) {
    handoverCheck(location.protocol === "file:", "handoverUnavailable");
    const nonce = Array.from(crypto.getRandomValues(new Uint8Array(16)),
        byte => byte.toString(16).padStart(2, "0")).join("");
    // Never accept a target or arbitrary query from the page URL.
    const relative = handoverInSuite() ? "../../Handover/Handover.html" : "Handover.html";
    const target = new URL(relative, location.href);
    target.searchParams.set("lang", document.documentElement.lang);
    target.searchParams.set("theme", document.documentElement.dataset.theme);
    target.hash = "audit=" + nonce;

    let port, packet, child, timer, sent = false, closed = false;
    function close() {
        closed = true;
        window.removeEventListener("message", ready);
        clearTimeout(timer);
        port?.close();
    }
    function fail(code) {
        if (closed) return;
        close();
        onError(code);
    }
    function deliver() {
        if (closed || sent || !packet || !port) return;
        if (!fresh()) return fail("handoverStale");
        sent = true;
        clearTimeout(timer);
        timer = setTimeout(() => fail("handoverUnconfirmed"), 60000);
        port.onmessageerror = () => fail("handoverBadReceipt");
        port.onmessage = event => {
            if (closed) return;
            try {
                if (!fresh()) return fail("handoverStale");
                const receipt = verifyHandoverReceipt(event.data, packet, nonce);
                clearTimeout(timer);
                // The original port can now return one comment for an exact row.
                port.onmessage = receiveComment;
                port.onmessageerror = close;
                onReceipt(receipt);
            } catch (error) {
                fail(error.message);
            }
        };
        try {
            port.postMessage({type: "edwall.audit.send.v1", nonce, packet});
        } catch {
            fail("handoverUnavailable");
        }
    }
    function receiveComment(event) {
        if (closed || !fresh()) return close();
        let value;
        try {
            value = verifyHandoverComment(event.data, packet, nonce);
        } catch {
            return;
        }
        if (!onComment(value)) return close();
        port.postMessage({type: "edwall.audit.comment-receipt.v1", nonce,
            sha256: packet.sha256, id: value.id, status: "received"});
        close();
    }
    function ready(event) {
        if (closed || !event.isTrusted || !child || event.source !== child || event.origin !== "null" ||
            event.data?.type !== "edwall.audit.ready.v1" || event.data.nonce !== nonce ||
            event.ports.length !== 1) return;
        window.removeEventListener("message", ready);
        port = event.ports[0];
        deliver();
    }

    // Open synchronously inside the click. Audit itself needs no parent window.
    child = window.open(target.href, "_blank");
    handoverCheck(child, "handoverUnavailable");
    window.addEventListener("message", ready);
    timer = setTimeout(() => fail("handoverUnavailable"), 15000);
    return {close, nonce, send(value) { packet = value; deliver(); }};
}
