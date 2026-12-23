from datetime import datetime
from typing import Any, Optional

from pydantic import Field

from kili.domain_api.graphql.partial import InputModel

from .enums import (
    ComplianceTag,
    DataDifferenceType,
    DataIntegrationPlatform,
    DataIntegrationStatus,
    DemoProjectType,
    Granularity,
    InputType,
    IssueStatus,
    IssueType,
    LabelType,
    OrganizationMetricName,
    OrganizationRole,
    PluginHandlerType,
    ProjectRole,
    ProjectUserStatus,
    StepStatus,
    StepType,
    UploadType,
)


class UserData(InputModel):
    activated: Optional[bool] = None
    firstname: Optional[str] = None
    lastname: Optional[str] = None
    organization_id: Optional[str] = Field(
        validation_alias="organizationId",
        serialization_alias="organizationId",
        default=None,
    )
    organization_role: Optional[OrganizationRole] = Field(
        validation_alias="organizationRole",
        serialization_alias="organizationRole",
        default=None,
    )


class UserWhere(InputModel):
    email: Optional[str] = None
    id: Optional[str] = None
    organization: Optional["OrganizationWhere"] = None


class CheckedTagData(InputModel):
    tag_id: str = Field(validation_alias="tagId", serialization_alias="tagId")
    project_id: str = Field(
        validation_alias="projectId", serialization_alias="projectId"
    )


class AssetData(InputModel):
    external_id: Optional[str] = Field(
        validation_alias="externalId", serialization_alias="externalId", default=None
    )
    json_metadata: Optional[str] = Field(
        validation_alias="jsonMetadata",
        serialization_alias="jsonMetadata",
        default=None,
    )
    priority: Optional[int] = None


class AssetWhere(InputModel):
    assignee_in: Optional[list[str]] = Field(
        validation_alias="assigneeIn", serialization_alias="assigneeIn", default=None
    )
    assignee_not_in: Optional[list[str]] = Field(
        validation_alias="assigneeNotIn",
        serialization_alias="assigneeNotIn",
        default=None,
    )
    consensus_mark_gte: Optional[float] = Field(
        validation_alias="consensusMarkGte",
        serialization_alias="consensusMarkGte",
        default=None,
    )
    consensus_mark_lte: Optional[float] = Field(
        validation_alias="consensusMarkLte",
        serialization_alias="consensusMarkLte",
        default=None,
    )
    created_at_gte: Optional[str] = Field(
        validation_alias="createdAtGte",
        serialization_alias="createdAtGte",
        default=None,
    )
    created_at_lte: Optional[str] = Field(
        validation_alias="createdAtLte",
        serialization_alias="createdAtLte",
        default=None,
    )
    external_id_in: Optional[list[str]] = Field(
        validation_alias="externalIdIn",
        serialization_alias="externalIdIn",
        default=None,
    )
    external_id_strictly_in: Optional[list[str]] = Field(
        validation_alias="externalIdStrictlyIn",
        serialization_alias="externalIdStrictlyIn",
        default=None,
    )
    honeypot_mark_gte: Optional[float] = Field(
        validation_alias="honeypotMarkGte",
        serialization_alias="honeypotMarkGte",
        default=None,
    )
    honeypot_mark_lte: Optional[float] = Field(
        validation_alias="honeypotMarkLte",
        serialization_alias="honeypotMarkLte",
        default=None,
    )
    id: Optional[str] = None
    id_in: Optional[list[str]] = Field(
        validation_alias="idIn", serialization_alias="idIn", default=None
    )
    id_not_in: Optional[list[str]] = Field(
        validation_alias="idNotIn", serialization_alias="idNotIn", default=None
    )
    inference_mark_gte: Optional[float] = Field(
        validation_alias="inferenceMarkGte",
        serialization_alias="inferenceMarkGte",
        default=None,
    )
    inference_mark_lte: Optional[float] = Field(
        validation_alias="inferenceMarkLte",
        serialization_alias="inferenceMarkLte",
        default=None,
    )
    issue: Optional["IssueWhere"] = None
    label: Optional["LabelWhere"] = None
    metadata: Optional[Any] = None
    project: Optional["ProjectWhere"] = None
    skipped: Optional[bool] = None
    status_in: Optional[list[str]] = Field(
        validation_alias="statusIn", serialization_alias="statusIn", default=None
    )
    step_id_and_status_in: Optional[list["StepIdAndStatusInput"]] = Field(
        validation_alias="stepIdAndStatusIn",
        serialization_alias="stepIdAndStatusIn",
        default=None,
    )
    step_id_and_status_not_in: Optional[list["StepIdAndStatusInput"]] = Field(
        validation_alias="stepIdAndStatusNotIn",
        serialization_alias="stepIdAndStatusNotIn",
        default=None,
    )
    step_id_in: Optional[list[str]] = Field(
        validation_alias="stepIdIn", serialization_alias="stepIdIn", default=None
    )
    step_id_not_in: Optional[list[str]] = Field(
        validation_alias="stepIdNotIn", serialization_alias="stepIdNotIn", default=None
    )
    group_name_in: Optional[list[str]] = Field(
        validation_alias="groupNameIn", serialization_alias="groupNameIn", default=None
    )
    group_name_not_in: Optional[list[str]] = Field(
        validation_alias="groupNameNotIn",
        serialization_alias="groupNameNotIn",
        default=None,
    )
    step_status_in: Optional[list[StepStatus]] = Field(
        validation_alias="stepStatusIn",
        serialization_alias="stepStatusIn",
        default=None,
    )
    step_status_not_in: Optional[list[StepStatus]] = Field(
        validation_alias="stepStatusNotIn",
        serialization_alias="stepStatusNotIn",
        default=None,
    )
    updated_at_gte: Optional[str] = Field(
        validation_alias="updatedAtGte",
        serialization_alias="updatedAtGte",
        default=None,
    )
    updated_at_lte: Optional[str] = Field(
        validation_alias="updatedAtLte",
        serialization_alias="updatedAtLte",
        default=None,
    )


