"""Mixin extending Kili API Gateway class with Projects related operations."""

import json
from collections.abc import Generator
from typing import Optional

from kili.adapters.kili_api_gateway.base import BaseOperationMixin
from kili.adapters.kili_api_gateway.helpers.queries import (
    PaginatedGraphQLQuery,
    QueryOptions,
    fragment_builder,
)
from kili.adapters.kili_api_gateway.project.formatters import (
    PROJECT_JSON_FIELDS,
    load_project_json_fields,
)
from kili.adapters.kili_api_gateway.project.operations import get_projects_query
from kili.core.enums import DemoProjectType
from kili.domain.project import ComplianceTag, InputType, ProjectFilters, ProjectId
from kili.domain.types import ListOrTuple

from .common import get_project
from .mappers import project_data_mapper, project_where_mapper
from .operations import (
    GQL_COPY_PROJECT,
    GQL_COUNT_PROJECTS,
    GQL_CREATE_PROJECT,
    GQL_ONTOLOGY_VERSION_SNAPSHOTS,
    get_update_properties_in_project_mutation,
)
from .types import CopyProjectInput, ProjectDataKiliAPIGatewayInput


class ProjectOperationMixin(BaseOperationMixin):
    """Mixin extending Kili API Gateway class with Projects related operations."""

    def get_project(self, project_id: ProjectId, fields: ListOrTuple[str]) -> dict:
        """Get project."""
        return get_project(self.graphql_client, project_id, fields)

    # pylint: disable=too-many-arguments
    def create_project(
        self,
        input_type: Optional[InputType],
        json_interface: Optional[dict],
        title: str,
        description: str,
        compliance_tags: Optional[ListOrTuple[ComplianceTag]],
        from_demo_project: Optional[DemoProjectType],
        pixel_labeling: bool = False,
    ) -> ProjectId:
        """Create a project."""
        variables = {
            "data": {
                "description": description,
                "fromDemoProject": from_demo_project,
                "inputType": input_type,
                "jsonInterface": json.dumps(json_interface) if json_interface is not None else None,
                "title": title,
            }
        }
        # compliance tags are only available for Kili app > 2.138
        if compliance_tags:
            variables["data"]["complianceTags"] = compliance_tags
        # Omitted rather than sent as false: older deployments do not know the field.
        if pixel_labeling:
            variables["data"]["pixelLabeling"] = True

        result = self.graphql_client.execute(GQL_CREATE_PROJECT, variables)
        return ProjectId(result["data"]["id"])

    def list_projects(
        self,
        project_filters: ProjectFilters,
        fields: ListOrTuple[str],
        options: QueryOptions,
    ) -> Generator[dict, None, None]:
        """Return a generator of projects that match the filter."""
        fragment = fragment_builder(fields)
        query = get_projects_query(fragment)
        where = project_where_mapper(filters=project_filters)
        projects_gen = PaginatedGraphQLQuery(self.graphql_client).execute_query_from_paginated_call(
            query, where, options, "Retrieving projects", GQL_COUNT_PROJECTS
        )
        if any(json_field in fields for json_field in PROJECT_JSON_FIELDS):
            projects_gen = (load_project_json_fields(project, fields) for project in projects_gen)
        return projects_gen

    def list_ontology_version_snapshots(
        self, project_id: ProjectId, numbers: ListOrTuple[int]
    ) -> list[dict]:
        """Return the ontology of each of these versions of the project, as last saved."""
        variables = {"projectId": project_id, "numbers": list(numbers)}
        result = self.graphql_client.execute(GQL_ONTOLOGY_VERSION_SNAPSHOTS, variables)
        return result["data"]

    def count_projects(self, project_filters: ProjectFilters) -> int:
        """Return the number of projects."""
        where = project_where_mapper(filters=project_filters)
        variables = {"where": where}
        result = self.graphql_client.execute(GQL_COUNT_PROJECTS, variables)
        return result["data"]

    def update_properties_in_project(
        self,
        project_id: ProjectId,
        project_data: ProjectDataKiliAPIGatewayInput,
        fields: ListOrTuple[str],
    ) -> dict:
        """Update properties in a project."""
        fragment = fragment_builder(fields)
        mutation = get_update_properties_in_project_mutation(fragment)
        data = project_data_mapper(data=project_data)

        # complience tags are only available for Kili app > 2.138
        if "complianceTags" in data and data["complianceTags"] is None:
            del data["complianceTags"]

        variables = {"data": data, "where": {"id": project_id}}
        result = self.graphql_client.execute(mutation, variables)
        return load_project_json_fields(result["data"], fields)

    def copy_project(
        self,
        project_id: ProjectId,
        project_data: CopyProjectInput,
    ) -> ProjectId:
        """Copy a project."""
        variables = {
            "data": {
                "projectId": project_id,
                "shouldCopyAssets": project_data.should_copy_assets,
                "shouldCopyUsers": project_data.should_copy_members,
            }
        }

        # Copying a large project takes minutes: wait for up to 10 instead of the default 60 s.
        # Like any mutation, it is not resent when it times out.
        result = self.graphql_client.execute(GQL_COPY_PROJECT, variables, timeout=600)
        return ProjectId(result.get("data", ""))
