import json
import math
from collections.abc import Callable, Iterator
from decimal import Decimal
from functools import cache
from importlib.resources import files

from jsonschema import Draft202012Validator, FormatChecker, validators
from jsonschema.exceptions import SchemaError, ValidationError

from .errors import (
    CoffeeValidationError,
    SchemaDefinitionError,
    SchemaLoadError,
    ValidationIssue,
)

_DRAFT = "https://json-schema.org/draft/2020-12/schema"


def _is_number(checker: object, value: object) -> bool:
    if isinstance(value, Decimal):
        return value.is_finite()
    if isinstance(value, float):
        return math.isfinite(value)
    return isinstance(value, int) and not isinstance(value, bool)


def _check_refs(node: object, definitions: dict[str, object]) -> None:
    # The coffee schema uses only direct references to its own definitions.
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if not ref.startswith("#/$defs/") or ref[8:] not in definitions:
                raise SchemaDefinitionError("Invalid local coffee schema reference.")
        for child in node.values():
            _check_refs(child, definitions)
    elif isinstance(node, list):
        for child in node:
            _check_refs(child, definitions)


@cache
def _get_validator() -> Draft202012Validator:
    try:
        resource = files(__package__).joinpath("schemas", "coffee.schema.json")
        schema = json.loads(resource.read_text(encoding="utf-8"), parse_float=Decimal)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise SchemaLoadError("Cannot load the coffee schema.") from None

    if not isinstance(schema, dict) or schema.get("$schema") != _DRAFT:
        raise SchemaDefinitionError("Expected a Draft 2020-12 coffee schema.")
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError:
        raise SchemaDefinitionError("Invalid coffee schema definition.") from None
    _check_refs(schema, schema.get("$defs", {}))
    checker = Draft202012Validator.TYPE_CHECKER.redefine("number", _is_number)
    extend: Callable[..., type[Draft202012Validator]] = validators.extend
    validator_class = extend(Draft202012Validator, type_checker=checker)
    return validator_class(schema, format_checker=FormatChecker(["uuid", "uri"]))


def _issues(error: ValidationError) -> Iterator[ValidationIssue]:
    path = tuple(error.absolute_path)
    keyword = str(error.validator)
    instance = error.instance
    rule = error.validator_value
    if keyword == "required" and isinstance(instance, dict) and isinstance(rule, list):
        for key in rule:
            if key not in instance:
                yield ValidationIssue(
                    (*path, key), keyword, "Required property is missing."
                )
        return
    if (
        keyword == "additionalProperties"
        and isinstance(instance, dict)
        and isinstance(error.schema, dict)
    ):
        for key in sorted(instance.keys() - error.schema["properties"].keys()):
            yield ValidationIssue((*path, key), keyword, "Unexpected property.")
        return
    if keyword == "anyOf":
        # Show the actual object errors instead of the alternative null branch.
        if (
            isinstance(instance, dict)
            and isinstance(rule, list)
            and {"type": "null"} in rule
        ):
            for child in error.context:
                if child.schema != {"type": "null"}:
                    yield from _issues(child)
            return
        if path[-1:] == ("curation",):
            message = "Provide at least one cup note or description."
        elif path[-1:] == ("altitude",) and isinstance(instance, dict):
            message = "Provide at least one altitude bound."
        else:
            message = "Expected an object or null."
    elif keyword == "not":
        message = "Provide at least one bean component value."
    elif keyword == "pattern":
        message = (
            "Expected non-blank text." if rule == r"\S" else "Invalid text format."
        )
    elif keyword == "uniqueItems":
        message = "Duplicate entries are not allowed."
    else:
        message = f"Expected {keyword}: {rule}."
    yield ValidationIssue(path, keyword, message)


def validate_coffee_schema(data: dict[str, object]) -> None:
    """Validate one standardized record without changing it."""
    errors = _get_validator().iter_errors(data)
    # A required violation is emitted for each missing key on the same object.
    issues = tuple(dict.fromkeys(issue for error in errors for issue in _issues(error)))
    if issues:
        raise CoffeeValidationError(issues)
