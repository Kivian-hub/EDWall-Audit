"use strict";

const detailFields = ["record", "sourceKey", "step", "path", "assignment", "recipient", "unit",
                      "amount", "distribution", "addresses", "details"];
const json = value => JSON.stringify(value, (_, item) => {
    if (typeof item === "bigint") return JSON.rawJSON(item.toString());
    if (JSON.isRawJSON(item)) return item;
    if (!item || typeof item !== "object" || Array.isArray(item)) return item;
    return Object.fromEntries(Object.entries(item).sort(([a], [b]) => a < b ? -1 : Number(a > b)));
});

// Only EDWall model exports reserve these headings. Other spreadsheets
// keep their original columns, including a user's own project field.
function modelCode(value) {
    return /^\[([A-Za-z0-9][A-Za-z0-9_.-]{0,63})\] +\S/u.exec(value || "")?.[1];
}
function modelIds(columns) {
    return (columns || []).filter(k=>k==="Project ID (v2)"||k==="Код проекта (v2)");
}
function sameModelProject(source, project) {
    return source===project || (!!modelCode(source) && modelCode(source)===modelCode(project));
}
function modelRowProject(columns, value, project, csv) {
    const keys=modelProjectColumns(columns),ids=modelIds(columns);
    if(!keys.length)return !ids.length && !(columns.includes("GlobalId") && columns.includes("3D"));
    if(keys.length!==1 || !project)return false;
    const source=modelProjectValue(value(keys[0]),csv);
    return ids.length ? ids.length===1 && !!modelCode(source) && value(ids[0])===modelCode(source) &&
        sameModelProject(source,project) : source===project && !modelCode(source);
}
function modelProjectColumns(columns) {
    if (!columns?.includes("GlobalId") || (!columns.includes("3D") &&
        !(["Tag", "Тег"].includes(columns[0]) && columns[1] === "GlobalId"))) return [];
    return columns.filter(key => key === "Model project" || key === "Проект модели");
}

function modelProjectValue(value, csv) {
    return csv && typeof value === "string" ? value.replace(/^'(?=['=+@-])/, "") : value;
}

function matchesModelProject(table, project) {
    const keys = modelProjectColumns(table?.columns);
    const columns=table?.columns || [];
    if (!keys.length && !modelIds(columns).length && !(columns.includes("GlobalId") && columns.includes("3D"))) return true;
    return !!table.rows.length && table.rows.every(row =>
        modelRowProject(columns,k=>row.cells.get(k)?.value,project,table.sheet==null));
}

function supportedProfile(profile) {
    const types = ["text", "integer", "decimal", "boolean"];
    const keyList = list => Array.isArray(list) && list.length > 0 &&
        list.every(key => typeof key === "string" && key.trim()) && new Set(list).size === list.length;
    const bound = value => Number.isSafeInteger(value) && value >= 0;
    const reference = ref => typeof ref?.path === "string" && typeof ref.version === "string" &&
        /^[0-9a-f]{64}$/.test(ref.sha256);
    const stepSupported = step => reference(step.rightRef) && keyList(step.rightRowKey) &&
        keyList(step.leftKey) && keyList(step.rightKey) && keyList(step.recipientKey) &&
        step.leftKey.length === step.rightKey.length && step.keyTypes?.length === step.leftKey.length &&
        step.keyTypes.every(pair => types.includes(pair.left) && pair.right === pair.left) &&
        Array.isArray(step.filters) && step.filters.every(filter =>
            types.includes(filter.type) && ["empty", "equals", "in", "interval"].includes(filter.op) &&
            ["left", "right"].includes(filter.side) && typeof filter.column === "string") &&
        ["inner", "left"].includes(step.join) && bound(step.minMatches) &&
        (step.maxMatches === null || bound(step.maxMatches) && step.maxMatches >= step.minMatches);
    return Array.isArray(profile?.steps) && profile.steps.length >= 1 && profile.steps.length <= 16 &&
        ["sum", "ratio"].includes(profile.measureKind) &&
        ["single", "split"].includes(profile.allocation) && profile.rounding === "HALF_EVEN" &&
        bound(profile.scale) && profile.scale <= 12 && reference(profile.sourceRef) &&
        typeof profile.profileId === "string" && profile.profileId.trim() &&
        typeof profile.version === "string" && /^[0-9]+\.[0-9]+\.[0-9]+$/.test(profile.version) &&
        typeof profile.measure === "string" && typeof profile.unitField === "string" &&
        keyList(profile.grain) && profile.steps.every(stepSupported);
}

