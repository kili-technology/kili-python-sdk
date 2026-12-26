from datetime import datetime
from typing import Any, Optional

from pydantic import Field

from kili.domain_api.graphql.partial import NOT_SELECTED, JsonObject, PartialModel

from .enums import (
    ComplianceTag,
    DataIntegrationPlatform,
    DataIntegrationStatus,
    InputType,
    IssueStatus,
    IssueType,
    LabelType,
    LicenseCountingMode,
    LicenseType,
    OrganizationRole,
    PluginHandlerType,
    ProjectRole,
    ProjectUserStatus,
    Status,
    StepStatus,
    StepType,
    UserStatus,
    WorkflowVersion,
)


class AssetWorkflowStep(PartialModel):
    id: str = NOT_SELECTED
    step_id: str = Field(
        validation_alias="stepId", serialization_alias="stepId", default=NOT_SELECTED
    )
    name: str = NOT_SELECTED
    type_: StepType = Field(
        validation_alias="type", serialization_alias="type", default=NOT_SELECTED
    )
    status: StepStatus = NOT_SELECTED
    order: int = NOT_SELECTED
    step_group_id: str = Field(
        validation_alias="stepGroupId",
        serialization_alias="stepGroupId",
        default=NOT_SELECTED,
    )
    step_group_name: str = Field(
        validation_alias="stepGroupName",
        serialization_alias="stepGroupName",
        default=NOT_SELECTED,
    )
    skip_reason: Optional[str] = Field(
        validation_alias="skipReason",
        serialization_alias="skipReason",
        default=NOT_SELECTED,
    )
    updated_at: datetime = Field(
        validation_alias="updatedAt",
        serialization_alias="updatedAt",
        default=NOT_SELECTED,
    )


class User(PartialModel):
    id: str = NOT_SELECTED
    email: str = NOT_SELECTED
    firstname: Optional[str] = NOT_SELECTED
    lastname: Optional[str] = NOT_SELECTED
    activated: bool = NOT_SELECTED
    organization_id: str = Field(
        validation_alias="organizationId",
        serialization_alias="organizationId",
        default=NOT_SELECTED,
    )
    organization_role: Optional[OrganizationRole] = Field(
        validation_alias="organizationRole",
        serialization_alias="organizationRole",
        default=NOT_SELECTED,
    )
    status: Optional[UserStatus] = NOT_SELECTED
    is_service_account: bool = Field(
        validation_alias="isServiceAccount",
        serialization_alias="isServiceAccount",
        default=NOT_SELECTED,
    )
    last_sign_in: Optional[datetime] = Field(
        validation_alias="lastSignIn",
        serialization_alias="lastSignIn",
        default=NOT_SELECTED,
    )
    created_at: datetime = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    updated_at: datetime = Field(
        validation_alias="updatedAt",
        serialization_alias="updatedAt",
        default=NOT_SELECTED,
    )


