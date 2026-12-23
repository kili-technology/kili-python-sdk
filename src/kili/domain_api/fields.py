"""The selectors of the fields a call of the domain API fetches.

    from kili.domain_api.fields import AssetFields, LabelFields

    kili.assets.list(
        project_id,
        fields=[
            AssetFields.external_id,
            AssetFields.labels().fields(LabelFields.id, LabelFields.json_response),
        ],
    )

`<Object>Selector` is the type of what the selection of an object accepts. Generated from the
catalog in `codegen/`.
"""

# the generated module is re-exported whole: its `__all__` names what is public
# pylint: disable=wildcard-import,unused-wildcard-import
from kili.domain_api.graphql.generated.custom_fields import *  # noqa: F403
