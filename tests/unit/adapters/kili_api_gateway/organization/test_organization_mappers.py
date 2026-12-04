import pytest

from kili.adapters.kili_api_gateway.organization.mappers import (
    map_update_organization_data,
)
from kili.domain.organization import OrganizationToUpdateInput


@pytest.mark.parametrize(
    ("organization_data", "expected"),
    [
        (OrganizationToUpdateInput(name="name"), {"name": "name"}),
        (OrganizationToUpdateInput(name=None), {}),
    ],
)
def test_map_update_organization_data(organization_data, expected):
    assert map_update_organization_data(organization_data) == expected
