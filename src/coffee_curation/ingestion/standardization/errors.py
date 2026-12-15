from dataclasses import dataclass


class CoffeeSchemaError(Exception):
    """The packaged coffee schema could not be initialized."""


class SchemaLoadError(CoffeeSchemaError):
    """The schema could not be read as UTF-8 JSON."""


class SchemaDefinitionError(CoffeeSchemaError):
    """The schema definition is invalid or unsupported."""


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    path: tuple[str | int, ...]
    keyword: str
    message: str


class CoffeeValidationError(ValueError):
    """A standardized coffee record violates the schema."""

    def __init__(self, issues: tuple[ValidationIssue, ...]) -> None:
        self.issues = issues
        super().__init__(f"Coffee validation failed with {len(issues)} issue(s).")