class Label(PartialModel):
    id: str = NOT_SELECTED
    asset_id: str = Field(
        validation_alias="assetId", serialization_alias="assetId", default=NOT_SELECTED
    )
    project_id: str = Field(
        validation_alias="projectId",
        serialization_alias="projectId",
        default=NOT_SELECTED,
    )
    author_id: str = Field(
        validation_alias="authorId",
        serialization_alias="authorId",
        default=NOT_SELECTED,
    )
    author: User = NOT_SELECTED
    created_at: datetime = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    label_type: LabelType = Field(
        validation_alias="labelType",
        serialization_alias="labelType",
        default=NOT_SELECTED,
    )
    json_response: JsonObject = Field(
        validation_alias="jsonResponse",
        serialization_alias="jsonResponse",
        default=NOT_SELECTED,
    )
    json_response_url: Optional[str] = Field(
        validation_alias="jsonResponseUrl",
        serialization_alias="jsonResponseUrl",
        default=NOT_SELECTED,
    )
    seconds_to_label: Optional[float] = Field(
        validation_alias="secondsToLabel",
        serialization_alias="secondsToLabel",
        default=NOT_SELECTED,
    )
    total_seconds_to_label: Optional[int] = Field(
        validation_alias="totalSecondsToLabel",
        serialization_alias="totalSecondsToLabel",
        default=NOT_SELECTED,
    )
    model_name: Optional[str] = Field(
        validation_alias="modelName",
        serialization_alias="modelName",
        default=NOT_SELECTED,
    )
    number_of_annotations: Optional[int] = Field(
        validation_alias="numberOfAnnotations",
        serialization_alias="numberOfAnnotations",
        default=NOT_SELECTED,
    )
    honeypot_mark: Optional[float] = Field(
        validation_alias="honeypotMark",
        serialization_alias="honeypotMark",
        default=NOT_SELECTED,
    )
    inference_mark: Optional[float] = Field(
        validation_alias="inferenceMark",
        serialization_alias="inferenceMark",
        default=NOT_SELECTED,
    )
    review_score: Optional[float] = Field(
        validation_alias="reviewScore",
        serialization_alias="reviewScore",
        default=NOT_SELECTED,
    )
    is_honeypot: bool = Field(
        validation_alias="isHoneypot",
        serialization_alias="isHoneypot",
        default=NOT_SELECTED,
    )
    is_latest_label_for_user: bool = Field(
        validation_alias="isLatestLabelForUser",
        serialization_alias="isLatestLabelForUser",
        default=NOT_SELECTED,
    )
    is_latest_default_label_for_user: bool = Field(
        validation_alias="isLatestDefaultLabelForUser",
        serialization_alias="isLatestDefaultLabelForUser",
        default=NOT_SELECTED,
    )
    is_latest_review_label_for_user: bool = Field(
        validation_alias="isLatestReviewLabelForUser",
        serialization_alias="isLatestReviewLabelForUser",
        default=NOT_SELECTED,
    )
    is_latest_prediction_label_for_user: bool = Field(
        validation_alias="isLatestPredictionLabelForUser",
        serialization_alias="isLatestPredictionLabelForUser",
        default=NOT_SELECTED,
    )
    is_sent_back_to_queue: Optional[bool] = Field(
        validation_alias="isSentBackToQueue",
        serialization_alias="isSentBackToQueue",
        default=NOT_SELECTED,
    )
    version: int = NOT_SELECTED


class PageResolution(PartialModel):
    page_number: int = Field(
        validation_alias="pageNumber",
        serialization_alias="pageNumber",
        default=NOT_SELECTED,
    )
    width: int = NOT_SELECTED
    height: int = NOT_SELECTED
    rotation: Optional[int] = NOT_SELECTED


class ProjectUser(PartialModel):
    id: str = NOT_SELECTED
    role: ProjectRole = NOT_SELECTED
    activated: bool = NOT_SELECTED
    starred: bool = NOT_SELECTED
    status: ProjectUserStatus = NOT_SELECTED
    user: User = NOT_SELECTED


class Resolution(PartialModel):
    width: int = NOT_SELECTED
    height: int = NOT_SELECTED


