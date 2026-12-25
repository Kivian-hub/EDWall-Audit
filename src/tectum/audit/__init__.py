"""Audit module: profiles, key preview and reconciliation calculations."""
from .profile import (
    Cell,
    EMPTY_KEY,
    GRAIN_CONFLICT,
    KEY_TYPE,
    LEADING_ZERO_LOST,
    MIXED_SCRIPT_TAG,
    ProfileError,
    RIGHT_ID_CONFLICT,
    RIGHT_ORPHAN,
    Row,
    Table,
    apply_filters,
    cell_address,
    column_letter,
    derive_profile,
    file_reference,
    load_csv,
    make_table,
    preview_profile,
    ps01_profile,
    sha256_file,
    validate_profile,
)

__all__ = [
    "Cell", "EMPTY_KEY", "GRAIN_CONFLICT", "KEY_TYPE", "LEADING_ZERO_LOST",
    "MIXED_SCRIPT_TAG", "ProfileError", "RIGHT_ID_CONFLICT", "RIGHT_ORPHAN",
    "Row", "Table", "apply_filters", "cell_address", "column_letter",
    "derive_profile", "file_reference", "load_csv", "make_table",
    "preview_profile", "ps01_profile", "sha256_file", "validate_profile",
]

from .templates import (
    MAX_DOCUMENT_BYTES,
    PARSE_TIMEOUT_SECONDS,
    TemplateError,
    TemplateRegistry,
    extract_json,
    parse_limits,
    extract_registered_json,
    extract_registered_original,
    load_json_document,
    resolve_pointer,
    template_kind,
    template_sha256,
    validate_template,
)
from .xlsx_templates import (
    extract_registered_xlsx,
    extract_xlsx,
    validate_xlsx_template,
)
from .xml_templates import (
    extract_registered_xml,
    extract_xml,
    validate_xml_template,
)
from .regex_templates import (
    extract_regex,
    extract_registered_regex,
    validate_regex_template,
)
from .docx_templates import (
    extract_docx,
    extract_registered_docx,
    validate_docx_template,
)
from .pdf_templates import (
    extract_pdf,
    extract_registered_pdf,
    validate_pdf_template,
)
from .equipment_registry import (
    build_equipment_registry,
    build_equipment_registry_from_views,
    find_source_conflicts,
    stable_position_id,
)
from .standard_rules import StandardRuleError, evaluate_standard
from .cfihos_model import (
    StandardModelError,
    class_chain,
    class_properties,
    has_class_relation,
    load_model,
    validate_model,
)
from .registry_graph import (
    GRAPH_SCHEMA,
    RegistryGraphError,
    active_instance_ids,
    hierarchy_chain,
    validate_registry_graph,
)
from .issue_ledger import (
    IssueLedger,
    IssueLedgerError,
    StatusBoard,
    issue_id,
    issue_key,
)
from .projection import (
    ProjectionError,
    build_local_projection,
    build_quality_projection,
    projection_digest,
    to_contracts_payload,
)
from .inbound_register import InboundConflict, InboundRegister, validate_e14_snapshot
from .return_intake import ReturnDataConflict, ReturnDataIntake, validate_return_data_payload
from .e02_intake import (
    E02IntakeError,
    E02_KIND,
    E02_SCHEMA,
    E02_ZIP_SCHEMA,
    ingest_e02_native_zip,
    ingest_e02_standard,
)
from .e31_intake import (
    E31IntakeError,
    E31_PURPOSE,
    E31_SCHEMA,
    ingest_e31_conflict_review,
)
from .report_templates import REPORT_TEMPLATES, ReportTemplateError, build_report, to_csv

__all__ += [
    "MAX_DOCUMENT_BYTES", "PARSE_TIMEOUT_SECONDS", "parse_limits",
    "TemplateError", "TemplateRegistry", "extract_json", "extract_registered_json",
    "extract_registered_original", "extract_registered_xlsx", "extract_registered_xml",
    "extract_docx", "extract_registered_docx", "extract_regex", "extract_registered_regex",
    "extract_pdf", "extract_registered_pdf", "extract_xlsx", "extract_xml",
    "load_json_document", "resolve_pointer", "template_kind", "template_sha256",
    "validate_docx_template", "validate_pdf_template", "validate_regex_template",
    "validate_template", "validate_xlsx_template", "validate_xml_template",
    "build_equipment_registry", "build_equipment_registry_from_views",
    "find_source_conflicts", "stable_position_id", "StandardRuleError", "evaluate_standard",
    "StandardModelError", "class_chain", "class_properties", "has_class_relation",
    "load_model", "validate_model", "GRAPH_SCHEMA", "RegistryGraphError",
    "active_instance_ids", "hierarchy_chain", "validate_registry_graph",
    "IssueLedger", "IssueLedgerError", "StatusBoard", "issue_id", "issue_key",
    "ProjectionError", "build_local_projection", "build_quality_projection", "projection_digest", "to_contracts_payload",
    "InboundConflict", "InboundRegister", "validate_e14_snapshot",
    "ReturnDataConflict", "ReturnDataIntake", "validate_return_data_payload",
    "E02IntakeError", "E02_KIND", "E02_SCHEMA", "E02_ZIP_SCHEMA",
    "ingest_e02_native_zip", "ingest_e02_standard",
    "E31IntakeError", "E31_PURPOSE", "E31_SCHEMA", "ingest_e31_conflict_review",
    "REPORT_TEMPLATES", "ReportTemplateError", "build_report", "to_csv",
]