class StepIdAndStatusInput(InputModel):
    step_id: str = Field(validation_alias="stepId", serialization_alias="stepId")
    status: StepStatus


class LabelWhere(InputModel):
    asset: Optional["AssetWhere"] = None
    author_in: Optional[list[str]] = Field(
        validation_alias="authorIn", serialization_alias="authorIn", default=None
    )
    consensus_mark_gte: Optional[float] = Field(
        validation_alias="consensusMarkGte",
        serialization_alias="consensusMarkGte",
        default=None,
    )
    consensus_mark_lte: Optional[float] = Field(
        validation_alias="consensusMarkLte",
        serialization_alias="consensusMarkLte",
        default=None,
    )
    created_at: Optional[str] = Field(
        validation_alias="createdAt", serialization_alias="createdAt", default=None
    )
    created_at_gte: Optional[str] = Field(
        validation_alias="createdAtGte",
        serialization_alias="createdAtGte",
        default=None,
    )
    created_at_lte: Optional[str] = Field(
        validation_alias="createdAtLte",
        serialization_alias="createdAtLte",
        default=None,
    )
    honeypot_mark_gte: Optional[float] = Field(
        validation_alias="honeypotMarkGte",
        serialization_alias="honeypotMarkGte",
        default=None,
    )
    honeypot_mark_lte: Optional[float] = Field(
        validation_alias="honeypotMarkLte",
        serialization_alias="honeypotMarkLte",
        default=None,
    )
    id: Optional[str] = None
    id_in: Optional[list[str]] = Field(
        validation_alias="idIn", serialization_alias="idIn", default=None
    )
    labeler_in: Optional[list[str]] = Field(
        validation_alias="labelerIn", serialization_alias="labelerIn", default=None
    )
    labeler_not_in: Optional[list[str]] = Field(
        validation_alias="labelerNotIn",
        serialization_alias="labelerNotIn",
        default=None,
    )
    project: Optional["ProjectWhere"] = None
    reviewer_in: Optional[list[str]] = Field(
        validation_alias="reviewerIn", serialization_alias="reviewerIn", default=None
    )
    reviewer_not_in: Optional[list[str]] = Field(
        validation_alias="reviewerNotIn",
        serialization_alias="reviewerNotIn",
        default=None,
    )
    search: Optional[str] = None
    type_in: Optional[list[str]] = Field(
        validation_alias="typeIn", serialization_alias="typeIn", default=None
    )
    user: Optional["UserWhere"] = None


