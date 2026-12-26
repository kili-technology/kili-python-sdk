"""A toy API to generate from: the Kili schema is never in the repository."""

import importlib
import sys
from copy import copy
from pathlib import Path

import pytest
import toml
from codegen.__main__ import generate
from graphql import DocumentNode, build_schema, parse, print_ast

REPOSITORY = Path(__file__).parents[3]

SCHEMA = """
type Query {
  books(where: BookWhere!, first: Int!, skip: Int!, sort: String): [Book!]!
  countBooks(where: BookWhere!): Int!
  authors: [Author!]!
  writers(where: AuthorFilter!, first: Int!, skip: Int!): [Author!]!
  shelf(id: ID!): Shelf
  media(shelfId: ID!): [Media!]!
}

type Mutation {
  updateBook(id: ID!, data: BookData!): Book!
  deleteShelf(id: ID!): Boolean
}

type Book {
  id: ID!
  title: String!
  isbn: String
  jsonNotes: String!
  status: BookStatus!
  author: Author!
  reviews(includeHidden: Boolean): [Review!]!
  internalCost: Float
  barcode: String
  isbn13Check: String
  s3Key: String
  edition: BookEdition
}

type BookEdition {
  id: ID!
  year: Int!
  publisher: Author
}

type Author {
  id: ID!
  fullName: String!
  secretPhone: String
}

type Review {
  id: ID!
  grade: Int!
  reviewer: Author
}

type Shelf {
  id: ID!
  books: [Book!]!
}

enum BookStatus { AVAILABLE BORROWED }

enum Hidden { YES NO }

input BookWhere {
  id: ID
  titleContains: String
  author: AuthorWhere
  status: BookStatus
  internalFlag: Hidden
}

input AuthorWhere {
  id: ID
  secretPhone: String
}

input AuthorFilter {
  fullNameContains: String
  kind: AuthorKind
  secretPhone: String
}

enum AuthorKind { NOVELIST POET }

input BookData {
  title: String!
  isbn: String
  internalCost: Float
}

interface Node { id: ID! }

interface Media {
  id: ID!
  title: String!
  internalBarcode: String
}

type Film implements Media {
  id: ID!
  title: String!
  internalBarcode: String
  minutes: Int!
  director: Author
}

type Song implements Media {
  id: ID!
  title: String!
  internalBarcode: String
  artist: String
}

union Anything = Film | Book
"""

MEDIA_OPERATION = """
query Media($shelfId: ID!) {
  media(shelfId: $shelfId) {
    __typename
    id
    title
    ... on Film {
      minutes
    }
  }
}
"""

TYPES = """
fragment Book on Book {
  id
  title
  isbn
  isbn13Check
  s3Key
  jsonNotes
  status
  author {
    ...Author
  }
  reviews {
    ...Review
  }
  edition {
    ...BookEdition
  }
}

fragment BookEdition on BookEdition {
  id
  year
}

fragment Author on Author {
  id
  fullName
}

fragment Review on Review {
  id
  grade
  reviewer {
    ...Author
  }
}
"""

OPERATIONS = """
query ShelfBarcodes($id: ID!) {
  shelf(id: $id) {
    id
    books {
      id
      barcode
    }
  }
}

query ShelfPublishers($id: ID!) {
  shelf(id: $id) {
    books {
      edition {
        publisher {
          id
        }
      }
    }
  }
}

query CountBooks($where: BookWhere!) {
  countBooks(where: $where)
}

mutation UpdateBook($id: ID!, $data: BookData!) {
  updateBook(id: $id, data: $data) {
    id
    title
  }
}
"""

CONFIG = """
[selectable.Query]
books = ["where", "first", "skip"]
writers = ["where", "first", "skip"]

[inputs]
# reached by a caller's selection only: no operation of the catalog uses it
AuthorFilter = ["fullNameContains", "kind"]
BookWhere = ["id", "titleContains", "author", "status"]
AuthorWhere = ["id"]
BookData = ["title", "isbn"]

[json_fields]
Book = ["jsonNotes"]
"""


def listed_backwards(schema: str) -> str:
    """The same API, its types, their fields and the values of its enums in the reverse order."""
    definitions = []
    for definition in reversed(parse(schema).definitions):
        reordered = copy(definition)
        for members in ("fields", "values"):
            if hasattr(reordered, members):
                setattr(reordered, members, tuple(reversed(getattr(reordered, members))))
        definitions.append(reordered)
    return print_ast(DocumentNode(definitions=tuple(definitions)))


def write_catalog(
    directory: Path,
    types: str = TYPES,
    operations: str = OPERATIONS,
    config: str = CONFIG,
    schema: str = SCHEMA,
) -> dict:
    """Write a catalog and the schema it is checked against; return the generation's config."""
    catalog = directory / "catalog"
    catalog.mkdir(parents=True)
    (catalog / "types.graphql").write_text(types, encoding="utf-8")
    (catalog / "operations.graphql").write_text(operations, encoding="utf-8")
    (directory / "catalog.toml").write_text(config, encoding="utf-8")
    (directory / "schema.graphql").write_text(schema, encoding="utf-8")
    # the options of the real generation, on the toy's files
    options = toml.load(REPOSITORY / "pyproject.toml")["tool"]["ariadne-codegen"]
    del options["remote_schema_url"]
    options.update(
        schema_path=str(directory / "schema.graphql"),
        queries_path=str(catalog),
        target_package_path=str(directory),
        target_package_name="toy_generated",
    )
    return {"tool": {"ariadne-codegen": options}}


@pytest.fixture(scope="session")
def toy_schema():
    return build_schema(SCHEMA)


@pytest.fixture(scope="session")
def toy(tmp_path_factory):
    """The package generated from the toy catalog, imported."""
    directory = tmp_path_factory.mktemp("toy")
    config = write_catalog(directory)
    generate(config, directory / "toy_generated")
    sys.path.insert(0, str(directory))
    try:
        yield importlib.import_module("toy_generated")
    finally:
        sys.path.remove(str(directory))
        for name in [name for name in sys.modules if name.startswith("toy_generated")]:
            del sys.modules[name]