class DecimalKey {
    constructor(value) {
        const [whole, tail = ""] = value.split(".");
        this.value = BigInt(whole + tail);
        this.scale = tail.length;
        this.negativeZero = this.value === 0n && whole.startsWith("-");
    }
    toJSON() { return decimalText(this.value, this.scale, this.negativeZero); }
    normalized() { return this.value === 0n ? "0" : this.toJSON().replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, ""); }
    python() {
        const digits = (this.value < 0n ? -this.value : this.value).toString();
        const exponent = digits.length - this.scale - 1;
        if (exponent >= -6) return this.toJSON();
        const sign = this.value < 0n || this.negativeZero ? "-" : "";
        return sign + digits[0] + (digits.length > 1 ? "." + digits.slice(1) : "") + "E" + exponent;
    }
}

function cellKey(cell, type = "text") {
    const value = cell?.value;
    if (value == null || (typeof value === "string" && !value.trim())) return null;
    if (type === "text" && typeof value === "string" && !cell.numeric) return value;
    if (type === "boolean" && (typeof value === "boolean" || value === "true" || value === "false")) {
        return value === true || value === "true";
    }
    if (typeof value === "string" && /^-?(0|[1-9][0-9]*)$/.test(value)) {
        if (type === "integer") return BigInt(value);
        if (type === "text" && cell.numeric) return BigInt(value).toString();
    }
    if (type === "decimal" && typeof value === "string" && /^-?(0|[1-9][0-9]*)(?:\.[0-9]+)?$/.test(value)) {
        return new DecimalKey(value);
    }
    throw new Error("KEY_TYPE · " + cell.address);
}

function originalValue(cell) {
    if (!cell.numeric) return cell.value;
    return cell.value.includes(".") ? new DecimalKey(cell.value) : BigInt(cell.value);
}

function rowKey(row, columns, types = []) {
    return columns.map((column, index) => cellKey(row.cells.get(column), types[index]));
}

function completeKey(values) {
    return values.every(value => value !== null);
}

function tagged(value) {
    if (value instanceof DecimalKey) return ["decimal", value.normalized()];
    if (typeof value === "bigint") return ["int", value];
    if (typeof value === "boolean") return ["bool", value];
    return ["str", value];
}

function signature(key) {
    return json(key.map(tagged));
}

function rightKinds(step, columns) {
    const kinds = new Map(step.rightKey.map((column, index) => [column, step.keyTypes[index].right]));
    return columns.map(column => kinds.get(column) ?? "text");
}

function displayKey(value, raw) {
    return value instanceof DecimalKey ? json(value.python()) : json(value === null ? raw : value);
}

function decimalText(value, scale, negativeZero = false) {
    const body = (value < 0n ? -value : value).toString().padStart(scale + 1, "0");
    return (value < 0n || negativeZero ? "-" : "") +
        (scale ? body.slice(0, -scale) + "." + body.slice(-scale) : body);
}

function addAmount([prior, priorScale], integer, scale) {
    const precision = Math.max(scale, priorScale);
    return [prior * 10n ** BigInt(precision - priorScale) +
            integer * 10n ** BigInt(precision - scale), precision];
}