class Asset(PartialModel):
    id: str = NOT_SELECTED
    external_id: Optional[str] = Field(
        validation_alias="externalId",
        serialization_alias="externalId",
        default=NOT_SELECTED,
    )
    content: str = NOT_SELECTED
    json_content: Optional[str] = Field(
        validation_alias="jsonContent",
        serialization_alias="jsonContent",
        default=NOT_SELECTED,
    )
    json_metadata: Optional[JsonObject] = Field(
        validation_alias="jsonMetadata",
        serialization_alias="jsonMetadata",
        default=NOT_SELECTED,
    )
    ocr_metadata: Optional[JsonObject] = Field(
        validation_alias="ocrMetadata",
        serialization_alias="ocrMetadata",
        default=NOT_SELECTED,
    )
    created_at: datetime = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    updated_at: datetime = Field(
        validation_alias="updatedAt",
        serialization_alias="updatedAt",
        default=NOT_SELECTED,
    )
    status: Status = NOT_SELECTED
    skipped: bool = NOT_SELECTED
    priority: int = NOT_SELECTED
    duration: Optional[int] = NOT_SELECTED
    is_honeypot: Optional[bool] = Field(
        validation_alias="isHoneypot",
        serialization_alias="isHoneypot",
        default=NOT_SELECTED,
    )
    is_to_review: Optional[bool] = Field(
        validation_alias="isToReview",
        serialization_alias="isToReview",
        default=NOT_SELECTED,
    )
    is_used_for_consensus: Optional[bool] = Field(
        validation_alias="isUsedForConsensus",
        serialization_alias="isUsedForConsensus",
        default=NOT_SELECTED,
    )
    consensus_mark: Optional[float] = Field(
        validation_alias="consensusMark",
        serialization_alias="consensusMark",
        default=NOT_SELECTED,
    )
    honeypot_mark: Optional[float] = Field(
        validation_alias="honeypotMark",
        serialization_alias="honeypotMark",
        default=NOT_SELECTED,
    )
    inference_mark: Optional[float] = Field(
        validation_alias="inferenceMark",
        serialization_alias="inferenceMark",
        default=NOT_SELECTED,
    )
    project_id: str = Field(
        validation_alias="projectId",
        serialization_alias="projectId",
        default=NOT_SELECTED,
    )
    resolution: Optional[Resolution] = NOT_SELECTED
    page_resolutions: Optional[list[PageResolution]] = Field(
        validation_alias="pageResolutions",
        serialization_alias="pageResolutions",
        default=NOT_SELECTED,
    )
    current_step: Optional[AssetWorkflowStep] = Field(
        validation_alias="currentStep",
        serialization_alias="currentStep",
        default=NOT_SELECTED,
    )
    labels: list[Label] = NOT_SELECTED
    latest_label: Optional[Label] = Field(
        validation_alias="latestLabel",
        serialization_alias="latestLabel",
        default=NOT_SELECTED,
    )
    latest_labels: list[Label] = Field(
        validation_alias="latestLabels",
        serialization_alias="latestLabels",
        default=NOT_SELECTED,
    )
    to_be_labeled_by: list[ProjectUser] = Field(
        validation_alias="toBeLabeledBy",
        serialization_alias="toBeLabeledBy",
        default=NOT_SELECTED,
    )


class AssetFailure(PartialModel):
    asset_id: str = Field(
        validation_alias="assetId", serialization_alias="assetId", default=NOT_SELECTED
    )
    external_id: Optional[str] = Field(
        validation_alias="externalId",
        serialization_alias="externalId",
        default=NOT_SELECTED,
    )
    details: Optional[str] = NOT_SELECTED


class AssetRef(PartialModel):
    asset_id: str = Field(
        validation_alias="assetId", serialization_alias="assetId", default=NOT_SELECTED
    )
    external_id: Optional[str] = Field(
        validation_alias="externalId",
        serialization_alias="externalId",
        default=NOT_SELECTED,
    )


class AssetActionOutput(PartialModel):
    succeeded: list[AssetRef] = NOT_SELECTED
    declined: list[AssetRef] = NOT_SELECTED
    failed: list[AssetFailure] = NOT_SELECTED


class Comment(PartialModel):
    id: str = NOT_SELECTED
    issue_id: str = Field(
        validation_alias="issueId", serialization_alias="issueId", default=NOT_SELECTED
    )
    text: str = NOT_SELECTED
    author_id_user: str = Field(
        validation_alias="authorIdUser",
        serialization_alias="authorIdUser",
        default=NOT_SELECTED,
    )
    created_at: datetime = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    updated_at: datetime = Field(
        validation_alias="updatedAt",
        serialization_alias="updatedAt",
        default=NOT_SELECTED,
    )
    author_user: User = Field(
        validation_alias="authorUser",
        serialization_alias="authorUser",
        default=NOT_SELECTED,
    )


class DataDifferencesSummary(PartialModel):
    added: int = NOT_SELECTED
    removed: int = NOT_SELECTED
    total: int = NOT_SELECTED
    warnings: Optional[list[str]] = NOT_SELECTED
    error: Optional[str] = NOT_SELECTED


