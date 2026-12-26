# Choosing the fields you fetch

!!! warning "Preview"
    This page is about the domain API, `from kili.client_domain import Kili`, which is still in
    preview: its names and return types may change. The reference pages of this site describe
    the legacy client, `from kili.client import Kili`.

The domain API groups the SDK in namespaces: `kili.assets`, `kili.labels`, `kili.projects`...
Every method that reads objects returns **typed objects**, and lets you choose **which of their
fields** it fetches. Fewer fields make smaller and faster requests, which matters on a project of
100,000 assets.

There are two ways to choose:

|               | You write                                           | You get                                                        |
| ------------- | --------------------------------------------------- | -------------------------------------------------------------- |
| **Selectors** | `fields=[AssetFields.external_id, ...]`             | `Asset` objects, which hold the fields you selected            |
| **A view**    | a class of your own that lists the fields: `view=…` | objects of your class, each attribute typed as you declared it |

Selectors are the quickest in a notebook or a script. A view is worth its few lines in code you
keep: the type checker then knows exactly which fields each object has.

```python
from kili.client_domain import Kili

kili = Kili()  # reads the KILI_API_KEY environment variable
project_id = "<the id of your project>"
```

## The default fields

Without `fields` nor `view`, a method fetches the default fields its documentation lists:

```python
assets = kili.assets.list(project_id, first=10)

asset = assets[0]
asset.external_id  # 'car_1.jpg'
asset.current_step.name  # 'Label'
asset.current_step.status  # <StepStatus.TO_DO: 'TO_DO'>
```

Attributes are in snake_case, whatever the name of the field in the Kili API. An enumerated value
is an enum of `kili.domain_api.enums`, which compares equal to its name:
`asset.current_step.status == "TO_DO"` is true.

## Selectors

Each object has its selectors in `kili.domain_api.fields`: `AssetFields`, `LabelFields`,
`UserFields`, `ProjectFields`... Your editor completes them.

```python
from kili.domain_api.fields import AssetFields, AssetWorkflowStepFields, LabelFields, UserFields

assets = kili.assets.list(
    project_id,
    fields=[
        AssetFields.external_id,
        AssetFields.current_step().fields(AssetWorkflowStepFields.name),
        AssetFields.labels().fields(
            LabelFields.label_type,
            LabelFields.json_response,
            LabelFields.author().fields(UserFields.email),
        ),
    ],
)

for asset in assets:
    for label in asset.labels:
        print(asset.external_id, label.label_type, label.author.email, label.json_response)
```

- A field that holds a value is an attribute: `AssetFields.external_id`.
- A field that holds other objects is a method. Call it, then give it the fields to fetch on those
  objects: `AssetFields.labels().fields(LabelFields.json_response)`.
- Only what you selected is requested. Here the request asks for the external id of the assets,
  the name of their step, two fields of their labels and the email of their authors, and nothing
  else.
- A type checker refuses a field of another object (`LabelFields.label_type` among the fields of
  an asset) and a field named by a string.
- A selection is a plain list: keep it in a constant and use it in several calls.
- The default fields of a namespace are such a list, to which you can add:

    ```python
    from kili.domain_api.assets import DEFAULT_ASSET_FIELDS

    assets = kili.assets.list(project_id, fields=[*DEFAULT_ASSET_FIELDS, AssetFields.priority])
    ```

### A field you did not select

Reading a field that the call did not fetch raises an error that says what to add. It never
returns `None`, which would pass for an empty value:

```python
assets = kili.assets.list(project_id, fields=[AssetFields.external_id])

assets[0].created_at
# FieldNotSelectedError: `created_at` was not selected. Add `AssetFields.created_at` to the
# `fields` of the call, or to the selection of the field that holds this object.
```

`asset.model_dump()` gives the selected fields as a dictionary, and `asset.model_fields_set` their
names.

### JSON fields

The fields that hold JSON, such as the `json_response` of a label, the `json_metadata` of an asset
and the `json_interface` of a project, are given parsed, as dictionaries.

## Views

A view is a class of yours. It subclasses the view of an object, from `kili.domain_api.views`, and
lists the fields you want as typed attributes:

```python
from typing import Optional

from kili.domain_api.enums import LabelType, StepStatus
from kili.domain_api.views import AssetView, AssetWorkflowStepView, LabelView, UserView


class Author(UserView):
    email: str


class MyLabel(LabelView):
    label_type: LabelType
    json_response: dict
    author: Author


class Step(AssetWorkflowStepView):
    name: str
    status: StepStatus


class MyAsset(AssetView):
    external_id: Optional[str]
    current_step: Optional[Step]
    labels: list[MyLabel]


assets = kili.assets.list(project_id, view=MyAsset)  # list[MyAsset]

for asset in assets:
    for label in asset.labels:
        print(asset.external_id, label.author.email, label.json_response)
```

- The call fetches the fields of the view, and nothing else.
- A field the API may leave empty is declared `Optional`.
- It returns objects of your class: `kili.assets.list(project_id, view=MyAsset)` is a
  `list[MyAsset]` for your editor and your type checker, which know that `asset.labels` is a
  `list[MyLabel]` and refuse `asset.created_at`, a field the view does not have.
- An attribute bears the name of a field of the object. A field that holds other objects is typed
  with a view of those objects, defined first.
- A view that names a field the object does not have is refused when the class is defined, before
  any request:

    ```python
    class Wrong(AssetView):
        colour: str


    # TypeError: Wrong.colour: Asset has no field `colour`. Its fields: id, external_id, ...
    ```

- The objects of a view cannot be modified, and convert to a dictionary with `model_dump()`.
- Give `fields` or `view`, not both.

## One object at a time

On a large project, the `list_as_generator` method of a namespace takes the same `fields` and
`view`, and fetches the objects page by page as you read them:

```python
for asset in kili.assets.list_as_generator(project_id, view=MyAsset):
    ...
```

## Where to import from

| What                                                   | Module                                                      |
| ------------------------------------------------------ | ----------------------------------------------------------- |
| The selectors: `AssetFields`, `LabelFields`...         | `kili.domain_api.fields`                                    |
| The bases of the views: `AssetView`, `LabelView`...    | `kili.domain_api.views`                                     |
| The objects: `Asset`, `Label`...                       | `kili.domain_api.models`                                    |
| The enums: `LabelType`, `StepStatus`...                | `kili.domain_api.enums`                                     |
| The filter, the default fields and the errors of a namespace | its module: `kili.domain_api.assets`, `kili.domain_api.labels`... |

## Which fields exist

The selectors and the views cover the fields the SDK supports, a part of what the Kili API holds.
The completion of your editor lists them: `AssetFields.` for the selectors, and the attributes of
`Asset`, in `kili.domain_api.models`, for the objects.