// Each contribution represents one original amount regardless of the number of matches.
function sourceSubtotals(contributions) {
    const sums = new Map();
    for (const {source, unit} of contributions) {
        const {integer, scale} = measure({value: source});
        sums.set(unit, addAmount(sums.get(unit) ?? [0n, 0], integer, scale));
    }
    return [...sums.keys()].sort().map(unit => ({unit, value: decimalText(...sums.get(unit))}));
}

function measure(cell) {
    if (typeof cell.value !== "string" || !/^-?[0-9]+(?:\.[0-9]+)?$/.test(cell.value)) {
        throw new Error("INVALID_MEASURE · " + cell.address + " · " + JSON.stringify(cell.value ?? null));
    }
    const [whole, fraction = ""] = cell.value.split(".");
    if (whole.length - Number(whole.startsWith("-")) > 28 || fraction.length > 12) {
        throw new Error("NUMERIC_LIMIT · " + cell.address);
    }
    const scale = fraction.length;
    const integer = BigInt(whole + fraction);
    const source = decimalText(integer, scale, integer === 0n && whole.startsWith("-"));
    return {integer, scale, source};
}

function checkTable(table, ref, columns) {
    if (table.sha256 !== ref.sha256) throw new Error("SOURCE_HASH_MISMATCH · " + table.name);
    for (const column of new Set(columns)) {
        if (!table.columns.includes(column)) throw new Error("COLUMN_MISSING · " + table.name + " · " + column);
    }
}

function keyEvidence(row, columns, types) {
    return columns.map((column, index) => ({column, value: originalValue(row.cells.get(column)),
                                            type: types[index], address: row.cells.get(column).address}));
}

function passesFilter(value, filter) {
    if (value === null) return filter.op === "empty";
    if (filter.op === "empty") return false;
    function compare(literal) {
        if (typeof literal === "number" && !Number.isSafeInteger(literal)) throw new Error("INVALID_FILTER");
        const target = cellKey({value: typeof literal === "number" ? String(literal) : literal,
                                address: filter.column}, filter.type);
        if (target === null) {
            if (filter.type !== "text" || typeof literal !== "string") throw new Error("INVALID_FILTER");
            return value === literal ? 0 : value < literal ? -1 : 1;
        }
        let left = value, right = target;
        if (value instanceof DecimalKey) {
            const scale = Math.max(value.scale, target.scale);
            left = value.value * 10n ** BigInt(scale - value.scale);
            right = target.value * 10n ** BigInt(scale - target.scale);
        }
        return left === right ? 0 : left < right ? -1 : 1;
    }
    if (filter.op === "equals") return compare(filter.value) === 0;
    if (filter.op === "in") return filter.values.some(literal => compare(literal) === 0);
    return (filter.lower == null || compare(filter.lower) >= 0) && (filter.upper == null || compare(filter.upper) < 0);
}

function excludedRows(table, step, side, columns, types, exclusions) {
    const filters = step.filters.filter(filter => filter.side === side);
    const excluded = new Set();
    for (const row of table.rows) {
        const filter = filters.find(item => !passesFilter(cellKey(row.cells.get(item.column), item.type), item));
        if (!filter) continue;
        const value = cellKey(row.cells.get(filter.column), filter.type);
        const key = rowKey(row, columns, types);
        excluded.add(row.index);
        exclusions.push({side, table: table.name, address: row.address, row: row.index,
            column: filter.column, op: filter.op, value, display: value === null ? null : displayKey(value),
            key: keyEvidence(row, columns, types), typedKey: key,
            keyDisplay: key.map((item, i) => displayKey(item, originalValue(row.cells.get(columns[i]))))});
    }
    return excluded;
}

