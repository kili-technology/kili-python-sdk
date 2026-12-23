from typing import Any, Optional, Union

from graphql import (
    DocumentNode,
    NamedTypeNode,
    NameNode,
    OperationDefinitionNode,
    OperationType,
    SelectionNode,
    SelectionSetNode,
    VariableDefinitionNode,
    VariableNode,
    print_ast,
)

from .activate_plugin import ActivatePlugin
from .add_assets_to_review import AddAssetsToReview
from .add_data_connection import AddDataConnection
from .add_project_user import AddProjectUser
from .api_key_expiry import ApiKeyExpiry
from .append_many_labels import AppendManyLabels
from .asset_chat_items import AssetChatItems
from .asset_import_license import AssetImportLicense
from .asset_import_project import AssetImportProject
from .asset_import_status import AssetImportStatus
from .asset_upload_urls import AssetUploadUrls
from .assign_assets import AssignAssets
from .assign_tag import AssignTag
from .base_client import BaseClient
from .base_model import UNSET, UnsetType
from .base_operation import GraphQLField
from .compute_data_connection_differences import ComputeDataConnectionDifferences
from .copy_labels import CopyLabels
from .copy_project import CopyProject
from .count_assets import CountAssets
from .count_data_integrations import CountDataIntegrations
from .count_issues import CountIssues
from .count_labels import CountLabels
from .count_organizations import CountOrganizations
from .count_project_users import CountProjectUsers
from .count_projects import CountProjects
from .count_users import CountUsers
from .create_annotation_file_upload import CreateAnnotationFileUpload
from .create_assets import CreateAssets
from .create_assets_asynchronously import CreateAssetsAsynchronously
from .create_data_integration import CreateDataIntegration
from .create_issues import CreateIssues
from .create_plugin import CreatePlugin
from .create_plugin_runner import CreatePluginRunner
from .create_project import CreateProject
from .create_tag import CreateTag
from .create_user import CreateUser
from .create_webhook import CreateWebhook
from .data_connection_differences import DataConnectionDifferences
from .data_connection_is_checking import DataConnectionIsChecking
from .data_connection_source import DataConnectionSource
from .deactivate_plugin import DeactivatePlugin
from .delete_assets import DeleteAssets
from .delete_data_integration import DeleteDataIntegration
from .delete_labels import DeleteLabels
from .delete_plugin import DeletePlugin
from .delete_project import DeleteProject
from .delete_tag import DeleteTag
from .edit_project_workflow import EditProjectWorkflow
from .existing_asset_external_ids import ExistingAssetExternalIds
from .export_annotation_file_url import ExportAnnotationFileUrl
from .export_assets_labels import ExportAssetsLabels
from .export_assets_labels_with_ontology_version import (
    ExportAssetsLabelsWithOntologyVersion,
)
from .export_assets_latest_label import ExportAssetsLatestLabel
from .export_assets_latest_label_with_ontology_version import (
    ExportAssetsLatestLabelWithOntologyVersion,
)
from .export_assets_latest_labels import ExportAssetsLatestLabels
from .export_assets_latest_labels_with_ontology_version import (
    ExportAssetsLatestLabelsWithOntologyVersion,
)
from .export_ontology_version_snapshots import ExportOntologyVersionSnapshots
from .export_project import ExportProject
from .export_project_ontology_version import ExportProjectOntologyVersion
from .generate_plugin_update_url import GeneratePluginUpdateUrl
from .input_types import (
    ActivateOrDeactivatePluginWhere,
    ApiKeyWhere,
    AppendManyAssetsAsynchronouslyData,
    AppendManyAssetsData,
    AppendManyLabelsData,
    AppendToRolesData,
    AssetData,
    AssetWhere,
    ChatItemsWhere,
    CheckedTagData,
    CopyLabelsInput,
    CopyProjectData,
    CreatePluginData,
    CreatePluginRunnerData,
    CreateProjectData,
    CreateUserData,
    CreateWebhookData,
    DataConnectionComputeDifferencesPayload,
    DataConnectionIdWhere,
    DataConnectionInput,
    DataIntegrationData,
    DataIntegrationWhere,
    DeletePluginWhere,
    EditProjectWorkflowSettingsInput,
    GenerateUpdateUrlData,
    GetPluginBuildErrorsData,
    GetPluginLogsData,
    IssueData,
    IssueToCreate,
    IssueWhere,
    LabelWhere,
    NotificationWhere,
    OrganizationMetricsAnalyticsWhere,
    OrganizationMetricsWhere,
    OrganizationProjectMetricsWhere,
    OrganizationWhere,
    ProjectData,
    ProjectUserWhere,
    ProjectWhere,
    RoleData,
    TagData,
    UpdatePasswordData,
    UpdatePluginRunnerData,
    UpdateProjectAnonymizationInput,
    UpdateTagData,
    UpdateWebhookData,
    UserData,
    UserWhere,
    ValidateDataDifferencesWhere,
)
from .organization_metrics import OrganizationMetrics
from .organization_plugins import OrganizationPlugins
from .organization_tags import OrganizationTags
from .organization_usage import OrganizationUsage
from .organization_usage_by_project import OrganizationUsageByProject
from .plugin_build_errors import PluginBuildErrors
from .plugin_logs import PluginLogs
from .plugin_runner_status import PluginRunnerStatus
from .project_copy_source import ProjectCopySource
from .project_data_connections import ProjectDataConnections
from .project_interface import ProjectInterface
from .project_is_readable import ProjectIsReadable
from .project_media_source import ProjectMediaSource
from .project_steps import ProjectSteps
from .project_steps_and_groups import ProjectStepsAndGroups
from .project_tags import ProjectTags
from .project_template import ProjectTemplate
from .project_workflow import ProjectWorkflow
from .remove_project_user import RemoveProjectUser
from .send_assets_back_to_queue import SendAssetsBackToQueue
from .set_asset_consensus import SetAssetConsensus
from .set_assets_priority import SetAssetsPriority
from .set_project_archived import SetProjectArchived
from .skip_asset import SkipAsset
from .unassign_tag import UnassignTag
from .unskip_asset import UnskipAsset
from .update_assets import UpdateAssets
from .update_data_integration import UpdateDataIntegration
from .update_issue import UpdateIssue
from .update_password import UpdatePassword
from .update_plugin_runner import UpdatePluginRunner
from .update_project_anonymization import UpdateProjectAnonymization
from .update_project_compliance_tags import UpdateProjectComplianceTags
from .update_project_info import UpdateProjectInfo
from .update_project_interface import UpdateProjectInterface
from .update_project_metadata_properties import UpdateProjectMetadataProperties
from .update_project_user import UpdateProjectUser
from .update_project_workflow_settings import UpdateProjectWorkflowSettings
from .update_tag import UpdateTag
from .update_user import UpdateUser
from .update_webhook import UpdateWebhook
from .validate_data_connection_differences import ValidateDataConnectionDifferences


def gql(q: str) -> str:
    return q


