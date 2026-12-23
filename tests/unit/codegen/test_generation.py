"""What `python -m codegen` writes, generated from a toy catalog and imported."""

import importlib
import importlib.util
from pathlib import Path

import pytest
from codegen.__main__ import compare, generate

from kili.domain_api.graphql.partial import FieldNotSelectedError, OpenEnum, PartialModel
from tests.unit.codegen.conftest import SCHEMA, listed_backwards, write_catalog

BOOK = {
    "id": "b1",
    "title": "Dune",
    "jsonNotes": '{"shelf": 3}',
    "status": "AVAILABLE",
    "author": {"fullName": "Frank Herbert"},
    "reviews": [{"grade": 5, "reviewer": None}],
}


def test_the_objects_of_the_catalog_are_partial_models(toy):
    book = toy.Book.model_validate(BOOK)

    assert isinstance(book, PartialModel)
    assert book.title == "Dune"
    assert book.author.full_name == "Frank Herbert"
    assert book.reviews[0].grade == 5
    assert book.reviews[0].reviewer is None
    with pytest.raises(FieldNotSelectedError, match="BookFields.isbn"):
        _ = book.isbn
    with pytest.raises(FieldNotSelectedError, match="AuthorFields.id"):
        _ = book.author.id


def test_a_field_holding_objects_is_typed_with_their_model(toy):
    assert toy.Book.model_fields["author"].annotation is toy.Author
    assert toy.Book.model_fields["reviews"].annotation == list[toy.Review]


def test_a_json_field_is_given_parsed(toy):
    assert toy.Book.model_validate(BOOK).json_notes == {"shelf": 3}


def test_an_enum_accepts_a_value_the_sdk_does_not_know(toy):
    assert issubclass(toy.BookStatus, OpenEnum)
    assert toy.Book.model_validate(BOOK).status is toy.BookStatus.AVAILABLE

    lost = toy.Book.model_validate({**BOOK, "status": "LOST"})

    assert lost.status == "LOST"
    assert isinstance(lost.status, toy.BookStatus)


def test_the_generated_code_names_nothing_outside_the_catalog(toy):
    package = Path(toy.__file__).parent
    code = "".join(path.read_text(encoding="utf-8") for path in package.glob("*.py"))

    for hidden in ("internal_cost", "internalCost", "secret_phone", "Hidden", "authors"):
        assert hidden not in code


def test_what_only_an_operation_reads_cannot_be_selected(toy, mocker):
    from kili.core.graphql.graphql_client import GraphQLClient

    fields = importlib.import_module("toy_generated.custom_fields")
    typing_fields = importlib.import_module("toy_generated.custom_typing_fields")
    queries = importlib.import_module("toy_generated.custom_queries")

    # a field of a listed object: read by the operation, absent from selectors and model
    assert not hasattr(fields.BookFields, "barcode")
    assert "barcode" not in toy.Book.model_fields
    # an object without fragment: no selector at all
    assert not hasattr(fields, "ShelfFields")
    assert not hasattr(typing_fields, "ShelfGraphQLField")
    # a selection starts from the selectable root fields only, and from no mutation
    builders = {name for name in vars(queries.Query) if not name.startswith("_")}
    assert builders == {"books", "writers"}
    assert importlib.util.find_spec("toy_generated.custom_mutations") is None

    graphql_client = mocker.Mock(spec=GraphQLClient)
    graphql_client.execute.return_value = {
        "shelf": {"id": "s1", "books": [{"id": "b1", "barcode": "978"}]}
    }
    shelf = toy.Operations(graphql_client).shelf_barcodes("s1").shelf
    assert shelf.books[0].barcode == "978"


def test_a_number_stays_on_the_letter_it_follows(toy):
    fields = importlib.import_module("toy_generated.custom_fields")

    assert "s3_key" in toy.Book.model_fields
    assert "isbn_13_check" in toy.Book.model_fields
    assert fields.BookFields.s3_key._field_name == "s3Key"  # pylint: disable=protected-access


def test_the_selectors_and_their_types_are_generated(toy):
    fields = importlib.import_module("toy_generated.custom_fields")
    typing_fields = importlib.import_module("toy_generated.custom_typing_fields")

    assert isinstance(fields.BookFields.title, typing_fields.BookGraphQLField)
    assert isinstance(fields.BookFields.author(), fields.AuthorFields)
    assert fields.AuthorSelector is typing_fields.AuthorGraphQLField
    assert set(fields.BookSelector.__args__) == {
        typing_fields.BookGraphQLField,
        fields.AuthorFields,
        fields.ReviewFields,
        fields.BookEditionFields,
    }