class DataIntegration(PartialModel):
    id: str = NOT_SELECTED
    name: str = NOT_SELECTED
    platform: DataIntegrationPlatform = NOT_SELECTED
    status: DataIntegrationStatus = NOT_SELECTED
    organization_id: Optional[str] = Field(
        validation_alias="organizationId",
        serialization_alias="organizationId",
        default=NOT_SELECTED,
    )
    created_at: datetime = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    updated_at: datetime = Field(
        validation_alias="updatedAt",
        serialization_alias="updatedAt",
        default=NOT_SELECTED,
    )
    last_check: datetime = Field(
        validation_alias="lastCheck",
        serialization_alias="lastCheck",
        default=NOT_SELECTED,
    )
    allowed_paths: Optional[list[str]] = Field(
        validation_alias="allowedPaths",
        serialization_alias="allowedPaths",
        default=NOT_SELECTED,
    )
    allowed_projects: Optional[list[str]] = Field(
        validation_alias="allowedProjects",
        serialization_alias="allowedProjects",
        default=NOT_SELECTED,
    )
    include_root_files: Optional[bool] = Field(
        validation_alias="includeRootFiles",
        serialization_alias="includeRootFiles",
        default=NOT_SELECTED,
    )
    internal_processing_authorized: Optional[bool] = Field(
        validation_alias="internalProcessingAuthorized",
        serialization_alias="internalProcessingAuthorized",
        default=NOT_SELECTED,
    )
    aws_access_point_arn: Optional[str] = Field(
        validation_alias="awsAccessPointARN",
        serialization_alias="awsAccessPointARN",
        default=NOT_SELECTED,
    )
    aws_role_arn: Optional[str] = Field(
        validation_alias="awsRoleARN",
        serialization_alias="awsRoleARN",
        default=NOT_SELECTED,
    )
    aws_role_external_id: Optional[str] = Field(
        validation_alias="awsRoleExternalId",
        serialization_alias="awsRoleExternalId",
        default=NOT_SELECTED,
    )
    azure_connection_url: Optional[str] = Field(
        validation_alias="azureConnectionURL",
        serialization_alias="azureConnectionURL",
        default=NOT_SELECTED,
    )
    azure_is_using_service_credentials: Optional[bool] = Field(
        validation_alias="azureIsUsingServiceCredentials",
        serialization_alias="azureIsUsingServiceCredentials",
        default=NOT_SELECTED,
    )
    azure_tenant_id: Optional[str] = Field(
        validation_alias="azureTenantId",
        serialization_alias="azureTenantId",
        default=NOT_SELECTED,
    )
    gcp_bucket_name: Optional[str] = Field(
        validation_alias="gcpBucketName",
        serialization_alias="gcpBucketName",
        default=NOT_SELECTED,
    )
    s3_bucket_name: Optional[str] = Field(
        validation_alias="s3BucketName",
        serialization_alias="s3BucketName",
        default=NOT_SELECTED,
    )
    s3_endpoint: Optional[str] = Field(
        validation_alias="s3Endpoint",
        serialization_alias="s3Endpoint",
        default=NOT_SELECTED,
    )
    s3_region: Optional[str] = Field(
        validation_alias="s3Region",
        serialization_alias="s3Region",
        default=NOT_SELECTED,
    )


class DataConnection(PartialModel):
    id: str = NOT_SELECTED
    project_id: str = Field(
        validation_alias="projectId",
        serialization_alias="projectId",
        default=NOT_SELECTED,
    )
    data_integration_id: str = Field(
        validation_alias="dataIntegrationId",
        serialization_alias="dataIntegrationId",
        default=NOT_SELECTED,
    )
    data_integration: DataIntegration = Field(
        validation_alias="dataIntegration",
        serialization_alias="dataIntegration",
        default=NOT_SELECTED,
    )
    last_check: Optional[datetime] = Field(
        validation_alias="lastCheck",
        serialization_alias="lastCheck",
        default=NOT_SELECTED,
    )
    number_of_assets: int = Field(
        validation_alias="numberOfAssets",
        serialization_alias="numberOfAssets",
        default=NOT_SELECTED,
    )
    selected_folders: Optional[list[str]] = Field(
        validation_alias="selectedFolders",
        serialization_alias="selectedFolders",
        default=NOT_SELECTED,
    )
    prefix: Optional[str] = NOT_SELECTED
    include: Optional[list[str]] = NOT_SELECTED
    exclude: Optional[list[str]] = NOT_SELECTED
    is_checking: bool = Field(
        validation_alias="isChecking",
        serialization_alias="isChecking",
        default=NOT_SELECTED,
    )
    is_applying_data_differences: bool = Field(
        validation_alias="isApplyingDataDifferences",
        serialization_alias="isApplyingDataDifferences",
        default=NOT_SELECTED,
    )
    data_differences_summary: Optional[DataDifferencesSummary] = Field(
        validation_alias="dataDifferencesSummary",
        serialization_alias="dataDifferencesSummary",
        default=NOT_SELECTED,
    )