class AppendLabelData(InputModel):
    annotation_changes: Optional["AnnotationLocalChanges"] = Field(
        validation_alias="annotationChanges",
        serialization_alias="annotationChanges",
        default=None,
    )
    asset_id: str = Field(validation_alias="assetID", serialization_alias="assetID")
    json_response: str = Field(
        validation_alias="jsonResponse", serialization_alias="jsonResponse"
    )
    model_name: Optional[str] = Field(
        validation_alias="modelName", serialization_alias="modelName", default=None
    )
    referenced_label_id: Optional[str] = Field(
        validation_alias="referencedLabelId",
        serialization_alias="referencedLabelId",
        default=None,
    )


class ApiKeyWhere(InputModel):
    key: Optional[str] = None


class OrganizationWhere(InputModel):
    id: Optional[str] = None
    user: Optional["UserWhere"] = None


class OrganizationMetricsWhere(InputModel):
    end_date: Optional[datetime] = Field(
        validation_alias="endDate", serialization_alias="endDate", default=None
    )
    organization_id: str = Field(
        validation_alias="organizationId", serialization_alias="organizationId"
    )
    start_date: Optional[datetime] = Field(
        validation_alias="startDate", serialization_alias="startDate", default=None
    )


class OrganizationMetricsAnalyticsWhere(InputModel):
    end_date: Optional[datetime] = Field(
        validation_alias="endDate", serialization_alias="endDate", default=None
    )
    granularity: Optional[Granularity] = None
    metrics: Optional[list[OrganizationMetricName]] = None
    organization_id: Optional[str] = Field(
        validation_alias="organizationId",
        serialization_alias="organizationId",
        default=None,
    )
    project_id: Optional[str] = Field(
        validation_alias="projectId", serialization_alias="projectId", default=None
    )
    start_date: Optional[datetime] = Field(
        validation_alias="startDate", serialization_alias="startDate", default=None
    )


class OrganizationProjectMetricsWhere(InputModel):
    end_date: Optional[datetime] = Field(
        validation_alias="endDate", serialization_alias="endDate", default=None
    )
    metrics: list[OrganizationMetricName]
    organization_id: Optional[str] = Field(
        validation_alias="organizationId",
        serialization_alias="organizationId",
        default=None,
    )
    search_query: Optional[str] = Field(
        validation_alias="searchQuery", serialization_alias="searchQuery", default=None
    )
    start_date: Optional[datetime] = Field(
        validation_alias="startDate", serialization_alias="startDate", default=None
    )


class ActivateOrDeactivatePluginWhere(InputModel):
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )
    project_id: str = Field(
        validation_alias="projectId", serialization_alias="projectId"
    )


class DeletePluginWhere(InputModel):
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )


class CreatePluginRunnerData(InputModel):
    handler_types: Optional[list[PluginHandlerType]] = Field(
        validation_alias="handlerTypes",
        serialization_alias="handlerTypes",
        default=None,
    )
    event_matcher: Optional[list[str]] = Field(
        validation_alias="eventMatcher",
        serialization_alias="eventMatcher",
        default=None,
    )
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )


class CreatePluginData(InputModel):
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )


class UpdatePluginRunnerData(InputModel):
    handler_types: Optional[list[PluginHandlerType]] = Field(
        validation_alias="handlerTypes",
        serialization_alias="handlerTypes",
        default=None,
    )
    event_matcher: Optional[list[str]] = Field(
        validation_alias="eventMatcher",
        serialization_alias="eventMatcher",
        default=None,
    )
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )


class CreateWebhookData(InputModel):
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )
    handler_types: Optional[list[PluginHandlerType]] = Field(
        validation_alias="handlerTypes",
        serialization_alias="handlerTypes",
        default=None,
    )
    event_matcher: Optional[list[str]] = Field(
        validation_alias="eventMatcher",
        serialization_alias="eventMatcher",
        default=None,
    )
    webhook_url: str = Field(
        validation_alias="webhookUrl", serialization_alias="webhookUrl"
    )
    header: Optional[str] = None


