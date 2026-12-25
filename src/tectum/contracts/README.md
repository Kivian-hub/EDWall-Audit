# Local exchange 1.1.0

Use one Exchange(project_id) for the trusted project context. read_all(paths)
checks a batch in dependency order and returns detached packages in caller
order. A failed batch adds no identities. read(path) also resolves earlier
inputs in the session. To rebuild the session, supply all pinned directories.
Persist identity bindings and enforce permissions in the catalog. A decoder
does not perform activation.

write(new_directory, manifest, payload, attachments) generates the files list
from a mapping of data/... names to bytes. The caller supplies the creation time
and immutable identifiers. copy(new_directory, package) replays checked bytes
without serialization. Both require an existing trusted output parent.
Use package.reference for inputs. A changed manifest requires a new identity.
ContractError exposes code, locator, expected, action and retryable.

The offline validator implements the keywords in the bundled Draft 7 schemas.
It only loads the shipped schemas. Record arrays in attributes use the logical
schema filenames without .schema.json. Repeated fields are joined by keys.
The Rule target is applicability or applicability.target. Its evaluator holds
field, relation, argument, unit and supported. The delivery projection uses
subject = entityId, field = propertyId, cell = Evidence locator or locator
suffix. Link edges use match or anchor ids. Decision arrays may be attached to
meta or to their own decisions/<id>. Unknown required.* attributes are retained
and block applicability, including on descendants. Applicability describes
contract checks only. Check current permissions, pinned resources and freshness
again at activation.

The training=True option enables synthetic examples. Only synthetic PS-01
gets the reduced logical profile. Payload 1.0.0 is read-only, limited to the
two old demo shapes. Synthetic input cannot authorize a production result.

For production Standard supply a trusted native_reader(format, original_bytes)
returning NativeExport with dictionary-validated typed tables indexed by primary
key tuples. The reader owns native archive limits, decoding, dictionary and
revision checks. The transport leaves inner bytes opaque. imports maps source
projects to authorized Impact projects. publicationId identifies the native
package_id. For production links supply snapshot_exists(project, snapshot,
model_revision, registry_revision) backed by the authorized snapshot store.
Both integrations fail closed if unavailable.