class ProjectWorkflowStep(PartialModel):
    id: str = NOT_SELECTED
    name: str = NOT_SELECTED
    type_: StepType = Field(
        validation_alias="type", serialization_alias="type", default=NOT_SELECTED
    )
    order: int = NOT_SELECTED
    step_group_id: str = Field(
        validation_alias="stepGroupId",
        serialization_alias="stepGroupId",
        default=NOT_SELECTED,
    )
    send_back_step_id: Optional[str] = Field(
        validation_alias="sendBackStepId",
        serialization_alias="sendBackStepId",
        default=NOT_SELECTED,
    )
    consensus_coverage: Optional[int] = Field(
        validation_alias="consensusCoverage",
        serialization_alias="consensusCoverage",
        default=NOT_SELECTED,
    )
    number_of_expected_labels_for_consensus: Optional[int] = Field(
        validation_alias="numberOfExpectedLabelsForConsensus",
        serialization_alias="numberOfExpectedLabelsForConsensus",
        default=NOT_SELECTED,
    )
    step_coverage: Optional[int] = Field(
        validation_alias="stepCoverage",
        serialization_alias="stepCoverage",
        default=NOT_SELECTED,
    )
    use_honeypot: bool = Field(
        validation_alias="useHoneypot",
        serialization_alias="useHoneypot",
        default=NOT_SELECTED,
    )
    created_at: Optional[datetime] = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    updated_at: Optional[datetime] = Field(
        validation_alias="updatedAt",
        serialization_alias="updatedAt",
        default=NOT_SELECTED,
    )
    assignees: list[User] = NOT_SELECTED


class Issue(PartialModel):
    id: str = NOT_SELECTED
    type_: IssueType = Field(
        validation_alias="type", serialization_alias="type", default=NOT_SELECTED
    )
    status: IssueStatus = NOT_SELECTED
    project_id: str = Field(
        validation_alias="projectId",
        serialization_alias="projectId",
        default=NOT_SELECTED,
    )
    asset_id: str = Field(
        validation_alias="assetId", serialization_alias="assetId", default=NOT_SELECTED
    )
    label_id: Optional[str] = Field(
        validation_alias="labelId", serialization_alias="labelId", default=NOT_SELECTED
    )
    object_mid: Optional[str] = Field(
        validation_alias="objectMid",
        serialization_alias="objectMid",
        default=NOT_SELECTED,
    )
    step_id: Optional[str] = Field(
        validation_alias="stepId", serialization_alias="stepId", default=NOT_SELECTED
    )
    author_id_user: str = Field(
        validation_alias="authorIdUser",
        serialization_alias="authorIdUser",
        default=NOT_SELECTED,
    )
    assignee_id_user: Optional[str] = Field(
        validation_alias="assigneeIdUser",
        serialization_alias="assigneeIdUser",
        default=NOT_SELECTED,
    )
    created_at: datetime = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    updated_at: datetime = Field(
        validation_alias="updatedAt",
        serialization_alias="updatedAt",
        default=NOT_SELECTED,
    )
    author_user: User = Field(
        validation_alias="authorUser",
        serialization_alias="authorUser",
        default=NOT_SELECTED,
    )
    assignee_user: Optional[User] = Field(
        validation_alias="assigneeUser",
        serialization_alias="assigneeUser",
        default=NOT_SELECTED,
    )
    asset: Optional[Asset] = NOT_SELECTED
    step: Optional[ProjectWorkflowStep] = NOT_SELECTED
    comments: Optional[list[Comment]] = NOT_SELECTED