class UpdateWebhookData(InputModel):
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )
    handler_types: Optional[list[PluginHandlerType]] = Field(
        validation_alias="handlerTypes",
        serialization_alias="handlerTypes",
        default=None,
    )
    event_matcher: Optional[list[str]] = Field(
        validation_alias="eventMatcher",
        serialization_alias="eventMatcher",
        default=None,
    )
    webhook_url: str = Field(
        validation_alias="webhookUrl", serialization_alias="webhookUrl"
    )
    header: Optional[str] = None


class GenerateUpdateUrlData(InputModel):
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )


class GetPluginBuildErrorsData(InputModel):
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )
    created_at: Optional[datetime] = Field(
        validation_alias="createdAt", serialization_alias="createdAt", default=None
    )
    limit: Optional[int] = None
    skip: Optional[int] = None


class GetPluginLogsData(InputModel):
    project_id: str = Field(
        validation_alias="projectId", serialization_alias="projectId"
    )
    plugin_name: str = Field(
        validation_alias="pluginName", serialization_alias="pluginName"
    )
    created_at: Optional[datetime] = Field(
        validation_alias="createdAt", serialization_alias="createdAt", default=None
    )
    limit: Optional[int] = None
    skip: Optional[int] = None


class IssueWhere(InputModel):
    asset: Optional["AssetWhere"] = None
    asset_in: Optional[list[str]] = Field(
        validation_alias="assetIn", serialization_alias="assetIn", default=None
    )
    id: Optional[str] = None
    project: Optional["ProjectWhere"] = None
    status: Optional[IssueStatus] = None
    step_id_in: Optional[list[str]] = Field(
        validation_alias="stepIdIn", serialization_alias="stepIdIn", default=None
    )
    type_: Optional[IssueType] = Field(
        validation_alias="type", serialization_alias="type", default=None
    )


class IssueData(InputModel):
    status: Optional[IssueStatus] = None


class NotificationWhere(InputModel):
    id: Optional[str] = None


class CreateProjectWorkflowStepInput(InputModel):
    type_: StepType = Field(validation_alias="type", serialization_alias="type")
    name: str
    send_back_step_id: Optional[str] = Field(
        validation_alias="sendBackStepId",
        serialization_alias="sendBackStepId",
        default=None,
    )
    step_coverage: Optional[int] = Field(
        validation_alias="stepCoverage",
        serialization_alias="stepCoverage",
        default=None,
    )
    number_of_expected_labels_for_consensus: Optional[int] = Field(
        validation_alias="numberOfExpectedLabelsForConsensus",
        serialization_alias="numberOfExpectedLabelsForConsensus",
        default=None,
    )
    consensus_coverage: Optional[int] = Field(
        validation_alias="consensusCoverage",
        serialization_alias="consensusCoverage",
        default=None,
    )
    assignees: list[str]
    step_group_id: Optional[str] = Field(
        validation_alias="stepGroupId", serialization_alias="stepGroupId", default=None
    )


class UpdateProjectWorkflowStepInput(InputModel):
    id: Optional[str] = None
    type_: Optional[StepType] = Field(
        validation_alias="type", serialization_alias="type", default=None
    )
    name: Optional[str] = None
    send_back_step_id: Optional[str] = Field(
        validation_alias="sendBackStepId",
        serialization_alias="sendBackStepId",
        default=None,
    )
    step_coverage: Optional[int] = Field(
        validation_alias="stepCoverage",
        serialization_alias="stepCoverage",
        default=None,
    )
    number_of_expected_labels_for_consensus: Optional[int] = Field(
        validation_alias="numberOfExpectedLabelsForConsensus",
        serialization_alias="numberOfExpectedLabelsForConsensus",
        default=None,
    )
    consensus_coverage: Optional[int] = Field(
        validation_alias="consensusCoverage",
        serialization_alias="consensusCoverage",
        default=None,
    )
    assignees: Optional[list[str]] = None


class EditProjectWorkflowSteps(InputModel):
    creates: Optional[list["CreateProjectWorkflowStepInput"]] = None
    updates: Optional[list["UpdateProjectWorkflowStepInput"]] = None
    deletes: Optional[list[str]] = None


