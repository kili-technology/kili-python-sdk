"""The catalog decides what of the schema the generated code can name."""

import pytest
from codegen.curation import (
    CatalogError,
    add_selectable,
    check_added_fields,
    check_catalog,
    collect_usage,
    curate_schema,
)
from codegen.selectable import listed_fields
from graphql import parse, print_schema

from tests.unit.codegen.conftest import MEDIA_OPERATION, OPERATIONS, TYPES

INPUTS = {
    "BookWhere": ["id", "titleContains", "author", "status"],
    "AuthorWhere": ["id"],
    "BookData": ["title", "isbn"],
}
SELECTABLE = {"Query": {"books": ["where", "first", "skip"]}}


def curate(schema, types=TYPES, operations=OPERATIONS, inputs=None, selectable=None):
    document = parse(types + operations)
    check_catalog(schema, document)
    usage = collect_usage(schema, document)
    add_selectable(
        schema, usage, SELECTABLE if selectable is None else selectable, listed_fields(document)
    )
    return curate_schema(schema, usage, INPUTS if inputs is None else inputs)


def test_the_curated_schema_holds_what_the_catalog_names_and_nothing_else(toy_schema):
    curated = curate(toy_schema)

    assert set(curated.type_map["Book"].fields) == {
        "id",
        "title",
        "isbn",
        "isbn13Check",
        "s3Key",
        "jsonNotes",
        "status",
        "author",
        "reviews",
        "barcode",
        "edition",
    }
    assert set(curated.type_map["Author"].fields) == {"id", "fullName"}
    assert set(curated.type_map["Query"].fields) == {"books", "countBooks", "shelf"}
    assert set(curated.type_map["Mutation"].fields) == {"updateBook"}
    printed = print_schema(curated)
    for hidden in ("internalCost", "secretPhone", "Hidden", "internalFlag", "Node"):
        assert hidden not in printed


def test_a_field_keeps_the_arguments_the_catalog_passes(toy_schema):
    curated = curate(toy_schema)

    assert set(curated.type_map["Query"].fields["books"].args) == {"where", "first", "skip"}
    assert not curated.type_map["Book"].fields["reviews"].args


def test_an_input_type_keeps_its_listed_fields(toy_schema):
    curated = curate(toy_schema)

    assert set(curated.type_map["BookWhere"].fields) == {"id", "titleContains", "author", "status"}
    assert set(curated.type_map["AuthorWhere"].fields) == {"id"}
    assert set(curated.type_map["BookData"].fields) == {"title", "isbn"}


@pytest.mark.parametrize(
    ("types", "message"),
    [
        (TYPES.replace("fragment Book on Book", "fragment Novel on Book"), "named after its type"),
        (
            TYPES.replace("author {\n    ...Author\n  }\n  reviews", "author { id }\n  reviews"),
            "...Author",
        ),
        (TYPES.replace("  isbn\n", "  short: isbn\n"), "listed bare"),
        (TYPES + "fragment Node on Node { id }", "interface or a union"),
    ],
)
def test_a_fragment_that_breaks_the_rules_is_refused(toy_schema, types, message):
    with pytest.raises(CatalogError, match=message):
        curate(toy_schema, types=types)


def test_an_operation_reads_a_field_no_fragment_lists(toy_schema):
    curated = curate(toy_schema)

    book = curated.type_map["Book"]
    assert "barcode" in book.fields  # read by ShelfBarcodes only
    assert "internalCost" not in book.fields
    assert set(curated.type_map["Shelf"].fields) == {"id", "books"}


def test_an_operation_the_schema_refuses_is_reported(toy_schema):
    with pytest.raises(CatalogError, match="Cannot query field 'nope'"):
        curate(toy_schema, operations="query Nope { nope }")


@pytest.mark.parametrize(
    ("inputs", "message"),
    [
        ({**INPUTS, "AuthorWhere": None}, "input type AuthorWhere is used but its fields"),
        ({**INPUTS, "BookData": ["isbn"]}, "BookData: title is required"),
        ({**INPUTS, "BookData": ["title", "pages"]}, "BookData has no field pages"),
        ({**INPUTS, "ShelfWhere": ["id"]}, "used by no operation: ShelfWhere"),
    ],
)
def test_the_inputs_must_be_listed_exactly(toy_schema, inputs, message):
    inputs = {name: fields for name, fields in inputs.items() if fields is not None}

    with pytest.raises(CatalogError, match=message):
        curate(toy_schema, inputs=inputs)


@pytest.mark.parametrize(
    ("selectable", "message"),
    [
        ({"Query": {"magazines": []}}, "Query has no field magazines"),
        ({"Query": {"books": ["where", "first", "skip", "page"]}}, "has no argument page"),
        ({"Query": {"books": ["where"]}}, "requires first, skip"),
        ({"Query": {"shelf": ["id"]}}, "returns Shelf, which has no fragment"),
        ({"Book": {"title": []}}, "Book is not a root type"),
    ],
)
def test_the_selectable_fields_must_exist_and_be_readable(toy_schema, selectable, message):
    with pytest.raises(CatalogError, match=message):
        curate(toy_schema, selectable=selectable)


def test_a_field_the_sdk_adds_to_a_selection_must_exist(toy_schema):
    check_added_fields(toy_schema, {"Book": ["title"]})

    with pytest.raises(CatalogError, match="added_fields: Book has no field pages"):
        check_added_fields(toy_schema, {"Book": ["title", "pages"]})
    with pytest.raises(CatalogError, match="added_fields: Magazine is not an object type"):
        check_added_fields(toy_schema, {"Magazine": ["title"]})


def test_an_operation_can_read_an_interface_and_objects_without_fragment(toy_schema):
    curated = curate(toy_schema, operations=OPERATIONS + MEDIA_OPERATION)

    assert set(curated.type_map["Media"].fields) == {"id", "title"}
    assert set(curated.type_map["Film"].fields) == {"id", "title", "minutes"}
    # an object the operation does not name stays, with the fields of the interface
    assert set(curated.type_map["Song"].fields) == {"id", "title"}
    assert [interface.name for interface in curated.type_map["Song"].interfaces] == ["Media"]
    assert "internalBarcode" not in print_schema(curated)


def test_a_fragment_on_an_interface_is_refused(toy_schema):
    with pytest.raises(CatalogError, match="Media is an interface or a union"):
        curate(toy_schema, types=TYPES + "fragment Media on Media { id }")