class License(PartialModel):
    type_: Optional[LicenseType] = Field(
        validation_alias="type", serialization_alias="type", default=NOT_SELECTED
    )
    start_date: Optional[str] = Field(
        validation_alias="startDate",
        serialization_alias="startDate",
        default=NOT_SELECTED,
    )
    expiry_date: Optional[str] = Field(
        validation_alias="expiryDate",
        serialization_alias="expiryDate",
        default=NOT_SELECTED,
    )
    seats: Optional[int] = NOT_SELECTED
    counting_mode: Optional[LicenseCountingMode] = Field(
        validation_alias="countingMode",
        serialization_alias="countingMode",
        default=NOT_SELECTED,
    )
    input_type: Optional[list[str]] = Field(
        validation_alias="inputType",
        serialization_alias="inputType",
        default=NOT_SELECTED,
    )
    max_number_of_assets: Optional[int] = Field(
        validation_alias="maxNumberOfAssets",
        serialization_alias="maxNumberOfAssets",
        default=NOT_SELECTED,
    )
    max_number_of_labeled_assets: Optional[int] = Field(
        validation_alias="maxNumberOfLabeledAssets",
        serialization_alias="maxNumberOfLabeledAssets",
        default=NOT_SELECTED,
    )
    max_number_of_annotations: Optional[int] = Field(
        validation_alias="maxNumberOfAnnotations",
        serialization_alias="maxNumberOfAnnotations",
        default=NOT_SELECTED,
    )
    max_number_of_project_users: Optional[int] = Field(
        validation_alias="maxNumberOfProjectUsers",
        serialization_alias="maxNumberOfProjectUsers",
        default=NOT_SELECTED,
    )
    contracted_labeling_hours: Optional[int] = Field(
        validation_alias="contractedLabelingHours",
        serialization_alias="contractedLabelingHours",
        default=NOT_SELECTED,
    )
    allow_overage: Optional[bool] = Field(
        validation_alias="allowOverage",
        serialization_alias="allowOverage",
        default=NOT_SELECTED,
    )
    upload_local_data: Optional[bool] = Field(
        validation_alias="uploadLocalData",
        serialization_alias="uploadLocalData",
        default=NOT_SELECTED,
    )
    upload_cloud_data: Optional[bool] = Field(
        validation_alias="uploadCloudData",
        serialization_alias="uploadCloudData",
        default=NOT_SELECTED,
    )
    enable_smart_tools: Optional[bool] = Field(
        validation_alias="enableSmartTools",
        serialization_alias="enableSmartTools",
        default=NOT_SELECTED,
    )
    can_use_plugins: Optional[bool] = Field(
        validation_alias="canUsePlugins",
        serialization_alias="canUsePlugins",
        default=NOT_SELECTED,
    )


class Organization(PartialModel):
    id: str = NOT_SELECTED
    name: str = NOT_SELECTED
    created_at: Optional[datetime] = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    active_users_count: int = Field(
        validation_alias="activeUsersCount",
        serialization_alias="activeUsersCount",
        default=NOT_SELECTED,
    )
    license: Optional[License] = NOT_SELECTED
    users: Optional[list[Optional[User]]] = NOT_SELECTED


class Plugin(PartialModel):
    id: Optional[str] = NOT_SELECTED
    name: str = NOT_SELECTED
    project_ids: Optional[list[str]] = Field(
        validation_alias="projectIds",
        serialization_alias="projectIds",
        default=NOT_SELECTED,
    )
    handler_types: list[PluginHandlerType] = Field(
        validation_alias="handlerTypes",
        serialization_alias="handlerTypes",
        default=NOT_SELECTED,
    )
    event_matcher: list[str] = Field(
        validation_alias="eventMatcher",
        serialization_alias="eventMatcher",
        default=NOT_SELECTED,
    )
    organization_id: str = Field(
        validation_alias="organizationId",
        serialization_alias="organizationId",
        default=NOT_SELECTED,
    )
    created_at: datetime = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    updated_at: datetime = Field(
        validation_alias="updatedAt",
        serialization_alias="updatedAt",
        default=NOT_SELECTED,
    )