class EditProjectWorkflowSettingsInput(InputModel):
    project_id: str = Field(
        validation_alias="projectId", serialization_alias="projectId"
    )
    enforce_step_separation: Optional[bool] = Field(
        validation_alias="enforceStepSeparation",
        serialization_alias="enforceStepSeparation",
        default=None,
    )
    steps: Optional["EditProjectWorkflowSteps"] = None


class CreateUserData(InputModel):
    email: str
    firstname: Optional[str] = None
    lastname: Optional[str] = None
    password: Optional[str] = None
    organization_role: OrganizationRole = Field(
        validation_alias="organizationRole", serialization_alias="organizationRole"
    )


class UpdatePasswordData(InputModel):
    old_password: str = Field(
        validation_alias="oldPassword", serialization_alias="oldPassword"
    )
    new_password_1: str = Field(
        validation_alias="newPassword1", serialization_alias="newPassword1"
    )
    new_password_2: str = Field(
        validation_alias="newPassword2", serialization_alias="newPassword2"
    )


class AppendManyAssetsData(InputModel):
    content_array: list[str] = Field(
        validation_alias="contentArray", serialization_alias="contentArray"
    )
    external_id_array: Optional[list[str]] = Field(
        validation_alias="externalIDArray",
        serialization_alias="externalIDArray",
        default=None,
    )
    id_array: Optional[list[str]] = Field(
        validation_alias="idArray", serialization_alias="idArray", default=None
    )
    is_honeypot_array: list[bool] = Field(
        validation_alias="isHoneypotArray", serialization_alias="isHoneypotArray"
    )
    json_content_array: list[str] = Field(
        validation_alias="jsonContentArray", serialization_alias="jsonContentArray"
    )
    json_metadata_array: list[str] = Field(
        validation_alias="jsonMetadataArray", serialization_alias="jsonMetadataArray"
    )


class MultiLayerContent(InputModel):
    url: str
    name: Optional[str] = None


class AppendManyAssetsAsynchronouslyData(InputModel):
    content_array: Optional[list[str]] = Field(
        validation_alias="contentArray",
        serialization_alias="contentArray",
        default=None,
    )
    multi_layer_content_array: Optional[list[list["MultiLayerContent"]]] = Field(
        validation_alias="multiLayerContentArray",
        serialization_alias="multiLayerContentArray",
        default=None,
    )
    external_id_array: Optional[list[str]] = Field(
        validation_alias="externalIDArray",
        serialization_alias="externalIDArray",
        default=None,
    )
    id_array: Optional[list[str]] = Field(
        validation_alias="idArray", serialization_alias="idArray", default=None
    )
    json_metadata_array: Optional[list[str]] = Field(
        validation_alias="jsonMetadataArray",
        serialization_alias="jsonMetadataArray",
        default=None,
    )
    json_content_array: Optional[list[str]] = Field(
        validation_alias="jsonContentArray",
        serialization_alias="jsonContentArray",
        default=None,
    )
    upload_type: Optional[UploadType] = Field(
        validation_alias="uploadType", serialization_alias="uploadType", default=None
    )


class AnnotationValueCreateInput(InputModel):
    id: str
    annotation_id: str = Field(
        validation_alias="annotationId", serialization_alias="annotationId"
    )
    categories: Optional[list[str]] = None
    value: Optional[str] = None
    is_prediction: Optional[bool] = Field(
        validation_alias="isPrediction",
        serialization_alias="isPrediction",
        default=None,
    )


class AnnotationCreateInput(InputModel):
    id: str
    chat_item_id: Optional[str] = Field(
        validation_alias="chatItemId", serialization_alias="chatItemId", default=None
    )
    job: str
    task: str
    path: list[list[str]]
    values: list["AnnotationValueCreateInput"]


class AnnotationLocalChanges(InputModel):
    creates: Optional[list["AnnotationCreateInput"]] = None


class AppendManyLabelsData(InputModel):
    labels_data: list["AppendLabelData"] = Field(
        validation_alias="labelsData", serialization_alias="labelsData"
    )
    label_type: LabelType = Field(
        validation_alias="labelType", serialization_alias="labelType"
    )
    step_id: Optional[str] = Field(
        validation_alias="stepId", serialization_alias="stepId", default=None
    )
    overwrite: Optional[bool] = None


