"""The enums of the objects and of the filters of the domain API.

A member compares equal to its name: `asset.status == "TODO"`. A value added by a Kili more
recent than the SDK is kept as it comes. Generated from the catalog in `codegen/`.
"""

# the generated module is re-exported whole: its `__all__` names what is public
# pylint: disable=wildcard-import,unused-wildcard-import
from kili.domain_api.graphql.generated.enums import *  # noqa: F403
