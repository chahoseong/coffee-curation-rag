import json
from copy import deepcopy
from decimal import Decimal
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from coffee_curation.ingestion.standardization import (
    CoffeeValidationError,
    SchemaDefinitionError,
    SchemaLoadError,
    validate_coffee_schema,
    validator,
)

type Record = dict[str, Any]


@pytest.fixture
def record() -> Record:
    return {
        "source": {
            "dataset_id": "example",
            "snapshot_id": "12345678-1234-4abc-9abc-0123456789ab",
            "coffee_id": {"page": 123, "code": "abc"},
            "roastery_id": "shop",
            "resources": ["catalog.json", "products/coffee.json"],
        },
        "coffee": {
            "name": "테스트",
            "english_name": "Test",
            "composition_type": "BLEND",
            "is_decaf": False,
            "roast_level": "LIGHT",
            "original_roast_level": "Light",
            "bean_components": [
                {
                    "country_code": "ET",
                    "region": "Region",
                    "farm": "Farm",
                    "processing_facility": "Mill",
                    "producer": "Producer",
                    "varieties": ["Example"],
                    "process": "Natural",
                    "altitude": {"min_meters": Decimal("1200.1"), "max_meters": 1800},
                    "lot": "A",
                    "ratio_percent": Decimal("99.999999999999999999999999"),
                }
            ],
            "curation": {
                "headline": ["Example"],
                "cup_notes": ["깊은 꿀", "꿀", "깊은 꿀"],
                "ratings": [
                    {
                        "label": "산미",
                        "value": Decimal("3.50"),
                        "min_value": 1,
                        "max_value": 5,
                    }
                ],
                "description": ["Description"],
                "story": ["Story"],
            },
            "purchase_info": {
                "retailer_name": "Shop",
                "page_url": "https://example.org/coffee?id=1",
                "available": True,
                "options": [
                    {
                        "weight_grams": 200,
                        "price": Decimal("10.1234567890123456789012345"),
                        "currency": "USD",
                        "available": False,
                    }
                ],
            },
        },
    }


def test_full_record_and_reuse(record: Record) -> None:
    before = deepcopy(record)
    price = record["coffee"]["purchase_info"]["options"][0]["price"]
    validate_coffee_schema(record)
    first = validator._get_validator()
    validate_coffee_schema(record)
    assert first is validator._get_validator()
    assert record == before
    assert record["coffee"]["purchase_info"]["options"][0]["price"] is price


def test_minimal_record(record: Record) -> None:
    record["source"].update(
        dataset_id="other", coffee_id={"sku": "A"}, roastery_id=None
    )
    record["coffee"].update(
        english_name=None,
        composition_type=None,
        is_decaf=None,
        roast_level=None,
        original_roast_level=None,
        bean_components=[],
        purchase_info=None,
        curation=dict(
            headline=[], cup_notes=[], ratings=[], description=["단독 설명"], story=[]
        ),
    )
    validate_coffee_schema(record)


def test_ratio_only(record: Record) -> None:
    bean = record["coffee"]["bean_components"][0]
    bean.update(dict.fromkeys(bean))
    bean.update(varieties=[], ratio_percent=Decimal("100"))
    validate_coffee_schema(record)
    bean["ratio_percent"] = None
    with pytest.raises(CoffeeValidationError) as exc:
        validate_coffee_schema(record)
    assert exc.value.issues[0].path == ("coffee", "bean_components", 0)
    assert exc.value.issues[0].keyword == "not"


