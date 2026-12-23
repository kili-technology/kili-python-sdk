"""The objects the domain API returns.

A model holds the fields its query selected: reading another one raises
`FieldNotSelectedError`, which names the selector to add. Generated from the catalog in
`codegen/`.
"""

# the generated module is re-exported whole: its `__all__` names what is public
# pylint: disable=wildcard-import,unused-wildcard-import,unused-import
from kili.domain_api.graphql.generated.fragments import *  # noqa: F403
from kili.domain_api.graphql.partial import FieldNotSelectedError  # noqa: F401
