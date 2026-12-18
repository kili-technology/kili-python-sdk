import pytest

from kili.adapters.kili_api_gateway.kili_api_gateway import KiliAPIGateway
from kili.domain.project import ProjectId
from kili.domain.tag import TagId
from kili.presentation.client.project import ProjectClientMethods

JSON_INTERFACE = {"jobs": {}}
TAGS_OF_ORGANIZATION = [
    {"id": "tag-1", "label": "reviewed"},
    {"id": "tag-2", "label": "shared"},
    {"id": "tag-3", "label": "shared"},
]


@pytest.fixture()
def kili(kili_api_gateway: KiliAPIGateway) -> ProjectClientMethods:
    kili_api_gateway.list_tags_by_org.return_value = TAGS_OF_ORGANIZATION
    kili_api_gateway.list_tags_by_project.return_value = []
    kili_api_gateway.create_project.return_value = ProjectId("project-id")
    kili = ProjectClientMethods()
    kili.kili_api_gateway = kili_api_gateway
    return kili


@pytest.mark.parametrize(
    ("tag_name", "error"),
    [
        ("no-such-tag", "Tag `no-such-tag` not found"),
        ("shared", "Several tags with ids"),
    ],
)
def test_given_a_tag_name_it_cannot_resolve_when_creating_a_project_it_creates_nothing(
    kili: ProjectClientMethods, kili_api_gateway: KiliAPIGateway, tag_name: str, error: str
):
    # When
    with pytest.raises(ValueError, match=error):
        kili.create_project(
            title="X",
            input_type="IMAGE",
            json_interface=JSON_INTERFACE,
            tags=["reviewed", tag_name],
        )

    # Then
    kili_api_gateway.create_project.assert_not_called()
    kili_api_gateway.check_tag.assert_not_called()


def test_given_known_tag_names_when_creating_a_project_it_tags_the_project_created(
    kili: ProjectClientMethods, kili_api_gateway: KiliAPIGateway
):
    # When
    project = kili.create_project(
        title="X", input_type="IMAGE", json_interface=JSON_INTERFACE, tags=["reviewed"]
    )

    # Then
    assert project == {"id": "project-id"}
    kili_api_gateway.check_tag.assert_called_once_with(
        project_id="project-id", tag_id=TagId("tag-1")
    )


def test_given_a_tag_name_given_twice_when_creating_a_project_it_tags_the_project_once(
    kili: ProjectClientMethods, kili_api_gateway: KiliAPIGateway
):
    # When
    kili.create_project(
        title="X", input_type="IMAGE", json_interface=JSON_INTERFACE, tags=["reviewed", "reviewed"]
    )

    # Then
    kili_api_gateway.check_tag.assert_called_once_with(
        project_id="project-id", tag_id=TagId("tag-1")
    )
