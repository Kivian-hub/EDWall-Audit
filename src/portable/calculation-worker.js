function defaultProfile(source, right) {
    const ref = table => ({path: table.name, address: table.name, version: "Unspecified", sha256: table.sha256});
    return {profileId: "PS-01", version: "1.0.0", sourceRef: ref(source), grain: ["work_id"],
            measure: "cost", unitField: "currency", measureKind: "sum", allocation: "single", scale: 2,
            rounding: "HALF_EVEN", steps: [{rightRef: ref(right), rightRowKey: ["assignment_id"],
                leftKey: ["work_id"], rightKey: ["work_id"], keyTypes: [{left: "text", right: "text"}],
                join: "inner", minMatches: 1, maxMatches: 1, recipientKey: ["contractor"], filters: []}]};
}

// CSV parsing and reconciliation run off the UI thread.
// The window resolves workbook relationships. Large Tag Register sheets are
// inflated only here so cancellation also stops parsing and releases the rows.
self.onmessage = async ({data}) => {
    try {
        const {inputs, scope, asOf} = data;
        let {restored} = data;
        let sourceFile;
        if (data.model) {
            const table = await readTagRegister(data.model.table);
            const prepared = await modelProfile(table, data.model);
            restored = prepared.restored;
            sourceFile = prepared.file;
            inputs.push({table: prepared.source}, {table});
        }
        const [source, ...rights] = await Promise.all(inputs.map(input =>
            input.table?.tagSheet ? readTagRegister(input.table) : input.table ?? readInput(input.file, input.sheet)));
        if (restored?.inputSelection &&
            (restored.inputSelection.sourceSheet !== source.sheet ||
             json(restored.inputSelection.rightSheets) !== json(rights.map(table => table.sheet)))) {
            throw new Error("WORKSHEET_MISMATCH");
        }
        if (!restored && rights.length !== 1) throw new Error("UNSUPPORTED_PROFILE");
        const profile = restored?.profile ?? defaultProfile(source, rights[0]);
        if (!data.model) {
            const mapping = inputMapping(profile, [source,...rights], restored?.calculationOptions, restored?.inputSchema);
            self.postMessage({mapping});
            if (mapping.blocked || data.preview) {
                self.postMessage({result:null});
                return;
            }
        }
        const oldModel = !data.model && rights.length === 1 && inputs[1].table?.tagSheet &&
            rights[0].columns.length === 11 && rights[0].columns.includes("GlobalId") &&
            rights[0].columns.includes("3D");
        if (oldModel && data.confirmedProject !== scope) throw Error("BIND_MODEL");
        const steps = reconciliationSteps(profile,
            source, rights, scope, asOf, restored?.calculationOptions, true, oldModel || (!!data.model && data.model.project === undefined));
        let step = steps.next();
        while (!step.done) {
            self.postMessage({progress: step.value});
            await new Promise(resolve => setTimeout(resolve, 0));
            step = steps.next();
        }
        if (!data.model) collectSourceAnchors(source, step.value);
        self.postMessage({result: data.model ? {result: step.value, sourceFile, restored} : step.value});
    } catch (error) {
        self.postMessage({error: error.message || "WORKER_FAILED"});
    }
};
