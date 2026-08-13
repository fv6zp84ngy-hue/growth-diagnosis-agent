"""Small, deterministic validator for the public JSON contract subset.

This is intentionally not a general JSON Schema implementation.  Stage 1 only
needs the keywords used by the checked-in contracts so later runtime components
can depend on a stable, standard-library-only boundary.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    """Load UTF-8 JSON without silently accepting malformed contract assets."""

    return json.loads(path.read_text(encoding="utf-8"))


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def validate_document(document: Any, schema: dict[str, Any], *, path: str = "$", root_schema: dict[str, Any] | None = None) -> list[str]:
    """Return human-readable errors for the supported contract keywords."""

    errors: list[str] = []
    root_schema = root_schema or schema
    if "$ref" in schema:
        ref = schema["$ref"]
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            schema = root_schema.get("$defs", {}).get(ref.split("#/$defs/", 1)[1], {})
    if "anyOf" in schema:
        alternatives = [validate_document(document, option, path=path, root_schema=root_schema) for option in schema["anyOf"]]
        if not any(not errors_for_option for errors_for_option in alternatives):
            return [f"{path}: does not match anyOf alternatives"]
        return []
    expected_type = schema.get("type")
    if expected_type is not None:
        expected_types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_type_matches(document, candidate) for candidate in expected_types):
            return [f"{path}: expected type {expected_types}, got {type(document).__name__}"]

    if "enum" in schema and document not in schema["enum"]:
        errors.append(f"{path}: value is not one of {schema['enum']}")
    if "const" in schema and document != schema["const"]:
        errors.append(f"{path}: value does not equal const")
    if isinstance(document, str):
        if "minLength" in schema and len(document) < schema["minLength"]:
            errors.append(f"{path}: string is shorter than {schema['minLength']}")
        if "pattern" in schema and re.fullmatch(schema["pattern"], document) is None:
            errors.append(f"{path}: does not match required pattern")
    if isinstance(document, (int, float)) and not isinstance(document, bool):
        if "minimum" in schema and document < schema["minimum"]:
            errors.append(f"{path}: number is below minimum {schema['minimum']}")
    if isinstance(document, list):
        if "minItems" in schema and len(document) < schema["minItems"]:
            errors.append(f"{path}: array has fewer than {schema['minItems']} item(s)")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(document):
                errors.extend(validate_document(item, item_schema, path=f"{path}[{index}]", root_schema=root_schema))
    if isinstance(document, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in document:
                errors.append(f"{path}: missing required key {key!r}")
        properties = schema.get("properties", {})
        for key, value in document.items():
            child_path = f"{path}.{key}"
            if key in properties:
                errors.extend(validate_document(value, properties[key], path=child_path, root_schema=root_schema))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{child_path}: additional property is not allowed")
    return errors


def validate_file(document_path: Path, schema_path: Path) -> list[str]:
    """Validate one JSON document and prefix errors with the document name."""

    try:
        document = load_json(document_path)
        schema = load_json(schema_path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"{document_path}: cannot load JSON: {exc}"]
    if not isinstance(schema, dict):
        return [f"{schema_path}: schema root must be an object"]
    return [f"{document_path}: {error}" for error in validate_document(document, schema)]
