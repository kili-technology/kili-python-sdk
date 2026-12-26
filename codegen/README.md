# Generation of the domain API's GraphQL layer

`kili.client_domain` talks to the Kili API through `src/kili/domain_api/graphql/generated`, which
[ariadne-codegen](https://github.com/mirumee/ariadne-codegen) writes from two things:

- **the catalog** in this folder: the fields and the operations the SDK may use;
- **the schema of a running Kili**, read by introspection. No copy of the schema is kept in the
  repository, and the generated code names nothing the catalog does not.

The generated package is committed. Never edit it: change the catalog and generate again.

## Generating

```bash
pip install -e ".[dev]"
export KILI_CODEGEN_ENDPOINT=https://<your Kili>/api/label/v2/graphql
export KILI_CODEGEN_API_KEY=<an API key allowed to introspect it>
python -m codegen            # rewrites the generated package
python -m codegen --check    # exits 1 when the committed package is not what the API gives
```

Without `KILI_CODEGEN_ENDPOINT`, the endpoint is `remote_schema_url` in `pyproject.toml`: a Kili
running locally. CI runs the generation against staging on every pull request that touches the
catalog, and every day (`.github/workflows/codegen.yml`): it fails with the difference when the
API moved under the catalog.

## The catalog

| File | What it says |
| --- | --- |
| `catalog/types/*.graphql` | One fragment per object, named after its type: the fields a caller may select. |
| `catalog/operations/*.graphql` | The queries and mutations the SDK sends as they are written. |
| `catalog.toml` → `[selectable]` | The root fields a caller's selection may start from, with their arguments. |
| `catalog.toml` → `[inputs]` | The fields of each input type the SDK may send. |
| `catalog.toml` → `[json_fields]` | The `String` fields that hold JSON: their models give them parsed. |
| `catalog.toml` → `[added_fields]` | The fields the SDK adds by itself to a caller's selection: checked against the schema, not generated. |

Rules, checked at generation:

- a fragment lists bare fields: no argument, no alias, no directive;
- a field that holds objects selects exactly the fragment of their type: `labels { ...Label }`;
- an operation reads what it needs, listed by a fragment or not: a field only operations read
  gets no selector and is no attribute of the object's model, so no caller can select it;
- an input type an operation reaches is listed in `[inputs]`, with its required fields;
- an operation may read an interface, and narrow it with inline fragments; a fragment of the
  catalog is on an object, and unions are not supported.

## What is generated

| Module | Content | Public as |
| --- | --- | --- |
| `fragments.py` | One model per fragment. It holds the fields a query selected: reading another raises `FieldNotSelectedError`. | `kili.domain_api.models` |
| `custom_fields.py` | The selectors: `AssetFields.external_id`, `AssetFields.labels().fields(...)`, and the type of a selection, `AssetSelector`. | `kili.domain_api.fields` |
| `views.py` | The base of the views of each object: `AssetView`. | `kili.domain_api.views` |
| `enums.py` | The enums. They accept a value the SDK does not know yet. | `kili.domain_api.enums` |
| `input_types.py` | The input types, restricted to the listed fields. A field left out, or None, is not sent; `with_nulls("field")` gives the input that sends a null. | internal |
| `operations.py` | One typed method per operation of `catalog/operations`. | internal |
| `custom_queries.py` | The selectable root fields, with typed arguments. | internal |

ariadne-codegen names a field in snake_case with every number apart (`s_3_bucket_name`): the
generation keeps a number on the single letter it follows (`s3_bucket_name`, `codegen/naming.py`).
It also takes out of the selectors what the catalog does not make selectable
(`codegen/selectable.py`).

Types, their fields and the values of enums are generated in the order of their names, not in the
order the API lists them: two Kili that serve one API give the same package.

A generation writes beside the committed package, imports every module it wrote in an interpreter
of its own, and only then replaces the package: a generation that fails leaves it as it was.

## Adding something

- **A field to select**: add it to the fragment of its type. A field holding objects of a type
  that has no fragment yet needs that fragment too.
- **A field the SDK reads for itself** (a credential, a flag it checks before acting): select it
  in the operation that needs it, and leave it out of the fragment.
- **An operation with a fixed result** (a mutation, a count): add it to `catalog/operations`. It
  becomes `Operations.<its_name_in_snake_case>(...)`, with its arguments and its result typed.
- **A list whose fields the caller selects**: add its root field to `[selectable]`, then build it
  with `Query.<field>(...).fields(*selection)` and send it with `GraphQLApi.paginate` or
  `GraphQLApi.select`.
- **A filter or a mutation field**: add it to its input type in `[inputs]`.

Then generate, and commit the catalog with the generated package.