class CopyLabelsInput(InputModel):
    src_asset_id: str = Field(
        validation_alias="srcAssetId", serialization_alias="srcAssetId"
    )
    dst_asset_id: str = Field(
        validation_alias="dstAssetId", serialization_alias="dstAssetId"
    )
    project_id: str = Field(
        validation_alias="projectId", serialization_alias="projectId"
    )
    skip_rebuilds: Optional[bool] = Field(
        validation_alias="skipRebuilds",
        serialization_alias="skipRebuilds",
        default=None,
    )


class ChatItemsWhere(InputModel):
    asset_id: str = Field(validation_alias="assetId", serialization_alias="assetId")


class IssueToCreate(InputModel):
    label_id: Optional[str] = Field(
        validation_alias="labelID", serialization_alias="labelID", default=None
    )
    object_mid: Optional[str] = Field(
        validation_alias="objectMid", serialization_alias="objectMid", default=None
    )
    text: Optional[str] = None
    type_: IssueType = Field(validation_alias="type", serialization_alias="type")
    asset_id: Optional[str] = Field(
        validation_alias="assetId", serialization_alias="assetId", default=None
    )


class ValidateDataDifferencesWhere(InputModel):
    connection_id: str = Field(
        validation_alias="connectionId", serialization_alias="connectionId"
    )
    type_: DataDifferenceType = Field(
        validation_alias="type", serialization_alias="type"
    )


class DataIntegrationData(InputModel):
    allowed_paths: Optional[list[str]] = Field(
        validation_alias="allowedPaths",
        serialization_alias="allowedPaths",
        default=None,
    )
    allowed_projects: Optional[list[str]] = Field(
        validation_alias="allowedProjects",
        serialization_alias="allowedProjects",
        default=None,
    )
    aws_access_point_arn: Optional[str] = Field(
        validation_alias="awsAccessPointARN",
        serialization_alias="awsAccessPointARN",
        default=None,
    )
    aws_role_arn: Optional[str] = Field(
        validation_alias="awsRoleARN", serialization_alias="awsRoleARN", default=None
    )
    aws_role_external_id: Optional[str] = Field(
        validation_alias="awsRoleExternalId",
        serialization_alias="awsRoleExternalId",
        default=None,
    )
    azure_connection_url: Optional[str] = Field(
        validation_alias="azureConnectionURL",
        serialization_alias="azureConnectionURL",
        default=None,
    )
    azure_is_using_service_credentials: Optional[bool] = Field(
        validation_alias="azureIsUsingServiceCredentials",
        serialization_alias="azureIsUsingServiceCredentials",
        default=None,
    )
    azure_sas_token: Optional[str] = Field(
        validation_alias="azureSASToken",
        serialization_alias="azureSASToken",
        default=None,
    )
    azure_tenant_id: Optional[str] = Field(
        validation_alias="azureTenantId",
        serialization_alias="azureTenantId",
        default=None,
    )
    gcp_bucket_name: Optional[str] = Field(
        validation_alias="gcpBucketName",
        serialization_alias="gcpBucketName",
        default=None,
    )
    include_root_files: Optional[bool] = Field(
        validation_alias="includeRootFiles",
        serialization_alias="includeRootFiles",
        default=None,
    )
    internal_processing_authorized: Optional[bool] = Field(
        validation_alias="internalProcessingAuthorized",
        serialization_alias="internalProcessingAuthorized",
        default=None,
    )
    name: Optional[str] = None
    platform: Optional[DataIntegrationPlatform] = None
    status: Optional[DataIntegrationStatus] = None
    s3_access_key: Optional[str] = Field(
        validation_alias="s3AccessKey", serialization_alias="s3AccessKey", default=None
    )
    s3_bucket_name: Optional[str] = Field(
        validation_alias="s3BucketName",
        serialization_alias="s3BucketName",
        default=None,
    )
    s3_endpoint: Optional[str] = Field(
        validation_alias="s3Endpoint", serialization_alias="s3Endpoint", default=None
    )
    s3_region: Optional[str] = Field(
        validation_alias="s3Region", serialization_alias="s3Region", default=None
    )
    s3_secret_key: Optional[str] = Field(
        validation_alias="s3SecretKey", serialization_alias="s3SecretKey", default=None
    )
    s3_session_token: Optional[str] = Field(
        validation_alias="s3SessionToken",
        serialization_alias="s3SessionToken",
        default=None,
    )