function joinIndex(step, left, right, leftIdentity, leftTypes, index) {
    checkTable(right, step.rightRef, [...step.rightRowKey, ...step.rightKey, ...step.recipientKey,
        ...step.filters.filter(filter => filter.side === "right").map(filter => filter.column)]);
    for (const column of [...step.leftKey, ...step.filters.filter(filter => filter.side === "left").map(filter => filter.column)]) {
        if (!left.columns.includes(column)) throw new Error("COLUMN_MISSING · " + left.name + " · " + column);
    }
    const exclusions = [];
    const identityTypes = rightKinds(step, step.rightRowKey);
    const joinTypes = rightKinds(step, step.rightKey);
    const excludedRight = excludedRows(right, step, "right", step.rightRowKey, identityTypes, exclusions);
    const excludedLeft = excludedRows(left, step, "left", leftIdentity, leftTypes, exclusions);
    const identity = new Set();
    const indexed = new Map();
    const tableRows = [];
    for (const row of right.rows) {
        if (excludedRight.has(row.index)) continue;
        const key = rowKey(row, step.rightRowKey, identityTypes);
        const rightId = signature(key);
        if (!completeKey(key) || identity.has(rightId)) throw new Error("RIGHT_ID_CONFLICT · " + row.address);
        identity.add(rightId);
        const joined = rowKey(row, step.rightKey, joinTypes);
        if (!completeKey(joined)) continue;
        const joinKey = signature(joined);
        const item = {row, key, joined, member: {row: row.index, address: row.address, key}};
        if (!indexed.has(joinKey)) indexed.set(joinKey, []);
        indexed.get(joinKey).push(item);
        tableRows.push(item);
    }
    return {step, index, indexed, tableRows, right, excludedLeft, exclusions, used: new Set()};
}

function expandPaths(row, stages, recipientColumns) {
    let paths = [{row, hops: []}];
    const events = [];
    for (const stage of stages) {
        const {step, index, indexed, excludedLeft, used} = stage;
        const last = index + 1 === stages.length;
        paths = paths.flatMap(path => {
            const dropped = path.row ? excludedLeft.has(path.row.index) :
                step.filters.some(filter => filter.side === "left" && filter.op !== "empty");
            const join = path.row ? rowKey(path.row, step.leftKey, step.keyTypes.map(pair => pair.left)) : [];
            const matched = dropped || !join.length || !completeKey(join) ? [] : indexed.get(signature(join)) ?? [];
            const count = matched.length;
            const empty = Number(!dropped && count === 0 && step.join === "left");
            const withinBounds = count >= step.minMatches && (step.maxMatches === null || count <= step.maxMatches);
            events.push({sourceRow: row.index, step: index + 1, incoming: path.hops, matches: count,
                outputPaths: count + empty, emptySubstitutions: empty, withinBounds,
                rightAddresses: matched.map(item => item.row.address),
                dropReason: count || empty ? null : dropped ? "left_filter" : "no_match"});
            if (empty) return [{row: null, hops: [...path.hops, null]}];
            return matched.map(item => {
                used.add(item.row.index);
                const member = {...item.member};
                if (last) member.recipientComplete = completeKey(rowKey(item.row, recipientColumns,
                                                                        rightKinds(step, recipientColumns)));
                return {row: item.row, hops: [...path.hops, member]};
            });
        });
    }
    return {paths, events};
}

function allocateSplit(paths, shares, amount, outputScale) {
    const unit = 10n ** 12n;
    const roundedUnit = 10n ** BigInt(outputScale);
    const fractions = paths.map(path => shares.get(path.id) ?? []);
    if (fractions.some(values => values.length !== 1 || typeof values[0] !== "string" ||
                      !/^(0|1)(?:\.[0-9]{1,12})?$/.test(values[0]))) return null;
    const values = fractions.map(([value]) => fixed(value));
    if (values.some(value => value <= 0n || value > unit) ||
        values.reduce((sum, value) => sum + value, 0n) !== unit) return null;
    let sum = 0n;
    for (const [index, path] of paths.entries()) {
        const exact = amount.integer * values[index];
        const rounded = halfEven(exact * roundedUnit, 10n ** BigInt(amount.scale) * unit);
        const share = fractions[index][0];
        const precision = (share.split(".")[1] ?? "").length;
        // A positive share preserves the sign of a refund even when the rounded amount is zero.
        const negative = amount.source.startsWith("-");
        path.allocation = {share, exactAmount: decimalText(exact / 10n ** BigInt(12 - precision),
            amount.scale + precision, negative && exact === 0n),
            roundedAmount: decimalText(rounded, outputScale, negative && rounded === 0n)};
        sum += rounded;
    }
    const scale = Math.max(amount.scale, outputScale);
    return decimalText(amount.integer * 10n ** BigInt(scale - amount.scale) -
                       sum * 10n ** BigInt(scale - outputScale), scale,
                       amount.integer === 0n && amount.source.startsWith("-"));
}

