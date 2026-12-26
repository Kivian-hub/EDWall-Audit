// Calendar checks use the same code in the UI and the calculation worker.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const core = fs.readFileSync(path.resolve(__dirname, "../src/portable/reconciliation.js"), "utf8");
const sandbox = {};
vm.runInNewContext(core, sandbox);
for (const value of ["2026-02-28T23:59:59Z", "2024-02-28T00:00:00Z",
    "2024-02-29T00:00:00Z", "2000-02-29T12:00:00Z", "2027-01-01T00:00:00Z",
    "2027-01-01T12:00:00.000Z", "2028-02-29T23:59:59.999Z"]) {
    assert.equal(sandbox.validAuditUtc(value), true, value);
}
for (const value of ["2026-02-29T12:00:00Z", "2026-02-30T12:00:00Z", "2024-02-30T12:00:00Z",
    "2100-02-29T12:00:00Z", "2026-04-31T12:00:00Z", "2026-01-01T24:00:00Z",
    "2026-01-01T12:00:00+03:00", "2026-02-29T12:00:00.010Z", "2026-01-01T12:00:00.1Z", "0000-06-01T12:00:00Z", "", null, 0]) {
    assert.equal(sandbox.validAuditUtc(value), false, String(value));
    assert.throws(() => sandbox.reconciliationSteps({}, {}, [], "PS-01", value).next(), /INVALID_SCOPE_OR_DATE/);
}
console.log("Portable UTC checks passed.");