def test_schema_example() -> None:
    resource = files("coffee_curation.ingestion.standardization").joinpath(
        "schemas", "coffee.schema.json"
    )
    schema = json.loads(resource.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    for example in schema["examples"]:
        validate_coffee_schema(example)


def test_schema_only(record: Record) -> None:
    coffee = record["coffee"]
    coffee["roast_level"] = None
    coffee["curation"]["ratings"][0].update(value=10, min_value=6, max_value=5)
    bean = coffee["bean_components"][0]
    bean["altitude"].update(min_meters=2000, max_meters=1000)
    coffee["bean_components"].append(deepcopy(bean))
    record["source"]["resources"] = ["not-in-manifest.json"]
    validate_coffee_schema(record)


@pytest.mark.parametrize(
    "altitude",
    [
        None,
        {"min_meters": 1800, "max_meters": None},
        {"min_meters": None, "max_meters": 2000},
    ],
)
def test_valid_altitude(record: Record, altitude: object) -> None:
    record["coffee"]["bean_components"][0]["altitude"] = altitude
    validate_coffee_schema(record)


@pytest.mark.parametrize(
    ("altitude", "message"),
    [
        ("1800m", "Expected an object or null."),
        ([], "Expected an object or null."),
        (1800, "Expected an object or null."),
        (
            {"min_meters": None, "max_meters": None},
            "Provide at least one altitude bound.",
        ),
    ],
)
def test_invalid_altitude(record: Record, altitude: object, message: str) -> None:
    record["coffee"]["bean_components"][0]["altitude"] = altitude
    with pytest.raises(CoffeeValidationError) as exc:
        validate_coffee_schema(record)
    (issue,) = exc.value.issues
    assert issue.path == ("coffee", "bean_components", 0, "altitude")
    assert issue.keyword == "anyOf"
    assert issue.message == message


def test_optional_values(record: Record) -> None:
    coffee = record["coffee"]
    coffee["bean_components"][0]["altitude"]["min_meters"] = None
    coffee["purchase_info"]["options"][0].update(price=0, available=None)
    coffee["curation"].update(description=[], story=[], headline=[], ratings=[])
    validate_coffee_schema(record)
    coffee["purchase_info"].update(options=[], available=None)
    validate_coffee_schema(record)


@pytest.mark.parametrize(
    "resources",
    [
        [],
        ["a", "a"],
        [".."],
        ["../a"],
        ["a/../b"],
        ["a/./b"],
        ["a//b"],
        ["a/"],
        ["/b"],
        ["C:/path"],
        ["https://example.org/a"],
        ["a\\b"],
        ["a/ /b"],
        ["  /b"],
        ["a/　"],
        ["a\x00b"],
        ["a\x1fb"],
        ["a\x7fb"],
        ["a\n"],
        ["a\tb"],
    ],
)
def test_invalid_resources(record: Record, resources: list[str]) -> None:
    record["source"]["resources"] = resources
    with pytest.raises(CoffeeValidationError) as exc:
        validate_coffee_schema(record)
    assert exc.value.issues[0].path[:2] == ("source", "resources")


@pytest.mark.parametrize(
    ("field", "value", "keyword"),
    [
        ("extra", 1, "additionalProperties"),
        ("source.coffee_id", {}, "minProperties"),
        ("source.snapshot_id", "not-a-uuid", "format"),
        ("coffee.name", None, "type"),
        ("coffee.name", "", "pattern"),
        ("coffee.name", " \t", "pattern"),
        ("coffee.english_name", 5, "type"),
        ("coffee.roast_level", "SUPER_LIGHT", "enum"),
        ("coffee.composition_type", "other", "enum"),
        ("coffee.is_decaf", 1, "type"),
        ("coffee.curation.cup_notes.0", " ", "pattern"),
        ("coffee.curation.ratings.0.value", Decimal("NaN"), "type"),
        ("coffee.curation.ratings.0.value", float("-inf"), "type"),
        ("coffee.bean_components.0.country_code", "Et", "pattern"),
        (
            "coffee.bean_components.0.altitude",
            {"min_meters": None, "max_meters": None},
            "anyOf",
        ),
        ("coffee.bean_components.0.ratio_percent", 0, "exclusiveMinimum"),
        (
            "coffee.bean_components.0.ratio_percent",
            Decimal("100.00000000000000000001"),
            "maximum",
        ),
        ("coffee.purchase_info.page_url", "ftp://example.org", "pattern"),
        ("coffee.purchase_info.page_url", "https://example.org/%ZZ", "format"),
        ("coffee.purchase_info.options.0.price", -1, "minimum"),
        ("coffee.purchase_info.options.0.price", True, "type"),
        ("coffee.purchase_info.options.0.price", "100", "type"),
        ("coffee.purchase_info.options.0.price", Decimal("Infinity"), "type"),
        ("coffee.purchase_info.options.0.price", Decimal("NaN"), "type"),
        ("coffee.purchase_info.options.0.price", float("nan"), "type"),
        ("coffee.purchase_info.options.0.weight_grams", 0, "minimum"),
        ("coffee.purchase_info.options.0.weight_grams", -10, "minimum"),
        ("coffee.purchase_info.options.0.weight_grams", 1.5, "type"),
        ("coffee.purchase_info.options.0.currency", "krw", "pattern"),
        ("coffee.purchase_info.options.0.extra", "private", "additionalProperties"),
    ],
)
def test_invalid_field(record: Record, field: str, value: object, keyword: str) -> None:
    path = tuple(int(key) if key.isdigit() else key for key in field.split("."))
    parent: Any = record
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    with pytest.raises(CoffeeValidationError) as exc:
        validate_coffee_schema(record)
    assert (path, keyword) in {(i.path, i.keyword) for i in exc.value.issues}


def test_multiple_errors_without_data_leak(record: Record) -> None:
    coffee = record["coffee"]
    del coffee["name"], coffee["english_name"]
    coffee["original_roast_level"] = None
    coffee["curation"].update(cup_notes=[], description=[])
    coffee["purchase_info"]["options"][0]["price"] = "private-value"
    before = deepcopy(record)
    with pytest.raises(CoffeeValidationError) as exc:
        validate_coffee_schema(record)
    issues = exc.value.issues
    assert len(issues) == 5
    assert {i.path for i in issues} == {
        ("coffee", "name"),
        ("coffee", "english_name"),
        ("coffee", "roast_level"),
        ("coffee", "curation"),
        ("coffee", "purchase_info", "options", 0, "price"),
    }
    assert "private-value" not in str(exc.value) + repr(issues)
    assert record == before


def test_outside_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, record: Record
) -> None:
    monkeypatch.chdir(tmp_path)
    validator._get_validator.cache_clear()
    validate_coffee_schema(record)


@pytest.mark.parametrize(
    ("contents", "exception"),
    [
        (None, SchemaLoadError),
        (b"{", SchemaLoadError),
        (b"\xff", SchemaLoadError),
        (b"{}", SchemaDefinitionError),
        (
            b'{"$schema":"https://json-schema.org/draft/2020-12/schema","type":"unknown"}',
            SchemaDefinitionError,
        ),
        (
            b'{"$schema":"https://json-schema.org/draft/2020-12/schema","$ref":"#/$defs/missing"}',
            SchemaDefinitionError,
        ),
    ],
)
def test_invalid_schema(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    contents: bytes | None,
    exception: type[Exception],
) -> None:
    if contents is not None:
        (tmp_path / "schemas").mkdir()
        (tmp_path / "schemas" / "coffee.schema.json").write_bytes(contents)
    monkeypatch.setattr(validator, "files", lambda package: tmp_path)
    validator._get_validator.cache_clear()
    with pytest.raises(exception):
        validate_coffee_schema({})