function additionalMeasures(profile, ratios, totals, options, issues, ratioInputs) {
    const result = {};
    if (profile.measureKind === "ratio") {
        const blockers = new Set(issues.map(issue => issue.code));
        const pending = [...ratios.values()].some(row => row.pending);
        const values = issues.length ? [] : [...ratios.keys()].sort().filter(unit => ratios.get(unit).used)
            .map(unit => {
                const {numerator, denominator} = ratios.get(unit);
                const value = denominator ? format(
                    halfEven(numerator * 10n ** BigInt(profile.scale), denominator), profile.scale) : null;
                if (value === null) blockers.add("ZERO_DENOMINATOR");
                return {unit, numerator: format(numerator, 12), denominator: format(denominator, 12), value,
                        status: value === null ? "unknown" : pending ? "partial" : "known"};
            });
        if (pending && !issues.length) blockers.add("UNCONFIRMED_CONTRIBUTION");
        if (values.length > 1) blockers.add("UNIT_CONFLICT");
        result.ratio = {status: values.every(row => row.value === null) ? "unknown" : blockers.size ? "partial" : "known",
                        approvalBlocked: !values.length || Boolean(blockers.size),
                        blockReasons: [...blockers].sort(), ratios: values, inputs: ratioInputs};
    }
    if (options.conversion) {
        const {target, effectiveOn, version, rates} = options.conversion;
        if (!target || !version || !/^\d{4}-\d{2}-\d{2}$/.test(effectiveOn) || !Array.isArray(rates)) {
            throw new Error("INVALID_CONVERSION");
        }
        const conflicts = [], selected = [];
        let combined = 0n;
        for (const total of totals) {
            if (total.id === target) {
                combined += fixed(total.source) * 10n ** 12n;
                continue;
            }
            const matches = rates.filter(rate => rate.source === total.id && rate.target === target &&
                rate.version === version && rate.from <= effectiveOn && effectiveOn < rate.until);
            let factor = 0n;
            if (matches.length === 1 && typeof matches[0].factor === "string" &&
                /^-?[0-9]{1,28}(?:\.[0-9]{1,12})?$/.test(matches[0].factor)) factor = fixed(matches[0].factor);
            if (factor <= 0n) {
                conflicts.push(total.id);
                continue;
            }
            selected.push(matches[0]);
            combined += fixed(total.source) * factor;
        }
        result.conversion = {status: conflicts.length ? "UNIT_CONFLICT" : "KNOWN", unit: target,
            value: conflicts.length ? null : format(combined, 24).replace(/0+$/, "").replace(/\.$/, ""),
            conflictingUnits: conflicts, rates: selected, effectiveOn, version};
    }
    return result;
}

// Synchronous entry point for shared callers and parity checks.
function reconcilePortable(...args) {
    return reconciliationSteps(...args).next().value;
}