class Operations(BaseClient):
    def asset_import_project(
        self, where: ProjectWhere, **kwargs: Any
    ) -> AssetImportProject:
        query = gql("""
            query AssetImportProject($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                inputType
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="AssetImportProject",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return AssetImportProject.model_validate(data)

    def asset_import_license(self, **kwargs: Any) -> AssetImportLicense:
        query = gql("""
            query AssetImportLicense {
              viewer {
                id
                organization {
                  id
                  license {
                    uploadLocalData
                  }
                }
              }
            }
            """)
        variables: dict[str, object] = {}
        response = self.execute(
            query=query,
            operation_name="AssetImportLicense",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return AssetImportLicense.model_validate(data)

    def existing_asset_external_ids(
        self, project_id: str, external_ids: list[str], **kwargs: Any
    ) -> ExistingAssetExternalIds:
        query = gql("""
            query ExistingAssetExternalIds($projectId: ID!, $externalIds: [String!]!) {
              filterExistingAssets(projectID: $projectId, externalIDs: $externalIds)
            }
            """)
        variables: dict[str, object] = {
            "projectId": project_id,
            "externalIds": external_ids,
        }
        response = self.execute(
            query=query,
            operation_name="ExistingAssetExternalIds",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExistingAssetExternalIds.model_validate(data)

    def asset_upload_urls(
        self, file_paths: Union[Optional[list[str]], UnsetType] = UNSET, **kwargs: Any
    ) -> AssetUploadUrls:
        query = gql("""
            query AssetUploadUrls($filePaths: [String!]) {
              createUploadBucketSignedUrls(filePaths: $filePaths)
            }
            """)
        variables: dict[str, object] = {"filePaths": file_paths}
        response = self.execute(
            query=query, operation_name="AssetUploadUrls", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return AssetUploadUrls.model_validate(data)

    def create_assets(
        self, data: AppendManyAssetsData, where: ProjectWhere, **kwargs: Any
    ) -> CreateAssets:
        query = gql("""
            mutation CreateAssets($data: AppendManyAssetsData!, $where: ProjectWhere!) {
              appendManyAssets(data: $data, where: $where) {
                id
                externalId
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query, operation_name="CreateAssets", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return CreateAssets.model_validate(_data)

    def create_assets_asynchronously(
        self,
        data: AppendManyAssetsAsynchronouslyData,
        where: ProjectWhere,
        **kwargs: Any,
    ) -> CreateAssetsAsynchronously:
        query = gql("""
            mutation CreateAssetsAsynchronously($data: AppendManyAssetsAsynchronouslyData!, $where: ProjectWhere!) {
              appendManyAssetsAsynchronously(data: $data, where: $where) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="CreateAssetsAsynchronously",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return CreateAssetsAsynchronously.model_validate(_data)

    def asset_import_status(
        self, where: NotificationWhere, **kwargs: Any
    ) -> AssetImportStatus:
        query = gql("""
            query AssetImportStatus($where: NotificationWhere!) {
              notifications(where: $where, first: 1, skip: 0) {
                id
                status
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="AssetImportStatus",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return AssetImportStatus.model_validate(data)

    def count_assets(self, where: AssetWhere, **kwargs: Any) -> CountAssets:
        query = gql("""
            query CountAssets($where: AssetWhere!) {
              countAssets(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="CountAssets", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return CountAssets.model_validate(data)

    def project_media_source(
        self, where: ProjectWhere, **kwargs: Any
    ) -> ProjectMediaSource:
        query = gql("""
            query ProjectMediaSource($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                inputType
                dataConnections {
                  id
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="ProjectMediaSource",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ProjectMediaSource.model_validate(data)

    def update_assets(
        self, where: list[AssetWhere], data: list[AssetData], **kwargs: Any
    ) -> UpdateAssets:
        query = gql("""
            mutation UpdateAssets($where: [AssetWhere!]!, $data: [AssetData!]!) {
              updatePropertiesInAssets(where: $where, data: $data) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"where": where, "data": data}
        response = self.execute(
            query=query, operation_name="UpdateAssets", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return UpdateAssets.model_validate(_data)

    def delete_assets(self, where: AssetWhere, **kwargs: Any) -> DeleteAssets:
        query = gql("""
            mutation DeleteAssets($where: AssetWhere!) {
              deleteAssets(where: $where) {
                succeeded {
                  assetId
                  externalId
                }
                declined {
                  assetId
                  externalId
                }
                failed {
                  assetId
                  externalId
                  details
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="DeleteAssets", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return DeleteAssets.model_validate(data)

    def add_assets_to_review(
        self, where: AssetWhere, **kwargs: Any
    ) -> AddAssetsToReview:
        query = gql("""
            mutation AddAssetsToReview($where: AssetWhere!) {
              addAssetsToReview(where: $where) {
                succeeded {
                  assetId
                  externalId
                }
                declined {
                  assetId
                  externalId
                }
                failed {
                  assetId
                  externalId
                  details
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="AddAssetsToReview",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return AddAssetsToReview.model_validate(data)

    def send_assets_back_to_queue(
        self, where: AssetWhere, **kwargs: Any
    ) -> SendAssetsBackToQueue:
        query = gql("""
            mutation SendAssetsBackToQueue($where: AssetWhere!) {
              sendAssetsBackToQueue(where: $where) {
                succeeded {
                  assetId
                  externalId
                }
                declined {
                  assetId
                  externalId
                }
                failed {
                  assetId
                  externalId
                  details
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="SendAssetsBackToQueue",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return SendAssetsBackToQueue.model_validate(data)

    def assign_assets(
        self, where: AssetWhere, user_ids: list[str], **kwargs: Any
    ) -> AssignAssets:
        query = gql("""
            mutation AssignAssets($where: AssetWhere!, $userIds: [String!]!) {
              assignAssets(where: $where, userIds: $userIds) {
                succeeded {
                  assetId
                  externalId
                }
                declined {
                  assetId
                  externalId
                }
                failed {
                  assetId
                  externalId
                  details
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where, "userIds": user_ids}
        response = self.execute(
            query=query, operation_name="AssignAssets", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return AssignAssets.model_validate(data)

    def set_assets_priority(
        self, where: AssetWhere, priority: int, **kwargs: Any
    ) -> SetAssetsPriority:
        query = gql("""
            mutation SetAssetsPriority($where: AssetWhere!, $priority: Int!) {
              setAssetsPriority(where: $where, priority: $priority) {
                succeeded {
                  assetId
                  externalId
                }
                declined {
                  assetId
                  externalId
                }
                failed {
                  assetId
                  externalId
                  details
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where, "priority": priority}
        response = self.execute(
            query=query,
            operation_name="SetAssetsPriority",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return SetAssetsPriority.model_validate(data)

    def skip_asset(self, where: AssetWhere, reason: str, **kwargs: Any) -> SkipAsset:
        query = gql("""
            mutation SkipAsset($where: AssetWhere!, $reason: String!) {
              skipAsset(where: $where, reason: $reason) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"where": where, "reason": reason}
        response = self.execute(
            query=query, operation_name="SkipAsset", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return SkipAsset.model_validate(data)

    def unskip_asset(
        self, project_id: str, asset_id: str, **kwargs: Any
    ) -> UnskipAsset:
        query = gql("""
            mutation UnskipAsset($projectId: ID!, $assetId: ID!) {
              unskipAsset(projectId: $projectId, assetId: $assetId)
            }
            """)
        variables: dict[str, object] = {"projectId": project_id, "assetId": asset_id}
        response = self.execute(
            query=query, operation_name="UnskipAsset", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return UnskipAsset.model_validate(data)

    def set_asset_consensus(
        self,
        project_id: str,
        is_consensus: bool,
        asset_id: Union[Optional[str], UnsetType] = UNSET,
        external_id: Union[Optional[str], UnsetType] = UNSET,
        **kwargs: Any,
    ) -> SetAssetConsensus:
        query = gql("""
            mutation SetAssetConsensus($projectId: ID!, $isConsensus: Boolean!, $assetId: ID, $externalId: String) {
              setAssetConsensus(
                projectId: $projectId
                isConsensus: $isConsensus
                assetId: $assetId
                externalId: $externalId
              )
            }
            """)
        variables: dict[str, object] = {
            "projectId": project_id,
            "isConsensus": is_consensus,
            "assetId": asset_id,
            "externalId": external_id,
        }
        response = self.execute(
            query=query,
            operation_name="SetAssetConsensus",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return SetAssetConsensus.model_validate(data)

    def api_key_expiry(self, where: ApiKeyWhere, **kwargs: Any) -> ApiKeyExpiry:
        query = gql("""
            query ApiKeyExpiry($where: ApiKeyWhere!) {
              apiKeys(where: $where, first: 1, skip: 0) {
                expiryDate
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="ApiKeyExpiry", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return ApiKeyExpiry.model_validate(data)

    def export_project(self, where: ProjectWhere, **kwargs: Any) -> ExportProject:
        query = gql("""
            query ExportProject($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                title
                description
                inputType
                jsonInterface
                geospatialSettings
                dataConnections {
                  id
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="ExportProject", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return ExportProject.model_validate(data)

    def export_project_ontology_version(
        self, where: ProjectWhere, **kwargs: Any
    ) -> ExportProjectOntologyVersion:
        query = gql("""
            query ExportProjectOntologyVersion($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                ontologyVersionNumber
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="ExportProjectOntologyVersion",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExportProjectOntologyVersion.model_validate(data)

    def export_ontology_version_snapshots(
        self, project_id: str, numbers: list[int], **kwargs: Any
    ) -> ExportOntologyVersionSnapshots:
        query = gql("""
            query ExportOntologyVersionSnapshots($projectId: ID!, $numbers: [Int!]!) {
              ontologyVersionSnapshots(projectId: $projectId, numbers: $numbers) {
                number
                jsonInterface
              }
            }
            """)
        variables: dict[str, object] = {"projectId": project_id, "numbers": numbers}
        response = self.execute(
            query=query,
            operation_name="ExportOntologyVersionSnapshots",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExportOntologyVersionSnapshots.model_validate(data)

    def export_annotation_file_url(
        self, project_id: str, asset_id: str, file_id: str, **kwargs: Any
    ) -> ExportAnnotationFileUrl:
        query = gql("""
            query ExportAnnotationFileUrl($projectId: ID!, $assetId: ID!, $fileId: String!) {
              annotationFileUrl(projectId: $projectId, assetId: $assetId, fileId: $fileId)
            }
            """)
        variables: dict[str, object] = {
            "projectId": project_id,
            "assetId": asset_id,
            "fileId": file_id,
        }
        response = self.execute(
            query=query,
            operation_name="ExportAnnotationFileUrl",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExportAnnotationFileUrl.model_validate(data)

    def export_assets_latest_labels(
        self,
        where: AssetWhere,
        first: int,
        skip: int,
        with_geospatial_metadata: bool,
        from_annotations: bool,
        **kwargs: Any,
    ) -> ExportAssetsLatestLabels:
        query = gql("""
            query ExportAssetsLatestLabels($where: AssetWhere!, $first: PageSize!, $skip: Int!, $withGeospatialMetadata: Boolean!, $fromAnnotations: Boolean!) {
              assets(where: $where, first: $first, skip: $skip) {
                id
                externalId
                content
                jsonContent
                jsonMetadata
                status
                pageResolutions {
                  pageNumber
                  height
                  width
                  rotation
                }
                resolution {
                  height
                  width
                }
                geospatialExportMetadata @include(if: $withGeospatialMetadata)
                latestLabels {
                  id
                  author {
                    id
                    email
                    firstname
                    lastname
                  }
                  jsonResponse
                  jsonResponseUrl @skip(if: $fromAnnotations)
                  annotationsScalar @include(if: $fromAnnotations)
                  createdAt
                  isLastForStep
                  isLatestLabelForUser
                  isSentBackToQueue
                  labelType
                  modelName
                }
              }
            }
            """)
        variables: dict[str, object] = {
            "where": where,
            "first": first,
            "skip": skip,
            "withGeospatialMetadata": with_geospatial_metadata,
            "fromAnnotations": from_annotations,
        }
        response = self.execute(
            query=query,
            operation_name="ExportAssetsLatestLabels",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExportAssetsLatestLabels.model_validate(data)

    def export_assets_latest_labels_with_ontology_version(
        self,
        where: AssetWhere,
        first: int,
        skip: int,
        with_geospatial_metadata: bool,
        from_annotations: bool,
        **kwargs: Any,
    ) -> ExportAssetsLatestLabelsWithOntologyVersion:
        query = gql("""
            query ExportAssetsLatestLabelsWithOntologyVersion($where: AssetWhere!, $first: PageSize!, $skip: Int!, $withGeospatialMetadata: Boolean!, $fromAnnotations: Boolean!) {
              assets(where: $where, first: $first, skip: $skip) {
                id
                externalId
                content
                jsonContent
                jsonMetadata
                status
                pageResolutions {
                  pageNumber
                  height
                  width
                  rotation
                }
                resolution {
                  height
                  width
                }
                geospatialExportMetadata @include(if: $withGeospatialMetadata)
                latestLabels {
                  id
                  author {
                    id
                    email
                    firstname
                    lastname
                  }
                  jsonResponse
                  jsonResponseUrl @skip(if: $fromAnnotations)
                  annotationsScalar @include(if: $fromAnnotations)
                  createdAt
                  isLastForStep
                  isLatestLabelForUser
                  isSentBackToQueue
                  labelType
                  modelName
                  recordedOntologyVersion
                }
              }
            }
            """)
        variables: dict[str, object] = {
            "where": where,
            "first": first,
            "skip": skip,
            "withGeospatialMetadata": with_geospatial_metadata,
            "fromAnnotations": from_annotations,
        }
        response = self.execute(
            query=query,
            operation_name="ExportAssetsLatestLabelsWithOntologyVersion",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExportAssetsLatestLabelsWithOntologyVersion.model_validate(data)

    def export_assets_labels(
        self,
        where: AssetWhere,
        first: int,
        skip: int,
        with_geospatial_metadata: bool,
        from_annotations: bool,
        **kwargs: Any,
    ) -> ExportAssetsLabels:
        query = gql("""
            query ExportAssetsLabels($where: AssetWhere!, $first: PageSize!, $skip: Int!, $withGeospatialMetadata: Boolean!, $fromAnnotations: Boolean!) {
              assets(where: $where, first: $first, skip: $skip) {
                id
                externalId
                content
                jsonContent
                jsonMetadata
                status
                pageResolutions {
                  pageNumber
                  height
                  width
                  rotation
                }
                resolution {
                  height
                  width
                }
                geospatialExportMetadata @include(if: $withGeospatialMetadata)
                labels {
                  id
                  author {
                    id
                    email
                    firstname
                    lastname
                  }
                  jsonResponse
                  jsonResponseUrl @skip(if: $fromAnnotations)
                  annotationsScalar @include(if: $fromAnnotations)
                  createdAt
                  isLastForStep
                  isLatestLabelForUser
                  isSentBackToQueue
                  labelType
                  modelName
                }
              }
            }
            """)
        variables: dict[str, object] = {
            "where": where,
            "first": first,
            "skip": skip,
            "withGeospatialMetadata": with_geospatial_metadata,
            "fromAnnotations": from_annotations,
        }
        response = self.execute(
            query=query,
            operation_name="ExportAssetsLabels",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExportAssetsLabels.model_validate(data)

    def export_assets_labels_with_ontology_version(
        self,
        where: AssetWhere,
        first: int,
        skip: int,
        with_geospatial_metadata: bool,
        from_annotations: bool,
        **kwargs: Any,
    ) -> ExportAssetsLabelsWithOntologyVersion:
        query = gql("""
            query ExportAssetsLabelsWithOntologyVersion($where: AssetWhere!, $first: PageSize!, $skip: Int!, $withGeospatialMetadata: Boolean!, $fromAnnotations: Boolean!) {
              assets(where: $where, first: $first, skip: $skip) {
                id
                externalId
                content
                jsonContent
                jsonMetadata
                status
                pageResolutions {
                  pageNumber
                  height
                  width
                  rotation
                }
                resolution {
                  height
                  width
                }
                geospatialExportMetadata @include(if: $withGeospatialMetadata)
                labels {
                  id
                  author {
                    id
                    email
                    firstname
                    lastname
                  }
                  jsonResponse
                  jsonResponseUrl @skip(if: $fromAnnotations)
                  annotationsScalar @include(if: $fromAnnotations)
                  createdAt
                  isLastForStep
                  isLatestLabelForUser
                  isSentBackToQueue
                  labelType
                  modelName
                  recordedOntologyVersion
                }
              }
            }
            """)
        variables: dict[str, object] = {
            "where": where,
            "first": first,
            "skip": skip,
            "withGeospatialMetadata": with_geospatial_metadata,
            "fromAnnotations": from_annotations,
        }
        response = self.execute(
            query=query,
            operation_name="ExportAssetsLabelsWithOntologyVersion",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExportAssetsLabelsWithOntologyVersion.model_validate(data)

    def export_assets_latest_label(
        self,
        where: AssetWhere,
        first: int,
        skip: int,
        with_geospatial_metadata: bool,
        from_annotations: bool,
        **kwargs: Any,
    ) -> ExportAssetsLatestLabel:
        query = gql("""
            query ExportAssetsLatestLabel($where: AssetWhere!, $first: PageSize!, $skip: Int!, $withGeospatialMetadata: Boolean!, $fromAnnotations: Boolean!) {
              assets(where: $where, first: $first, skip: $skip) {
                id
                externalId
                content
                jsonContent
                jsonMetadata
                status
                pageResolutions {
                  pageNumber
                  height
                  width
                  rotation
                }
                resolution {
                  height
                  width
                }
                geospatialExportMetadata @include(if: $withGeospatialMetadata)
                latestLabel {
                  id
                  author {
                    id
                    email
                    firstname
                    lastname
                  }
                  jsonResponse
                  jsonResponseUrl @skip(if: $fromAnnotations)
                  annotationsScalar @include(if: $fromAnnotations)
                  createdAt
                  isLatestLabelForUser
                  isSentBackToQueue
                  labelType
                  modelName
                }
              }
            }
            """)
        variables: dict[str, object] = {
            "where": where,
            "first": first,
            "skip": skip,
            "withGeospatialMetadata": with_geospatial_metadata,
            "fromAnnotations": from_annotations,
        }
        response = self.execute(
            query=query,
            operation_name="ExportAssetsLatestLabel",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExportAssetsLatestLabel.model_validate(data)

    def export_assets_latest_label_with_ontology_version(
        self,
        where: AssetWhere,
        first: int,
        skip: int,
        with_geospatial_metadata: bool,
        from_annotations: bool,
        **kwargs: Any,
    ) -> ExportAssetsLatestLabelWithOntologyVersion:
        query = gql("""
            query ExportAssetsLatestLabelWithOntologyVersion($where: AssetWhere!, $first: PageSize!, $skip: Int!, $withGeospatialMetadata: Boolean!, $fromAnnotations: Boolean!) {
              assets(where: $where, first: $first, skip: $skip) {
                id
                externalId
                content
                jsonContent
                jsonMetadata
                status
                pageResolutions {
                  pageNumber
                  height
                  width
                  rotation
                }
                resolution {
                  height
                  width
                }
                geospatialExportMetadata @include(if: $withGeospatialMetadata)
                latestLabel {
                  id
                  author {
                    id
                    email
                    firstname
                    lastname
                  }
                  jsonResponse
                  jsonResponseUrl @skip(if: $fromAnnotations)
                  annotationsScalar @include(if: $fromAnnotations)
                  createdAt
                  isLatestLabelForUser
                  isSentBackToQueue
                  labelType
                  modelName
                  recordedOntologyVersion
                }
              }
            }
            """)
        variables: dict[str, object] = {
            "where": where,
            "first": first,
            "skip": skip,
            "withGeospatialMetadata": with_geospatial_metadata,
            "fromAnnotations": from_annotations,
        }
        response = self.execute(
            query=query,
            operation_name="ExportAssetsLatestLabelWithOntologyVersion",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ExportAssetsLatestLabelWithOntologyVersion.model_validate(data)

    def count_issues(self, where: IssueWhere, **kwargs: Any) -> CountIssues:
        query = gql("""
            query CountIssues($where: IssueWhere!) {
              countIssues(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="CountIssues", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return CountIssues.model_validate(data)

    def create_issues(
        self, issues: list[IssueToCreate], where: AssetWhere, **kwargs: Any
    ) -> CreateIssues:
        query = gql("""
            mutation CreateIssues($issues: [IssueToCreate!]!, $where: AssetWhere!) {
              createIssues(issues: $issues, where: $where) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"issues": issues, "where": where}
        response = self.execute(
            query=query, operation_name="CreateIssues", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return CreateIssues.model_validate(data)

    def update_issue(
        self, data: IssueData, where: IssueWhere, **kwargs: Any
    ) -> UpdateIssue:
        query = gql("""
            mutation UpdateIssue($data: IssueData!, $where: IssueWhere!) {
              updatePropertiesInIssue(data: $data, where: $where) {
                id
                status
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query, operation_name="UpdateIssue", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return UpdateIssue.model_validate(_data)

    def count_labels(self, where: LabelWhere, **kwargs: Any) -> CountLabels:
        query = gql("""
            query CountLabels($where: LabelWhere!) {
              countLabels(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="CountLabels", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return CountLabels.model_validate(data)

    def append_many_labels(
        self, data: AppendManyLabelsData, where: AssetWhere, **kwargs: Any
    ) -> AppendManyLabels:
        query = gql("""
            mutation AppendManyLabels($data: AppendManyLabelsData!, $where: AssetWhere!) {
              appendManyLabels(data: $data, where: $where) {
                id
                assetId
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="AppendManyLabels",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return AppendManyLabels.model_validate(_data)

    def delete_labels(self, ids: list[str], **kwargs: Any) -> DeleteLabels:
        query = gql("""
            mutation DeleteLabels($ids: [ID!]!) {
              deleteLabels(ids: $ids)
            }
            """)
        variables: dict[str, object] = {"ids": ids}
        response = self.execute(
            query=query, operation_name="DeleteLabels", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return DeleteLabels.model_validate(data)

    def create_annotation_file_upload(
        self, project_id: str, asset_id: str, **kwargs: Any
    ) -> CreateAnnotationFileUpload:
        query = gql("""
            mutation CreateAnnotationFileUpload($projectId: ID!, $assetId: ID!) {
              createAnnotationFileUpload(projectId: $projectId, assetId: $assetId) {
                fileId
                uploadUrl
              }
            }
            """)
        variables: dict[str, object] = {"projectId": project_id, "assetId": asset_id}
        response = self.execute(
            query=query,
            operation_name="CreateAnnotationFileUpload",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return CreateAnnotationFileUpload.model_validate(data)

    def asset_chat_items(self, where: ChatItemsWhere, **kwargs: Any) -> AssetChatItems:
        query = gql("""
            query AssetChatItems($where: ChatItemsWhere!) {
              chatItems(where: $where) {
                id
                externalId
                role
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="AssetChatItems", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return AssetChatItems.model_validate(data)

    def project_steps_and_groups(
        self, where: ProjectWhere, **kwargs: Any
    ) -> ProjectStepsAndGroups:
        query = gql("""
            query ProjectStepsAndGroups($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                workflowVersion
                steps {
                  id
                  name
                  stepGroupId
                }
                stepGroups {
                  id
                  name
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="ProjectStepsAndGroups",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ProjectStepsAndGroups.model_validate(data)

    def count_organizations(
        self, where: OrganizationWhere, **kwargs: Any
    ) -> CountOrganizations:
        query = gql("""
            query CountOrganizations($where: OrganizationWhere!) {
              countOrganizations(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="CountOrganizations",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return CountOrganizations.model_validate(data)

    def organization_usage(
        self, where: OrganizationMetricsAnalyticsWhere, **kwargs: Any
    ) -> OrganizationUsage:
        query = gql("""
            query OrganizationUsage($where: OrganizationMetricsAnalyticsWhere!) {
              organizationMetricsAnalytics(where: $where) {
                metric
                total
                details {
                  timestamp
                  value
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="OrganizationUsage",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return OrganizationUsage.model_validate(data)

    def organization_usage_by_project(
        self,
        where: OrganizationProjectMetricsWhere,
        first: int,
        skip: int,
        **kwargs: Any,
    ) -> OrganizationUsageByProject:
        query = gql("""
            query OrganizationUsageByProject($where: OrganizationProjectMetricsWhere!, $first: PageSize!, $skip: Int!) {
              organizationMetricsAnalyticsByProject(where: $where, first: $first, skip: $skip) {
                data {
                  projectId
                  projectTitle
                  isDeleted
                  metrics {
                    metric
                    total
                  }
                }
                totalCount
              }
            }
            """)
        variables: dict[str, object] = {"where": where, "first": first, "skip": skip}
        response = self.execute(
            query=query,
            operation_name="OrganizationUsageByProject",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return OrganizationUsageByProject.model_validate(data)

    def organization_metrics(
        self, where: OrganizationMetricsWhere, **kwargs: Any
    ) -> OrganizationMetrics:
        query = gql("""
            query OrganizationMetrics($where: OrganizationMetricsWhere!) {
              organizationMetrics(where: $where) {
                numberOfAnnotations
                numberOfHours
                numberOfLabeledAssets
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="OrganizationMetrics",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return OrganizationMetrics.model_validate(data)

    def organization_plugins(self, **kwargs: Any) -> OrganizationPlugins:
        query = gql("""
            query OrganizationPlugins {
              listPlugins {
                id
                name
                projectIds
                handlerTypes
                eventMatcher
                organizationId
                createdAt
                updatedAt
              }
            }
            """)
        variables: dict[str, object] = {}
        response = self.execute(
            query=query,
            operation_name="OrganizationPlugins",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return OrganizationPlugins.model_validate(data)

    def plugin_runner_status(self, name: str, **kwargs: Any) -> PluginRunnerStatus:
        query = gql("""
            query PluginRunnerStatus($name: String!) {
              getPluginRunnerStatus(name: $name)
            }
            """)
        variables: dict[str, object] = {"name": name}
        response = self.execute(
            query=query,
            operation_name="PluginRunnerStatus",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return PluginRunnerStatus.model_validate(data)

    def plugin_logs(self, data: GetPluginLogsData, **kwargs: Any) -> PluginLogs:
        query = gql("""
            query PluginLogs($data: GetPluginLogsData!) {
              getPluginLogs(data: $data) {
                content
                logType
                createdAt
                pluginName
                projectId
                runId
                metadata {
                  assetId
                  labelId
                }
              }
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="PluginLogs", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return PluginLogs.model_validate(_data)

    def plugin_build_errors(
        self, data: GetPluginBuildErrorsData, **kwargs: Any
    ) -> PluginBuildErrors:
        query = gql("""
            query PluginBuildErrors($data: GetPluginBuildErrorsData!) {
              getPluginBuildErrors(data: $data) {
                content
                logType
                createdAt
                pluginName
              }
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query,
            operation_name="PluginBuildErrors",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return PluginBuildErrors.model_validate(_data)

    def create_plugin(self, data: CreatePluginData, **kwargs: Any) -> CreatePlugin:
        query = gql("""
            mutation CreatePlugin($data: CreatePluginData!) {
              createPlugin(data: $data)
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="CreatePlugin", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return CreatePlugin.model_validate(_data)

    def generate_plugin_update_url(
        self, data: GenerateUpdateUrlData, **kwargs: Any
    ) -> GeneratePluginUpdateUrl:
        query = gql("""
            mutation GeneratePluginUpdateUrl($data: GenerateUpdateUrlData!) {
              generateUpdateUrl(data: $data)
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query,
            operation_name="GeneratePluginUpdateUrl",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return GeneratePluginUpdateUrl.model_validate(_data)

    def create_plugin_runner(
        self, data: CreatePluginRunnerData, **kwargs: Any
    ) -> CreatePluginRunner:
        query = gql("""
            mutation CreatePluginRunner($data: CreatePluginRunnerData!) {
              createPluginRunner(data: $data)
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query,
            operation_name="CreatePluginRunner",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return CreatePluginRunner.model_validate(_data)

    def update_plugin_runner(
        self, data: UpdatePluginRunnerData, **kwargs: Any
    ) -> UpdatePluginRunner:
        query = gql("""
            mutation UpdatePluginRunner($data: UpdatePluginRunnerData!) {
              updatePluginRunner(data: $data)
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query,
            operation_name="UpdatePluginRunner",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return UpdatePluginRunner.model_validate(_data)

    def activate_plugin(
        self, where: ActivateOrDeactivatePluginWhere, **kwargs: Any
    ) -> ActivatePlugin:
        query = gql("""
            mutation ActivatePlugin($where: ActivateOrDeactivatePluginWhere!) {
              activatePluginOnProject(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="ActivatePlugin", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return ActivatePlugin.model_validate(data)

    def deactivate_plugin(
        self, where: ActivateOrDeactivatePluginWhere, **kwargs: Any
    ) -> DeactivatePlugin:
        query = gql("""
            mutation DeactivatePlugin($where: ActivateOrDeactivatePluginWhere!) {
              deactivatePluginOnProject(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="DeactivatePlugin",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return DeactivatePlugin.model_validate(data)

    def delete_plugin(self, where: DeletePluginWhere, **kwargs: Any) -> DeletePlugin:
        query = gql("""
            mutation DeletePlugin($where: DeletePluginWhere!) {
              deletePlugin(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="DeletePlugin", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return DeletePlugin.model_validate(data)

    def create_webhook(self, data: CreateWebhookData, **kwargs: Any) -> CreateWebhook:
        query = gql("""
            mutation CreateWebhook($data: CreateWebhookData!) {
              createWebhook(data: $data)
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="CreateWebhook", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return CreateWebhook.model_validate(_data)

    def update_webhook(self, data: UpdateWebhookData, **kwargs: Any) -> UpdateWebhook:
        query = gql("""
            mutation UpdateWebhook($data: UpdateWebhookData!) {
              updateWebhook(data: $data)
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="UpdateWebhook", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return UpdateWebhook.model_validate(_data)

    def project_interface(self, where: ProjectWhere, **kwargs: Any) -> ProjectInterface:
        query = gql("""
            query ProjectInterface($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                inputType
                jsonInterface
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="ProjectInterface",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ProjectInterface.model_validate(data)

    def count_projects(self, where: ProjectWhere, **kwargs: Any) -> CountProjects:
        query = gql("""
            query CountProjects($where: ProjectWhere!) {
              countProjects(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="CountProjects", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return CountProjects.model_validate(data)

    def create_project(self, data: CreateProjectData, **kwargs: Any) -> CreateProject:
        query = gql("""
            mutation CreateProject($data: CreateProjectData!) {
              createProject(data: $data) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="CreateProject", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return CreateProject.model_validate(_data)

    def project_is_readable(
        self, where: ProjectWhere, **kwargs: Any
    ) -> ProjectIsReadable:
        query = gql("""
            query ProjectIsReadable($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="ProjectIsReadable",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ProjectIsReadable.model_validate(data)

    def project_template(self, where: ProjectWhere, **kwargs: Any) -> ProjectTemplate:
        query = gql("""
            query ProjectTemplate($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                inputType
                jsonInterface
                instructions
                geospatialSettings
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="ProjectTemplate", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return ProjectTemplate.model_validate(data)

    def update_project_info(
        self, data: ProjectData, where: ProjectWhere, **kwargs: Any
    ) -> UpdateProjectInfo:
        query = gql("""
            mutation UpdateProjectInfo($data: ProjectData!, $where: ProjectWhere!) {
              updatePropertiesInProject(data: $data, where: $where) {
                id
                title
                description
                instructions
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="UpdateProjectInfo",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return UpdateProjectInfo.model_validate(_data)

    def update_project_interface(
        self, data: ProjectData, where: ProjectWhere, **kwargs: Any
    ) -> UpdateProjectInterface:
        query = gql("""
            mutation UpdateProjectInterface($data: ProjectData!, $where: ProjectWhere!) {
              updatePropertiesInProject(data: $data, where: $where) {
                id
                jsonInterface
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="UpdateProjectInterface",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return UpdateProjectInterface.model_validate(_data)

    def update_project_workflow_settings(
        self, data: ProjectData, where: ProjectWhere, **kwargs: Any
    ) -> UpdateProjectWorkflowSettings:
        query = gql("""
            mutation UpdateProjectWorkflowSettings($data: ProjectData!, $where: ProjectWhere!) {
              updatePropertiesInProject(data: $data, where: $where) {
                id
                canNavigateBetweenAssets
                canSkipAsset
                shouldAutoAssign
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="UpdateProjectWorkflowSettings",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return UpdateProjectWorkflowSettings.model_validate(_data)

    def update_project_metadata_properties(
        self, data: ProjectData, where: ProjectWhere, **kwargs: Any
    ) -> UpdateProjectMetadataProperties:
        query = gql("""
            mutation UpdateProjectMetadataProperties($data: ProjectData!, $where: ProjectWhere!) {
              updatePropertiesInProject(data: $data, where: $where) {
                id
                metadataProperties
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="UpdateProjectMetadataProperties",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return UpdateProjectMetadataProperties.model_validate(_data)

    def update_project_compliance_tags(
        self, data: ProjectData, where: ProjectWhere, **kwargs: Any
    ) -> UpdateProjectComplianceTags:
        query = gql("""
            mutation UpdateProjectComplianceTags($data: ProjectData!, $where: ProjectWhere!) {
              updatePropertiesInProject(data: $data, where: $where) {
                id
                complianceTags
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="UpdateProjectComplianceTags",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return UpdateProjectComplianceTags.model_validate(_data)

    def update_project_anonymization(
        self, input: UpdateProjectAnonymizationInput, **kwargs: Any
    ) -> UpdateProjectAnonymization:
        query = gql("""
            mutation UpdateProjectAnonymization($input: UpdateProjectAnonymizationInput!) {
              updateProjectAnonymization(input: $input) {
                id
                isAnonymized
              }
            }
            """)
        variables: dict[str, object] = {"input": input}
        response = self.execute(
            query=query,
            operation_name="UpdateProjectAnonymization",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return UpdateProjectAnonymization.model_validate(data)

    def set_project_archived(
        self, data: ProjectData, where: ProjectWhere, **kwargs: Any
    ) -> SetProjectArchived:
        query = gql("""
            mutation SetProjectArchived($data: ProjectData!, $where: ProjectWhere!) {
              updatePropertiesInProject(data: $data, where: $where) {
                id
                archivedAt
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="SetProjectArchived",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return SetProjectArchived.model_validate(_data)

    def delete_project(self, where: ProjectWhere, **kwargs: Any) -> DeleteProject:
        query = gql("""
            mutation DeleteProject($where: ProjectWhere!) {
              deleteProjectAsynchronously(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="DeleteProject", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return DeleteProject.model_validate(data)

    def project_copy_source(
        self, where: ProjectWhere, **kwargs: Any
    ) -> ProjectCopySource:
        query = gql("""
            query ProjectCopySource($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                title
                inputType
                workflowVersion
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="ProjectCopySource",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ProjectCopySource.model_validate(data)

    def project_data_connections(
        self, where: ProjectWhere, **kwargs: Any
    ) -> ProjectDataConnections:
        query = gql("""
            query ProjectDataConnections($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                dataConnections {
                  id
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="ProjectDataConnections",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ProjectDataConnections.model_validate(data)

    def copy_project(self, data: CopyProjectData, **kwargs: Any) -> CopyProject:
        query = gql("""
            mutation CopyProject($data: CopyProjectData!) {
              copyProject(data: $data)
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="CopyProject", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return CopyProject.model_validate(_data)

    def copy_labels(self, data: CopyLabelsInput, **kwargs: Any) -> CopyLabels:
        query = gql("""
            mutation CopyLabels($data: CopyLabelsInput!) {
              copyLabels(data: $data)
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="CopyLabels", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return CopyLabels.model_validate(_data)

    def count_project_users(
        self, where: ProjectUserWhere, **kwargs: Any
    ) -> CountProjectUsers:
        query = gql("""
            query CountProjectUsers($where: ProjectUserWhere!) {
              countProjectUsers(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="CountProjectUsers",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return CountProjectUsers.model_validate(data)

    def add_project_user(
        self, data: AppendToRolesData, where: ProjectWhere, **kwargs: Any
    ) -> AddProjectUser:
        query = gql("""
            mutation AddProjectUser($data: AppendToRolesData!, $where: ProjectWhere!) {
              appendToRoles(data: $data, where: $where) {
                id
                roles {
                  id
                  role
                  user {
                    id
                    email
                  }
                }
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query, operation_name="AddProjectUser", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return AddProjectUser.model_validate(_data)

    def update_project_user(
        self, data: RoleData, where: ProjectUserWhere, **kwargs: Any
    ) -> UpdateProjectUser:
        query = gql("""
            mutation UpdateProjectUser($data: RoleData!, $where: ProjectUserWhere!) {
              updatePropertiesInRole(data: $data, where: $where) {
                id
                role
                user {
                  id
                  email
                }
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="UpdateProjectUser",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return UpdateProjectUser.model_validate(_data)

    def remove_project_user(
        self, where: ProjectUserWhere, **kwargs: Any
    ) -> RemoveProjectUser:
        query = gql("""
            mutation RemoveProjectUser($where: ProjectUserWhere!) {
              deleteFromRoles(where: $where) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="RemoveProjectUser",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return RemoveProjectUser.model_validate(data)

    def project_workflow(self, where: ProjectWhere, **kwargs: Any) -> ProjectWorkflow:
        query = gql("""
            query ProjectWorkflow($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                workflowVersion
                enforceStepSeparation
                steps {
                  id
                  name
                  type
                  stepGroupId
                  sendBackStepId
                  consensusCoverage
                  numberOfExpectedLabelsForConsensus
                  stepCoverage
                  assignees {
                    id
                    email
                  }
                }
                stepGroups {
                  id
                  name
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="ProjectWorkflow", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return ProjectWorkflow.model_validate(data)

    def edit_project_workflow(
        self, input: EditProjectWorkflowSettingsInput, **kwargs: Any
    ) -> EditProjectWorkflow:
        query = gql("""
            mutation EditProjectWorkflow($input: EditProjectWorkflowSettingsInput!) {
              editProjectWorkflowSettings(input: $input) {
                enforceStepSeparation
                steps {
                  id
                  name
                  type
                }
              }
            }
            """)
        variables: dict[str, object] = {"input": input}
        response = self.execute(
            query=query,
            operation_name="EditProjectWorkflow",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return EditProjectWorkflow.model_validate(data)

    def count_data_integrations(
        self, where: DataIntegrationWhere, **kwargs: Any
    ) -> CountDataIntegrations:
        query = gql("""
            query CountDataIntegrations($where: DataIntegrationWhere!) {
              countDataIntegrations(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="CountDataIntegrations",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return CountDataIntegrations.model_validate(data)

    def create_data_integration(
        self, data: DataIntegrationData, **kwargs: Any
    ) -> CreateDataIntegration:
        query = gql("""
            mutation CreateDataIntegration($data: DataIntegrationData!) {
              createDataIntegration(data: $data) {
                id
                name
                platform
                status
                allowedPaths
                allowedProjects
                includeRootFiles
                internalProcessingAuthorized
              }
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query,
            operation_name="CreateDataIntegration",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return CreateDataIntegration.model_validate(_data)

    def update_data_integration(
        self, data: DataIntegrationData, where: DataIntegrationWhere, **kwargs: Any
    ) -> UpdateDataIntegration:
        query = gql("""
            mutation UpdateDataIntegration($data: DataIntegrationData!, $where: DataIntegrationWhere!) {
              updatePropertiesInDataIntegration(data: $data, where: $where) {
                id
                name
                platform
                status
                allowedPaths
                allowedProjects
                includeRootFiles
                internalProcessingAuthorized
                awsAccessPointARN
                awsRoleARN
                awsRoleExternalId
                azureConnectionURL
                azureIsUsingServiceCredentials
                azureTenantId
                gcpBucketName
                s3BucketName
                s3Endpoint
                s3Region
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query,
            operation_name="UpdateDataIntegration",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return UpdateDataIntegration.model_validate(_data)

    def delete_data_integration(
        self, where: DataIntegrationWhere, **kwargs: Any
    ) -> DeleteDataIntegration:
        query = gql("""
            mutation DeleteDataIntegration($where: DataIntegrationWhere!) {
              deleteDataIntegration(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="DeleteDataIntegration",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return DeleteDataIntegration.model_validate(data)

    def add_data_connection(
        self, data: DataConnectionInput, **kwargs: Any
    ) -> AddDataConnection:
        query = gql("""
            mutation AddDataConnection($data: DataConnectionInput!) {
              addDataConnection(data: $data) {
                id
                projectId
                dataIntegrationId
                selectedFolders
                prefix
                include
                exclude
              }
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query,
            operation_name="AddDataConnection",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return AddDataConnection.model_validate(_data)

    def data_connection_source(
        self, where: DataConnectionIdWhere, **kwargs: Any
    ) -> DataConnectionSource:
        query = gql("""
            query DataConnectionSource($where: DataConnectionIdWhere!) {
              dataConnection(where: $where) {
                id
                projectId
                isChecking
                selectedFolders
                prefix
                include
                exclude
                dataIntegration {
                  id
                  platform
                  status
                  azureIsUsingServiceCredentials
                  azureSASToken
                  azureConnectionURL
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="DataConnectionSource",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return DataConnectionSource.model_validate(data)

    def compute_data_connection_differences(
        self,
        where: DataConnectionIdWhere,
        data: Union[
            Optional[DataConnectionComputeDifferencesPayload], UnsetType
        ] = UNSET,
        **kwargs: Any,
    ) -> ComputeDataConnectionDifferences:
        query = gql("""
            mutation ComputeDataConnectionDifferences($where: DataConnectionIdWhere!, $data: DataConnectionComputeDifferencesPayload) {
              computeDifferences(where: $where, data: $data) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"where": where, "data": data}
        response = self.execute(
            query=query,
            operation_name="ComputeDataConnectionDifferences",
            variables=variables,
            **kwargs,
        )
        _data = self.get_data(response)
        return ComputeDataConnectionDifferences.model_validate(_data)

    def data_connection_is_checking(
        self, where: DataConnectionIdWhere, **kwargs: Any
    ) -> DataConnectionIsChecking:
        query = gql("""
            query DataConnectionIsChecking($where: DataConnectionIdWhere!) {
              dataConnection(where: $where) {
                id
                isChecking
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="DataConnectionIsChecking",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return DataConnectionIsChecking.model_validate(data)

    def data_connection_differences(
        self, where: DataConnectionIdWhere, **kwargs: Any
    ) -> DataConnectionDifferences:
        query = gql("""
            query DataConnectionDifferences($where: DataConnectionIdWhere!) {
              dataConnection(where: $where) {
                id
                projectId
                isChecking
                numberOfAssets
                dataDifferencesSummary {
                  added
                  removed
                  total
                  warnings
                  error
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="DataConnectionDifferences",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return DataConnectionDifferences.model_validate(data)

    def validate_data_connection_differences(
        self, where: ValidateDataDifferencesWhere, **kwargs: Any
    ) -> ValidateDataConnectionDifferences:
        query = gql("""
            mutation ValidateDataConnectionDifferences($where: ValidateDataDifferencesWhere!) {
              validateDataDifferences(where: $where) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query,
            operation_name="ValidateDataConnectionDifferences",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return ValidateDataConnectionDifferences.model_validate(data)

    def organization_tags(self, **kwargs: Any) -> OrganizationTags:
        query = gql("""
            query OrganizationTags {
              listTagsByOrg {
                id
                label
              }
            }
            """)
        variables: dict[str, object] = {}
        response = self.execute(
            query=query,
            operation_name="OrganizationTags",
            variables=variables,
            **kwargs,
        )
        data = self.get_data(response)
        return OrganizationTags.model_validate(data)

    def project_tags(self, project_id: str, **kwargs: Any) -> ProjectTags:
        query = gql("""
            query ProjectTags($projectId: ID!) {
              listTagsByProject(projectId: $projectId) {
                id
                label
              }
            }
            """)
        variables: dict[str, object] = {"projectId": project_id}
        response = self.execute(
            query=query, operation_name="ProjectTags", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return ProjectTags.model_validate(data)

    def assign_tag(self, data: CheckedTagData, **kwargs: Any) -> AssignTag:
        query = gql("""
            mutation AssignTag($data: CheckedTagData!) {
              checkTag(data: $data) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="AssignTag", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return AssignTag.model_validate(_data)

    def unassign_tag(self, project_id: str, tag_id: str, **kwargs: Any) -> UnassignTag:
        query = gql("""
            mutation UnassignTag($projectId: ID!, $tagId: ID!) {
              uncheckTag(projectId: $projectId, tagId: $tagId) {
                id
              }
            }
            """)
        variables: dict[str, object] = {"projectId": project_id, "tagId": tag_id}
        response = self.execute(
            query=query, operation_name="UnassignTag", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return UnassignTag.model_validate(data)

    def create_tag(self, data: TagData, **kwargs: Any) -> CreateTag:
        query = gql("""
            mutation CreateTag($data: TagData!) {
              createTag(data: $data) {
                id
                label
                color
              }
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="CreateTag", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return CreateTag.model_validate(_data)

    def update_tag(self, tag_id: str, data: UpdateTagData, **kwargs: Any) -> UpdateTag:
        query = gql("""
            mutation UpdateTag($tagId: ID!, $data: UpdateTagData!) {
              updateTag(tagId: $tagId, data: $data) {
                updatedTag {
                  id
                  label
                  color
                }
              }
            }
            """)
        variables: dict[str, object] = {"tagId": tag_id, "data": data}
        response = self.execute(
            query=query, operation_name="UpdateTag", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return UpdateTag.model_validate(_data)

    def delete_tag(self, tag_id: str, **kwargs: Any) -> DeleteTag:
        query = gql("""
            mutation DeleteTag($tagId: ID!) {
              deleteTag(tagId: $tagId)
            }
            """)
        variables: dict[str, object] = {"tagId": tag_id}
        response = self.execute(
            query=query, operation_name="DeleteTag", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return DeleteTag.model_validate(data)

    def count_users(self, where: UserWhere, **kwargs: Any) -> CountUsers:
        query = gql("""
            query CountUsers($where: UserWhere!) {
              countUsers(where: $where)
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="CountUsers", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return CountUsers.model_validate(data)

    def create_user(self, data: CreateUserData, **kwargs: Any) -> CreateUser:
        query = gql("""
            mutation CreateUser($data: CreateUserData!) {
              createUser(data: $data) {
                id
                email
              }
            }
            """)
        variables: dict[str, object] = {"data": data}
        response = self.execute(
            query=query, operation_name="CreateUser", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return CreateUser.model_validate(_data)

    def update_user(
        self, data: UserData, where: UserWhere, **kwargs: Any
    ) -> UpdateUser:
        query = gql("""
            mutation UpdateUser($data: UserData!, $where: UserWhere!) {
              updatePropertiesInUser(data: $data, where: $where) {
                id
                email
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query, operation_name="UpdateUser", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return UpdateUser.model_validate(_data)

    def update_password(
        self, data: UpdatePasswordData, where: UserWhere, **kwargs: Any
    ) -> UpdatePassword:
        query = gql("""
            mutation UpdatePassword($data: UpdatePasswordData!, $where: UserWhere!) {
              updatePassword(data: $data, where: $where) {
                id
                email
              }
            }
            """)
        variables: dict[str, object] = {"data": data, "where": where}
        response = self.execute(
            query=query, operation_name="UpdatePassword", variables=variables, **kwargs
        )
        _data = self.get_data(response)
        return UpdatePassword.model_validate(_data)

    def project_steps(self, where: ProjectWhere, **kwargs: Any) -> ProjectSteps:
        query = gql("""
            query ProjectSteps($where: ProjectWhere!) {
              projects(where: $where, first: 1, skip: 0) {
                id
                workflowVersion
                steps {
                  id
                  name
                }
              }
            }
            """)
        variables: dict[str, object] = {"where": where}
        response = self.execute(
            query=query, operation_name="ProjectSteps", variables=variables, **kwargs
        )
        data = self.get_data(response)
        return ProjectSteps.model_validate(data)

    def execute_custom_operation(
        self, *fields: GraphQLField, operation_type: OperationType, operation_name: str
    ) -> dict[str, Any]:
        selections = self._build_selection_set(fields)
        combined_variables = self._combine_variables(fields)
        variable_definitions = self._build_variable_definitions(
            combined_variables["types"]
        )
        operation_ast = self._build_operation_ast(
            selections, operation_type, operation_name, variable_definitions
        )
        response = self.execute(
            print_ast(operation_ast),
            variables=combined_variables["values"],
            operation_name=operation_name,
        )
        return self.get_data(response)

    def _combine_variables(
        self, fields: tuple[GraphQLField, ...]
    ) -> dict[str, dict[str, Any]]:
        variables_types_combined = {}
        processed_variables_combined = {}
        for field in fields:
            formatted_variables = field.get_formatted_variables()
            variables_types_combined.update(
                {k: v["type"] for k, v in formatted_variables.items()}
            )
            processed_variables_combined.update(
                {k: v["value"] for k, v in formatted_variables.items()}
            )
        return {
            "types": variables_types_combined,
            "values": processed_variables_combined,
        }

    def _build_variable_definitions(
        self, variables_types_combined: dict[str, str]
    ) -> list[VariableDefinitionNode]:
        return [
            VariableDefinitionNode(
                variable=VariableNode(name=NameNode(value=var_name)),
                type=NamedTypeNode(name=NameNode(value=var_value)),
            )
            for var_name, var_value in variables_types_combined.items()
        ]

    def _build_operation_ast(
        self,
        selections: list[SelectionNode],
        operation_type: OperationType,
        operation_name: str,
        variable_definitions: list[VariableDefinitionNode],
    ) -> DocumentNode:
        return DocumentNode(
            definitions=[
                OperationDefinitionNode(
                    operation=operation_type,
                    name=NameNode(value=operation_name),
                    variable_definitions=variable_definitions,
                    selection_set=SelectionSetNode(selections=selections),
                )
            ]
        )

    def _build_selection_set(
        self, fields: tuple[GraphQLField, ...]
    ) -> list[SelectionNode]:
        return [field.to_ast(idx) for idx, field in enumerate(fields)]

    def query(self, *fields: GraphQLField, operation_name: str) -> dict[str, Any]:
        return self.execute_custom_operation(
            *fields, operation_type=OperationType.QUERY, operation_name=operation_name
        )

    def mutation(self, *fields: GraphQLField, operation_name: str) -> dict[str, Any]:
        return self.execute_custom_operation(
            *fields,
            operation_type=OperationType.MUTATION,
            operation_name=operation_name,
        )