def test_a_selectable_root_field_takes_typed_arguments(toy):
    queries = importlib.import_module("toy_generated.custom_queries")
    fields = importlib.import_module("toy_generated.custom_fields")

    root = queries.Query.books(where=toy.BookWhere(title_contains="Du"), first=10, skip=0)

    assert isinstance(root, fields.BookFields)


def test_a_filter_that_only_a_selection_uses_is_generated_with_its_enums(toy):
    queries = importlib.import_module("toy_generated.custom_queries")

    where = toy.AuthorFilter(full_name_contains="Her", kind=toy.AuthorKind.NOVELIST)
    root = queries.Query.writers(where=where, first=10, skip=0)

    assert root is not None
    assert "secret_phone" not in toy.AuthorFilter.model_fields


def test_a_type_named_after_its_parent_and_field_is_generated_once(toy):
    """`Book.edition` is a `BookEdition`: the name ariadne gives the class of that field too."""
    book = toy.Book.model_validate({"id": "b1", "edition": {"id": "e1", "year": 1965}})

    assert type(book.edition) is toy.BookEdition
    assert book.edition.year == 1965


def test_a_selection_that_keeps_leaf_fields_only_accepts_them_alone(toy):
    """An operation reads `edition.publisher`, which the fragment of the edition does not list."""
    fields = importlib.import_module("toy_generated.custom_fields")
    typing_fields = importlib.import_module("toy_generated.custom_typing_fields")

    assert not hasattr(fields.BookEditionFields, "publisher")
    assert fields.BookEditionSelector is typing_fields.BookEditionGraphQLField
    # a Union of one type equals it once imported, and is an error for a type checker
    source = Path(fields.__file__).read_text(encoding="utf-8")
    assert "*subfields: BookEditionGraphQLField)" in source
    assert "BookEditionSelector = BookEditionGraphQLField\n" in source


def test_an_input_can_name_the_fields_it_sends_as_null(toy):
    from kili.domain_api.graphql.executor import to_variable

    where = toy.AuthorFilter(kind=toy.AuthorKind.NOVELIST, full_name_contains=None)

    assert to_variable(where) == {"kind": "NOVELIST"}
    assert to_variable(where.with_nulls("full_name_contains")) == {
        "kind": "NOVELIST",
        "fullNameContains": None,
    }
    assert where.nulls == frozenset()  # the input it was made from is unchanged


def test_an_operation_of_the_catalog_is_a_typed_method(toy, mocker):
    from kili.core.graphql.graphql_client import GraphQLClient

    graphql_client = mocker.Mock(spec=GraphQLClient)
    graphql_client.execute.return_value = {"updateBook": {"id": "b1", "title": "Dune"}}

    result = toy.Operations(graphql_client).update_book(
        id="b1", data=toy.BookData(title="Dune", isbn=None)
    )

    assert result.update_book.title == "Dune"
    query, variables = graphql_client.execute.call_args.args
    assert "mutation UpdateBook($id: ID!, $data: BookData!)" in query
    assert variables == {"id": "b1", "data": {"title": "Dune"}}


def test_each_object_has_its_base_view(toy):
    views = importlib.import_module("toy_generated.views")

    assert views.BookView.__entity__ is toy.Book
    assert views.AuthorView.__entity__ is toy.Author
    assert views.ReviewView.__entity__ is toy.Review


def test_the_check_tells_a_stale_package_from_a_current_one(tmp_path):
    config = write_catalog(tmp_path / "committed")
    committed = tmp_path / "committed" / "toy_generated"
    generate(config, committed)
    config = write_catalog(tmp_path / "same")
    same = tmp_path / "same" / "toy_generated"
    generate(config, same)

    assert compare(committed, same) == []

    (committed / "enums.py").write_text("# edited by hand\n", encoding="utf-8")
    (committed / "left_over.py").write_text("", encoding="utf-8")
    (same / "new.py").write_text("", encoding="utf-8")

    assert compare(committed, same) == [
        "left_over.py: no longer generated",
        "new.py: missing",
        "enums.py: differs",
    ]


def test_the_package_does_not_follow_the_order_a_backend_lists_its_schema_in(tmp_path):
    config = write_catalog(tmp_path / "one")
    one = tmp_path / "one" / "toy_generated"
    generate(config, one)
    config = write_catalog(tmp_path / "other", schema=listed_backwards(SCHEMA))
    other = tmp_path / "other" / "toy_generated"
    generate(config, other)

    assert compare(one, other) == []


def test_a_generated_package_that_does_not_import_is_refused(tmp_path):
    from codegen.__main__ import check_importable

    package = tmp_path / "broken"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "fragments.py").write_text("class Label(Label):\n    pass\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="does not import(.|\n)*name 'Label' is not defined"):
        check_importable(package)