// Date.parse normalizes impossible dates (e.g. 30 February). Require UTC identity.
function validAuditUtc(value) {
    if (typeof value !== "string" || !/^(?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/.test(value)) return false;
    const instant = new Date(value);
    return Number.isFinite(instant.valueOf()) && instant.toISOString() === (value.length === 20 ? value.slice(0, -1) + ".000Z" : value);
}

// Worker callers may yield between batches to service cancellation requests.
function* reconciliationSteps(profile, source, rights, scope, asOf, options = {}, reportProgress = false, unboundPreview = false) {
    // Legacy direct transfers can be inspected only in an empty window.
    // They cannot override the project of a normal import or a coded workbook.
    if (unboundPreview) {
        if (rights.length !== 1 || rights[0].columns.length !== 11 ||
            !matchesModelProject(source, scope)) throw Error("MODEL_PROJECT");
    } else if (![source, ...rights].every(table => matchesModelProject(table, scope))) throw Error("MODEL_PROJECT");
    if (!validAuditUtc(asOf)) throw new Error("INVALID_SCOPE_OR_DATE");
    if (!supportedProfile(profile) || rights.length !== profile.steps.length) throw new Error("UNSUPPORTED_PROFILE");
    if (profile.measureKind === "ratio" && (typeof options.denominator !== "string" || !options.denominator.trim())) {
        throw new Error("DENOMINATOR_REQUIRED");
    }
    if (options.shares?.length && profile.allocation !== "split") throw new Error("INVALID_SHARES");
    const shares = new Map();
    for (const [id, fraction] of options.shares ?? []) {
        if (!shares.has(id)) shares.set(id, []);
        shares.get(id).push(fraction);
    }
    const seen = new Set();
    const issues = [];
    const [first] = profile.steps;
    checkTable(source, profile.sourceRef, [...profile.grain, ...first.leftKey, profile.measure, profile.unitField,
        ...(profile.measureKind === "ratio" ? [options.denominator] : [])]);
    const grainTypes = profile.grain.map(column => first.keyTypes[first.leftKey.indexOf(column)]?.left ?? "text");
    const stages = profile.steps.map((step, i) => {
        const previous = profile.steps[i - 1];
        return joinIndex(step, i ? rights[i - 1] : source, rights[i],
            previous?.rightRowKey ?? profile.grain,
            previous ? rightKinds(previous, previous.rightRowKey) : grainTypes, i);
    });
    const last = profile.steps.at(-1);
    const modelIds = rights.at(-1).sheet === "Tag Register" && last.recipientKey.length === 1 &&
        last.recipientKey[0] === "GlobalId";
    const grain = new Map();
    const rows = [], details = [];
    const totals = new Map();
    const ratios = new Map();
    const ratioInputs = [];
    let processed = 0;
    let lastProgress = 0;
    for (const row of source.rows) {
        if (reportProgress && source.rows.length >= 1000) {
            const progress = Math.floor(processed++ * 100 / source.rows.length);
            if (progress >= lastProgress + 5) {
                yield progress;
                lastProgress = progress;
            }
        }
        const key = rowKey(row, profile.grain, grainTypes);
        const sourceKey = json(key);
        const identity = signature(key);
        if (!completeKey(key) || grain.has(identity)) {
            const firstAddress = grain.get(identity);
            throw new Error(["GRAIN_CONFLICT", row.address, ...(firstAddress ? [firstAddress] : []), sourceKey].join(" · "));
        }
        grain.set(identity, row.address);
        if (stages[0].excludedLeft.has(row.index)) continue;
        const unitCell = row.cells.get(profile.unitField);
        const unit = unitCell.value;
        if (typeof unit !== "string" || !unit.trim() || unitCell.numeric) throw new Error("INVALID_UNIT · " + unitCell.address);
        const cost = row.cells.get(profile.measure);
        const amount = measure(cost);
        const {integer, scale, source: sourceAmount} = amount;
        const {paths, events} = expandPaths(row, stages, last.recipientKey);
        const withRecipient = paths.filter(path => path.hops.every(Boolean)).map(path => {
            const id = json(["A02-path-1", profile.profileId, profile.version, key.map(tagged),
                path.hops.map(member => member.key.map(tagged))]);
            seen.add(id);
            return {...path, id, recipientCells: last.recipientKey.map(column => path.row.cells.get(column))};
        });
        const complete = withRecipient.filter(item => item.hops.at(-1).recipientComplete).length;
        const count = withRecipient.length;
        const outputPaths = paths.length;
        const joinedValue = integer * BigInt(outputPaths);
        const joined = decimalText(joinedValue, scale, sourceAmount.startsWith("-") && joinedValue === 0n);
        let distribution = "unassigned";
        let roundingRemainder = null;
        if (complete) {
            distribution = "ambiguous";
            if (complete === outputPaths && events.every(event => event.withinBounds && event.dropReason === null)) {
                if (profile.allocation === "single" && count === 1) distribution = "unique";
                if (profile.allocation === "split") {
                    roundingRemainder = allocateSplit(withRecipient, shares, amount, profile.scale);
                    if (roundingRemainder !== null) distribution = "allocated";
                    else issues.push({code: "INVALID_SHARES", address: row.address});
                }
            }
        }
        // EDWall 3D serializes several linked geometries into one GlobalId cell.
        // Keep the exact cell for review. Never count it as one unique recipient.
        if (modelIds && withRecipient.some(item => String(item.recipientCells[0].value).includes(","))) {
            distribution = "ambiguous";
            issues.push({code: "MULTIPLE_GLOBAL_IDS", address: row.address});
        }
        if (profile.measureKind === "ratio") {
            const denominator = row.cells.get(options.denominator);
            const divisor = measure(denominator);
            const bucket = ratios.get(unit) ?? {numerator: 0n, denominator: 0n, pending: false, used: false};
            const confirmed = ["unique", "allocated"].includes(distribution);
            ratioInputs.push({key, unit, numerator: sourceAmount, numeratorAddress: cost.address,
                              denominator: divisor.source, denominatorAddress: denominator.address, confirmed});
            if (confirmed) {
                bucket.numerator += fixed(sourceAmount);
                bucket.denominator += fixed(divisor.source);
                bucket.used = true;
            } else bucket.pending = true;
            ratios.set(unit, bucket);
        }
        const locator = [cost.address, unitCell.address];
        const base = {sourceKey, unit, distribution};
        details.push({...base, record: "source", amount: sourceAmount,
                      addresses: json([row.address, ...locator]),
                      details: json({joined, roundingRemainder})});
        for (const event of events) {
            const value = integer * BigInt(event.outputPaths);
            const eventAmount = decimalText(value, scale, sourceAmount.startsWith("-") && value === 0n);
            details.push({...base, record: "transition", step: String(event.step),
                path: json(event.incoming.map(member => member?.key ?? null)), amount: eventAmount,
                addresses: json(event.rightAddresses), details: json({...event, joined: eventAmount})});
        }
        for (const item of withRecipient) {
            const end = item.hops.at(-1);
            const one = end.key[0];
            const assignment = end.key.length === 1
                ? one instanceof DecimalKey ? one.python() : typeof one === "boolean" ? one ? "True" : "False" : String(one)
                : "[" + end.key.map(value => value instanceof DecimalKey ? json(value.python()) : json(value)).join(", ") + "]";
            const pathAddresses = [...item.hops.map(member => member.address), ...item.recipientCells.map(cell => cell.address)];
            locator.push(...pathAddresses);
            const {roundedAmount, ...allocation} = item.allocation ?? {};
            details.push({...base, record: "recipient", step: String(stages.length), path: item.id, assignment,
                          recipient: json(item.recipientCells.map(originalValue)),
                          amount: roundedAmount ?? sourceAmount, addresses: json(pathAddresses),
                          details: json({complete: end.recipientComplete, ...allocation})});
        }
        rows.push({id: key.length === 1 && typeof key[0] === "string" ? key[0] : sourceKey, source: sourceAmount, unit,
                   matches: count, joined, distribution, locators: [...new Set(locator)]});
        const bucket = totals.get(unit) ?? Object.fromEntries(
            ["source", "joined", "assigned", "ambiguous", "unassigned"].map(name => [name, [0n, 0]]));
        for (const [name, addend] of [["source", integer], ["joined", joinedValue],
                                     [["unique", "allocated"].includes(distribution) ? "assigned" : distribution, integer]]) {
            bucket[name] = addAmount(bucket[name], addend, scale);
        }
        totals.set(unit, bucket);
    }
    if ([...shares.keys()].some(id => !seen.has(id))) issues.push({code: "INVALID_SHARES", address: "shares"});
    for (const stage of stages) {
        for (const item of stage.exclusions) {
            details.push({record: "excludedKeys", addresses: json([item.address]), details: json(item)});
        }
    }
    for (const stage of stages) {
        for (const {row, joined} of stage.tableRows.filter(entry => !stage.used.has(entry.row.index))) {
            details.push({record: "rightOrphans", addresses: json([row.address]), details: json({
                code: "RIGHT_ORPHAN", side: "right", table: stage.right.name, address: row.address, row: row.index,
                addresses: [row.address], step: stage.index, key: keyEvidence(row, stage.step.rightKey,
                    rightKinds(stage.step, stage.step.rightKey)),
                display: joined.map(value => displayKey(value)), message: stage.index ?
                    "right row has no matching path; no contribution" : "right row has no matching source record; no contribution",
            })});
        }
    }
    const unitTotals = [...totals.keys()].sort().map(id => {
        return {id, ...Object.fromEntries(Object.entries(totals.get(id)).map(([name, [value, scale]]) =>
            [name, decimalText(value, scale)]))};
    });
    const measures = additionalMeasures(profile, ratios, unitTotals, options, issues, ratioInputs);
    return {profile, inputSelection: {sourceSheet: source.sheet, rightSheets: rights.map(table => table.sheet)}, details, measures,
            calculation: {approvalBlocked: issues.length > 0 || rows.some(row => ["ambiguous", "unassigned"].includes(row.distribution))
                || unitTotals.length !== 1 || measures.ratio?.approvalBlocked === true,
                issues},
            reconciliation: {kind: "reconciliation",
                meta: {asOf, engine: "1.0.0", profile: profile.profileId, scope, mode: "full", snapshot: null},
                contributions: rows, totals: unitTotals, decisions: [], attributes: []}};
}

function writeDetail(report) {
    const escape = text => /[",\r\n]/.test(text) ? '"' + text.replaceAll('"', '""') + '"' : text;
    return [detailFields, ...report.details.map(entry => detailFields.map(field => entry[field] ?? ""))]
        .map(row => row.map(escape).join(",")).join("\r\n") + "\r\n";
}

function compareView(report, text) {
    const [header, ...rows] = csvRecords(text.replace(/^\uFEFF/, ""), true);
    if (json(header) !== json(detailFields) || rows.some(row => row.length !== detailFields.length)) {
        throw new Error("INVALID_VIEW");
    }
    const counts = new Map();
    const actual = rows.map(row => json(row));
    const expected = report.details.map(row => json(detailFields.map(field => row[field] ?? "")));
    for (const row of expected) counts.set(row, (counts.get(row) ?? 0) + 1);
    for (const row of actual) counts.set(row, (counts.get(row) ?? 0) - 1);
    let differenceCount = 0;
    const samples = [];
    for (const [row, count] of counts) {
        if (!count) continue;
        differenceCount += Math.abs(count);
        if (samples.length < 20) {
            samples.push({direction: count > 0 ? "missing" : "additional", count: Math.abs(count),
                          record: Object.fromEntries(JSON.parse(row).map((value, index) => [detailFields[index], value]))});
        }
    }
    return {status: differenceCount ? "VIEW_MISMATCH" : "MATCH", differenceCount, samples,
            approvalBlocked: Boolean(differenceCount) || report.calculation.approvalBlocked};
}