class DataIntegrationWhere(InputModel):
    status: Optional[DataIntegrationStatus] = None
    id: Optional[str] = None
    name: Optional[str] = None
    platform: Optional[DataIntegrationPlatform] = None


class DataConnectionsWhere(InputModel):
    project_id: Optional[str] = Field(
        validation_alias="projectId", serialization_alias="projectId", default=None
    )
    integration_id: Optional[str] = Field(
        validation_alias="integrationId",
        serialization_alias="integrationId",
        default=None,
    )


class DataConnectionIdWhere(InputModel):
    id: str


class DataConnectionInput(InputModel):
    integration_id: str = Field(
        validation_alias="integrationId", serialization_alias="integrationId"
    )
    project_id: str = Field(
        validation_alias="projectId", serialization_alias="projectId"
    )
    selected_folders: Optional[list[str]] = Field(
        validation_alias="selectedFolders",
        serialization_alias="selectedFolders",
        default=None,
    )
    include: Optional[list[str]] = None
    exclude: Optional[list[str]] = None
    prefix: Optional[str] = None


class DataConnectionComputeDifferencesPayload(InputModel):
    blob_paths: list[str] = Field(
        validation_alias="blobPaths", serialization_alias="blobPaths"
    )
    warnings: Optional[list[str]] = None
    content_types: Optional[list[str]] = Field(
        validation_alias="contentTypes",
        serialization_alias="contentTypes",
        default=None,
    )


class ProjectUserWhere(InputModel):
    deleted: Optional[bool] = None
    id: Optional[str] = None
    project: Optional["ProjectWhere"] = None
    status: Optional[ProjectUserStatus] = None
    user: Optional["UserWhere"] = None


class RoleData(InputModel):
    role: ProjectRole


class TagData(InputModel):
    color: Optional[str] = None
    label: str


class UpdateTagData(InputModel):
    label: Optional[str] = None


class ProjectData(InputModel):
    archived: Optional[bool] = None
    compliance_tags: Optional[list[ComplianceTag]] = Field(
        validation_alias="complianceTags",
        serialization_alias="complianceTags",
        default=None,
    )
    description: Optional[str] = None
    can_navigate_between_assets: Optional[bool] = Field(
        validation_alias="canNavigateBetweenAssets",
        serialization_alias="canNavigateBetweenAssets",
        default=None,
    )
    can_skip_asset: Optional[bool] = Field(
        validation_alias="canSkipAsset",
        serialization_alias="canSkipAsset",
        default=None,
    )
    instructions: Optional[str] = None
    json_interface: Optional[str] = Field(
        validation_alias="jsonInterface",
        serialization_alias="jsonInterface",
        default=None,
    )
    metadata_properties: Optional[Any] = Field(
        validation_alias="metadataProperties",
        serialization_alias="metadataProperties",
        default=None,
    )
    title: Optional[str] = None
    should_auto_assign: Optional[bool] = Field(
        validation_alias="shouldAutoAssign",
        serialization_alias="shouldAutoAssign",
        default=None,
    )


class UpdateProjectAnonymizationInput(InputModel):
    id: str
    should_anonymize: bool = Field(
        validation_alias="shouldAnonymize", serialization_alias="shouldAnonymize"
    )


class ProjectWhere(InputModel):
    id: Optional[str] = None
    archived: Optional[bool] = None
    deleted: Optional[bool] = None
    search_query: Optional[str] = Field(
        validation_alias="searchQuery", serialization_alias="searchQuery", default=None
    )
    starred: Optional[bool] = None
    updated_at_gte: Optional[str] = Field(
        validation_alias="updatedAtGte",
        serialization_alias="updatedAtGte",
        default=None,
    )
    updated_at_lte: Optional[str] = Field(
        validation_alias="updatedAtLte",
        serialization_alias="updatedAtLte",
        default=None,
    )
    organization_id: Optional[str] = Field(
        validation_alias="organizationId",
        serialization_alias="organizationId",
        default=None,
    )
    tag_ids: Optional[list[str]] = Field(
        validation_alias="tagIds", serialization_alias="tagIds", default=None
    )


