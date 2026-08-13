"""Stable error categories for the phase-0 CLI."""


class GrowthDiagnosisError(Exception):
    """Base class for expected user-facing failures."""


class ConfigError(GrowthDiagnosisError):
    """The supplied diagnosis configuration is invalid."""


class InputError(GrowthDiagnosisError):
    """An input path or file cannot be read safely."""


class ContractError(GrowthDiagnosisError):
    """A required project contract is inconsistent."""


class OutputError(GrowthDiagnosisError):
    """An output cannot be created without overwriting or ambiguity."""
