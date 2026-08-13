"""Growth Diagnosis Agent deterministic foundation package."""

PACKAGE_VERSION = "0.2.0"
CONFIG_VERSION = "0.1"
CANONICAL_SCHEMA_VERSION = "0.1"
METRIC_ENGINE_VERSION = "0.1"
RULE_ENGINE_VERSION = "0.2"
REPORT_SCHEMA_VERSION = "0.2"
CONSTRAINT_CONTRACT_VERSION = "0.2"

ENGINE_VERSIONS = {
    "package_version": PACKAGE_VERSION,
    "config_version": CONFIG_VERSION,
    "canonical_schema_version": CANONICAL_SCHEMA_VERSION,
    "metric_engine_version": METRIC_ENGINE_VERSION,
    "rule_engine_version": RULE_ENGINE_VERSION,
    "report_schema_version": REPORT_SCHEMA_VERSION,
}

__all__ = [
    "PACKAGE_VERSION",
    "CONFIG_VERSION",
    "CANONICAL_SCHEMA_VERSION",
    "METRIC_ENGINE_VERSION",
    "RULE_ENGINE_VERSION",
    "REPORT_SCHEMA_VERSION",
    "CONSTRAINT_CONTRACT_VERSION",
    "ENGINE_VERSIONS",
]