class CopyProjectData(InputModel):
    project_id: str = Field(
        validation_alias="projectId", serialization_alias="projectId"
    )
    should_copy_assets: Optional[bool] = Field(
        validation_alias="shouldCopyAssets",
        serialization_alias="shouldCopyAssets",
        default=None,
    )
    should_copy_users: Optional[bool] = Field(
        validation_alias="shouldCopyUsers",
        serialization_alias="shouldCopyUsers",
        default=None,
    )


class AppendToRolesData(InputModel):
    user_email: str = Field(
        validation_alias="userEmail", serialization_alias="userEmail"
    )
    role: ProjectRole


class CreateProjectData(InputModel):
    description: str
    input_type: Optional[InputType] = Field(
        validation_alias="inputType", serialization_alias="inputType", default=None
    )
    json_interface: Optional[str] = Field(
        validation_alias="jsonInterface",
        serialization_alias="jsonInterface",
        default=None,
    )
    title: str
    compliance_tags: Optional[list[ComplianceTag]] = Field(
        validation_alias="complianceTags",
        serialization_alias="complianceTags",
        default=None,
    )
    from_demo_project: Optional[DemoProjectType] = Field(
        validation_alias="fromDemoProject",
        serialization_alias="fromDemoProject",
        default=None,
    )
    pixel_labeling: Optional[bool] = Field(
        validation_alias="pixelLabeling",
        serialization_alias="pixelLabeling",
        default=None,
    )


UserWhere.model_rebuild()
AssetWhere.model_rebuild()
LabelWhere.model_rebuild()
AppendLabelData.model_rebuild()
OrganizationWhere.model_rebuild()
IssueWhere.model_rebuild()
EditProjectWorkflowSteps.model_rebuild()
EditProjectWorkflowSettingsInput.model_rebuild()
AppendManyAssetsAsynchronouslyData.model_rebuild()
AnnotationCreateInput.model_rebuild()
AnnotationLocalChanges.model_rebuild()
AppendManyLabelsData.model_rebuild()
ProjectUserWhere.model_rebuild()

__all__ = [
    "ActivateOrDeactivatePluginWhere",
    "AnnotationCreateInput",
    "AnnotationLocalChanges",
    "AnnotationValueCreateInput",
    "ApiKeyWhere",
    "AppendLabelData",
    "AppendManyAssetsAsynchronouslyData",
    "AppendManyAssetsData",
    "AppendManyLabelsData",
    "AppendToRolesData",
    "AssetData",
    "AssetWhere",
    "ChatItemsWhere",
    "CheckedTagData",
    "CopyLabelsInput",
    "CopyProjectData",
    "CreatePluginData",
    "CreatePluginRunnerData",
    "CreateProjectData",
    "CreateProjectWorkflowStepInput",
    "CreateUserData",
    "CreateWebhookData",
    "DataConnectionComputeDifferencesPayload",
    "DataConnectionIdWhere",
    "DataConnectionInput",
    "DataConnectionsWhere",
    "DataIntegrationData",
    "DataIntegrationWhere",
    "DeletePluginWhere",
    "EditProjectWorkflowSettingsInput",
    "EditProjectWorkflowSteps",
    "GenerateUpdateUrlData",
    "GetPluginBuildErrorsData",
    "GetPluginLogsData",
    "IssueData",
    "IssueToCreate",
    "IssueWhere",
    "LabelWhere",
    "MultiLayerContent",
    "NotificationWhere",
    "OrganizationMetricsAnalyticsWhere",
    "OrganizationMetricsWhere",
    "OrganizationProjectMetricsWhere",
    "OrganizationWhere",
    "ProjectData",
    "ProjectUserWhere",
    "ProjectWhere",
    "RoleData",
    "StepIdAndStatusInput",
    "TagData",
    "UpdatePasswordData",
    "UpdatePluginRunnerData",
    "UpdateProjectAnonymizationInput",
    "UpdateProjectWorkflowStepInput",
    "UpdateTagData",
    "UpdateWebhookData",
    "UserData",
    "UserWhere",
    "ValidateDataDifferencesWhere",
]