class StepGroup(PartialModel):
    id: str = NOT_SELECTED
    name: str = NOT_SELECTED
    order: int = NOT_SELECTED
    allowed_job_names: list[str] = Field(
        validation_alias="allowedJobNames",
        serialization_alias="allowedJobNames",
        default=NOT_SELECTED,
    )
    steps: list[ProjectWorkflowStep] = NOT_SELECTED


class Project(PartialModel):
    id: str = NOT_SELECTED
    title: Optional[str] = NOT_SELECTED
    description: Optional[str] = NOT_SELECTED
    instructions: Optional[str] = NOT_SELECTED
    input_type: InputType = Field(
        validation_alias="inputType",
        serialization_alias="inputType",
        default=NOT_SELECTED,
    )
    json_interface: Optional[JsonObject] = Field(
        validation_alias="jsonInterface",
        serialization_alias="jsonInterface",
        default=NOT_SELECTED,
    )
    metadata_properties: Any = Field(
        validation_alias="metadataProperties",
        serialization_alias="metadataProperties",
        default=NOT_SELECTED,
    )
    geospatial_settings: Optional[Any] = Field(
        validation_alias="geospatialSettings",
        serialization_alias="geospatialSettings",
        default=NOT_SELECTED,
    )
    compliance_tags: Optional[list[Optional[ComplianceTag]]] = Field(
        validation_alias="complianceTags",
        serialization_alias="complianceTags",
        default=NOT_SELECTED,
    )
    workflow_version: Optional[WorkflowVersion] = Field(
        validation_alias="workflowVersion",
        serialization_alias="workflowVersion",
        default=NOT_SELECTED,
    )
    created_at: datetime = Field(
        validation_alias="createdAt",
        serialization_alias="createdAt",
        default=NOT_SELECTED,
    )
    updated_at: datetime = Field(
        validation_alias="updatedAt",
        serialization_alias="updatedAt",
        default=NOT_SELECTED,
    )
    archived_at: Optional[datetime] = Field(
        validation_alias="archivedAt",
        serialization_alias="archivedAt",
        default=NOT_SELECTED,
    )
    starred: bool = NOT_SELECTED
    is_anonymized: bool = Field(
        validation_alias="isAnonymized",
        serialization_alias="isAnonymized",
        default=NOT_SELECTED,
    )
    author: Optional[User] = NOT_SELECTED
    roles: Optional[list[ProjectUser]] = NOT_SELECTED
    steps: list[ProjectWorkflowStep] = NOT_SELECTED
    step_groups: list[StepGroup] = Field(
        validation_alias="stepGroups",
        serialization_alias="stepGroups",
        default=NOT_SELECTED,
    )
    can_navigate_between_assets: Optional[bool] = Field(
        validation_alias="canNavigateBetweenAssets",
        serialization_alias="canNavigateBetweenAssets",
        default=NOT_SELECTED,
    )
    can_skip_asset: Optional[bool] = Field(
        validation_alias="canSkipAsset",
        serialization_alias="canSkipAsset",
        default=NOT_SELECTED,
    )
    should_auto_assign: Optional[bool] = Field(
        validation_alias="shouldAutoAssign",
        serialization_alias="shouldAutoAssign",
        default=NOT_SELECTED,
    )
    enforce_step_separation: Optional[bool] = Field(
        validation_alias="enforceStepSeparation",
        serialization_alias="enforceStepSeparation",
        default=NOT_SELECTED,
    )
    use_honey_pot: Optional[bool] = Field(
        validation_alias="useHoneyPot",
        serialization_alias="useHoneyPot",
        default=NOT_SELECTED,
    )
    min_consensus_size: Optional[int] = Field(
        validation_alias="minConsensusSize",
        serialization_alias="minConsensusSize",
        default=NOT_SELECTED,
    )
    consensus_tot_coverage: Optional[int] = Field(
        validation_alias="consensusTotCoverage",
        serialization_alias="consensusTotCoverage",
        default=NOT_SELECTED,
    )
    review_coverage: Optional[int] = Field(
        validation_alias="reviewCoverage",
        serialization_alias="reviewCoverage",
        default=NOT_SELECTED,
    )
    consensus_mark: Optional[float] = Field(
        validation_alias="consensusMark",
        serialization_alias="consensusMark",
        default=NOT_SELECTED,
    )
    honeypot_mark: Optional[float] = Field(
        validation_alias="honeypotMark",
        serialization_alias="honeypotMark",
        default=NOT_SELECTED,
    )
    number_of_assets: Optional[int] = Field(
        validation_alias="numberOfAssets",
        serialization_alias="numberOfAssets",
        default=NOT_SELECTED,
    )
    number_of_remaining_assets: Optional[int] = Field(
        validation_alias="numberOfRemainingAssets",
        serialization_alias="numberOfRemainingAssets",
        default=NOT_SELECTED,
    )
    number_of_reviewed_assets: Optional[int] = Field(
        validation_alias="numberOfReviewedAssets",
        serialization_alias="numberOfReviewedAssets",
        default=NOT_SELECTED,
    )
    number_of_skipped_assets: Optional[int] = Field(
        validation_alias="numberOfSkippedAssets",
        serialization_alias="numberOfSkippedAssets",
        default=NOT_SELECTED,
    )
    number_of_open_issues: Optional[int] = Field(
        validation_alias="numberOfOpenIssues",
        serialization_alias="numberOfOpenIssues",
        default=NOT_SELECTED,
    )
    number_of_solved_issues: Optional[int] = Field(
        validation_alias="numberOfSolvedIssues",
        serialization_alias="numberOfSolvedIssues",
        default=NOT_SELECTED,
    )
    number_of_open_questions: Optional[int] = Field(
        validation_alias="numberOfOpenQuestions",
        serialization_alias="numberOfOpenQuestions",
        default=NOT_SELECTED,
    )
    number_of_solved_questions: Optional[int] = Field(
        validation_alias="numberOfSolvedQuestions",
        serialization_alias="numberOfSolvedQuestions",
        default=NOT_SELECTED,
    )


