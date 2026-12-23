from typing import Any

from .custom_fields import (
    AssetFields,
    DataConnectionFields,
    DataIntegrationFields,
    IssueFields,
    LabelFields,
    OrganizationFields,
    PluginFields,
    ProjectFields,
    ProjectUserFields,
    TagFields,
    UserFields,
)
from .input_types import (
    AssetWhere,
    DataConnectionIdWhere,
    DataConnectionsWhere,
    DataIntegrationWhere,
    IssueWhere,
    LabelWhere,
    OrganizationWhere,
    ProjectUserWhere,
    ProjectWhere,
    UserWhere,
)


class Query:
    @classmethod
    def assets(cls, where: AssetWhere, first: int, skip: int) -> AssetFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "AssetWhere!", "value": where},
            "first": {"type": "PageSize!", "value": first},
            "skip": {"type": "Int!", "value": skip},
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return AssetFields(field_name="assets", arguments=cleared_arguments)

    @classmethod
    def data_connection(cls, where: DataConnectionIdWhere) -> DataConnectionFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "DataConnectionIdWhere!", "value": where}
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return DataConnectionFields(
            field_name="dataConnection", arguments=cleared_arguments
        )

    @classmethod
    def data_connections(
        cls, where: DataConnectionsWhere, first: int, skip: int
    ) -> DataConnectionFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "DataConnectionsWhere!", "value": where},
            "first": {"type": "PageSize!", "value": first},
            "skip": {"type": "Int!", "value": skip},
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return DataConnectionFields(
            field_name="dataConnections", arguments=cleared_arguments
        )

    @classmethod
    def data_integrations(
        cls, where: DataIntegrationWhere, first: int, skip: int
    ) -> DataIntegrationFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "DataIntegrationWhere!", "value": where},
            "first": {"type": "PageSize!", "value": first},
            "skip": {"type": "Int!", "value": skip},
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return DataIntegrationFields(
            field_name="dataIntegrations", arguments=cleared_arguments
        )

    @classmethod
    def issues(cls, where: IssueWhere, first: int, skip: int) -> IssueFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "IssueWhere!", "value": where},
            "first": {"type": "PageSize!", "value": first},
            "skip": {"type": "Int!", "value": skip},
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return IssueFields(field_name="issues", arguments=cleared_arguments)

    @classmethod
    def labels(cls, where: LabelWhere, first: int, skip: int) -> LabelFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "LabelWhere!", "value": where},
            "first": {"type": "PageSize!", "value": first},
            "skip": {"type": "Int!", "value": skip},
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return LabelFields(field_name="labels", arguments=cleared_arguments)

    @classmethod
    def list_plugins(cls) -> PluginFields:
        return PluginFields(field_name="listPlugins")

    @classmethod
    def list_tags_by_org(cls) -> TagFields:
        return TagFields(field_name="listTagsByOrg")

    @classmethod
    def list_tags_by_project(cls, project_id: str) -> TagFields:
        arguments: dict[str, dict[str, Any]] = {
            "projectId": {"type": "ID!", "value": project_id}
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return TagFields(field_name="listTagsByProject", arguments=cleared_arguments)

    @classmethod
    def organizations(
        cls, where: OrganizationWhere, first: int, skip: int
    ) -> OrganizationFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "OrganizationWhere!", "value": where},
            "first": {"type": "PageSize!", "value": first},
            "skip": {"type": "Int!", "value": skip},
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return OrganizationFields(
            field_name="organizations", arguments=cleared_arguments
        )

    @classmethod
    def project_users(
        cls, where: ProjectUserWhere, first: int, skip: int
    ) -> ProjectUserFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "ProjectUserWhere!", "value": where},
            "first": {"type": "PageSize!", "value": first},
            "skip": {"type": "Int!", "value": skip},
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return ProjectUserFields(field_name="projectUsers", arguments=cleared_arguments)

    @classmethod
    def projects(cls, where: ProjectWhere, first: int, skip: int) -> ProjectFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "ProjectWhere!", "value": where},
            "first": {"type": "PageSize!", "value": first},
            "skip": {"type": "Int!", "value": skip},
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return ProjectFields(field_name="projects", arguments=cleared_arguments)

    @classmethod
    def users(cls, where: UserWhere, first: int, skip: int) -> UserFields:
        arguments: dict[str, dict[str, Any]] = {
            "where": {"type": "UserWhere!", "value": where},
            "first": {"type": "PageSize!", "value": first},
            "skip": {"type": "Int!", "value": skip},
        }
        cleared_arguments = {
            key: value
            for (key, value) in arguments.items()
            if value["value"] is not None
        }
        return UserFields(field_name="users", arguments=cleared_arguments)

    @classmethod
    def viewer(cls) -> UserFields:
        return UserFields(field_name="viewer")
