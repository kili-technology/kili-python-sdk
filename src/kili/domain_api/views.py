"""The views: a class of your own that says which fields to fetch, and types what comes back.

    from kili.domain_api.views import AssetView, LabelView

    class MyLabel(LabelView):
        id: str
        json_response: dict

    class MyAsset(AssetView):
        external_id: Optional[str]
        labels: list[MyLabel]

    assets = kili.assets.list(project_id, view=MyAsset)  # list[MyAsset]

Generated from the catalog in `codegen/`.
"""

# the generated module is re-exported whole: its `__all__` names what is public
# pylint: disable=wildcard-import,unused-wildcard-import
from kili.domain_api.graphql.generated.views import *  # noqa: F403
from kili.domain_api.graphql.views import View  # noqa: F401