class ProjectWorkflowSettings(PartialModel):
    enforce_step_separation: bool = Field(
        validation_alias="enforceStepSeparation",
        serialization_alias="enforceStepSeparation",
        default=NOT_SELECTED,
    )
    steps: Optional[list[ProjectWorkflowStep]] = NOT_SELECTED


class Tag(PartialModel):
    id: str = NOT_SELECTED
    label: str = NOT_SELECTED
    color: Optional[str] = NOT_SELECTED
    organization_id: str = Field(
        validation_alias="organizationId",
        serialization_alias="organizationId",
        default=NOT_SELECTED,
    )
    checked_for_projects: Optional[list[str]] = Field(
        validation_alias="checkedForProjects",
        serialization_alias="checkedForProjects",
        default=NOT_SELECTED,
    )


AssetWorkflowStep.model_rebuild()
User.model_rebuild()
Label.model_rebuild()
PageResolution.model_rebuild()
ProjectUser.model_rebuild()
Resolution.model_rebuild()
Asset.model_rebuild()
AssetFailure.model_rebuild()
AssetRef.model_rebuild()
AssetActionOutput.model_rebuild()
Comment.model_rebuild()
DataDifferencesSummary.model_rebuild()
DataIntegration.model_rebuild()
DataConnection.model_rebuild()
ProjectWorkflowStep.model_rebuild()
Issue.model_rebuild()
License.model_rebuild()
Organization.model_rebuild()
Plugin.model_rebuild()
StepGroup.model_rebuild()
Project.model_rebuild()
ProjectWorkflowSettings.model_rebuild()
Tag.model_rebuild()

__all__ = [
    "Asset",
    "AssetActionOutput",
    "AssetFailure",
    "AssetRef",
    "AssetWorkflowStep",
    "Comment",
    "DataConnection",
    "DataDifferencesSummary",
    "DataIntegration",
    "Issue",
    "Label",
    "License",
    "Organization",
    "PageResolution",
    "Plugin",
    "Project",
    "ProjectUser",
    "ProjectWorkflowSettings",
    "ProjectWorkflowStep",
    "Resolution",
    "StepGroup",
    "Tag",
    "User",
]
