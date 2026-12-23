from typing import Union

from .base_operation import GraphQLField, GraphQLLeafField
from .custom_typing_fields import (
    AssetActionOutputGraphQLField,
    AssetFailureGraphQLField,
    AssetGraphQLField,
    AssetRefGraphQLField,
    AssetWorkflowStepGraphQLField,
    CommentGraphQLField,
    DataConnectionGraphQLField,
    DataDifferencesSummaryGraphQLField,
    DataIntegrationGraphQLField,
    IssueGraphQLField,
    LabelGraphQLField,
    LicenseGraphQLField,
    OrganizationGraphQLField,
    PageResolutionGraphQLField,
    PluginGraphQLField,
    ProjectGraphQLField,
    ProjectUserGraphQLField,
    ProjectWorkflowSettingsGraphQLField,
    ProjectWorkflowStepGraphQLField,
    ResolutionGraphQLField,
    StepGroupGraphQLField,
    TagGraphQLField,
    UserGraphQLField,
)


class AssetFields(GraphQLField):
    id = GraphQLLeafField("id", AssetGraphQLField)
    consensus_mark = GraphQLLeafField("consensusMark", AssetGraphQLField)
    content = GraphQLLeafField("content", AssetGraphQLField)
    created_at = GraphQLLeafField("createdAt", AssetGraphQLField)

    @classmethod
    def current_step(cls) -> "AssetWorkflowStepFields":
        return AssetWorkflowStepFields("currentStep")

    duration = GraphQLLeafField("duration", AssetGraphQLField)
    external_id = GraphQLLeafField("externalId", AssetGraphQLField)
    honeypot_mark = GraphQLLeafField("honeypotMark", AssetGraphQLField)
    inference_mark = GraphQLLeafField("inferenceMark", AssetGraphQLField)
    is_honeypot = GraphQLLeafField("isHoneypot", AssetGraphQLField)
    is_used_for_consensus = GraphQLLeafField("isUsedForConsensus", AssetGraphQLField)
    is_to_review = GraphQLLeafField("isToReview", AssetGraphQLField)
    json_content = GraphQLLeafField("jsonContent", AssetGraphQLField)
    json_metadata = GraphQLLeafField("jsonMetadata", AssetGraphQLField)

    @classmethod
    def latest_label(cls) -> "LabelFields":
        return LabelFields("latestLabel")

    @classmethod
    def latest_labels(cls) -> "LabelFields":
        return LabelFields("latestLabels")

    ocr_metadata = GraphQLLeafField("ocrMetadata", AssetGraphQLField)

    @classmethod
    def page_resolutions(cls) -> "PageResolutionFields":
        return PageResolutionFields("pageResolutions")

    priority = GraphQLLeafField("priority", AssetGraphQLField)
    project_id = GraphQLLeafField("projectId", AssetGraphQLField)

    @classmethod
    def resolution(cls) -> "ResolutionFields":
        return ResolutionFields("resolution")

    skipped = GraphQLLeafField("skipped", AssetGraphQLField)
    status = GraphQLLeafField("status", AssetGraphQLField)

    @classmethod
    def to_be_labeled_by(cls) -> "ProjectUserFields":
        return ProjectUserFields("toBeLabeledBy")

    updated_at = GraphQLLeafField("updatedAt", AssetGraphQLField)

    @classmethod
    def labels(cls) -> "LabelFields":
        return LabelFields("labels")

    def fields(
        self,
        *subfields: Union[
            AssetGraphQLField,
            "AssetWorkflowStepFields",
            "LabelFields",
            "PageResolutionFields",
            "ProjectUserFields",
            "ResolutionFields",
        ],
    ) -> "AssetFields":
        """Subfields should come from the AssetFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "AssetFields":
        self._alias = alias
        return self


class AssetActionOutputFields(GraphQLField):
    @classmethod
    def succeeded(cls) -> "AssetRefFields":
        return AssetRefFields("succeeded")

    @classmethod
    def declined(cls) -> "AssetRefFields":
        return AssetRefFields("declined")

    @classmethod
    def failed(cls) -> "AssetFailureFields":
        return AssetFailureFields("failed")

    def fields(
        self,
        *subfields: Union[
            AssetActionOutputGraphQLField, "AssetFailureFields", "AssetRefFields"
        ],
    ) -> "AssetActionOutputFields":
        """Subfields should come from the AssetActionOutputFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "AssetActionOutputFields":
        self._alias = alias
        return self


class AssetFailureFields(GraphQLField):
    asset_id = GraphQLLeafField("assetId", AssetFailureGraphQLField)
    external_id = GraphQLLeafField("externalId", AssetFailureGraphQLField)
    details = GraphQLLeafField("details", AssetFailureGraphQLField)

    def fields(self, *subfields: AssetFailureGraphQLField) -> "AssetFailureFields":
        """Subfields should come from the AssetFailureFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "AssetFailureFields":
        self._alias = alias
        return self


class AssetRefFields(GraphQLField):
    asset_id = GraphQLLeafField("assetId", AssetRefGraphQLField)
    external_id = GraphQLLeafField("externalId", AssetRefGraphQLField)

    def fields(self, *subfields: AssetRefGraphQLField) -> "AssetRefFields":
        """Subfields should come from the AssetRefFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "AssetRefFields":
        self._alias = alias
        return self


class AssetWorkflowStepFields(GraphQLField):
    id = GraphQLLeafField("id", AssetWorkflowStepGraphQLField)
    name = GraphQLLeafField("name", AssetWorkflowStepGraphQLField)
    order = GraphQLLeafField("order", AssetWorkflowStepGraphQLField)
    skip_reason = GraphQLLeafField("skipReason", AssetWorkflowStepGraphQLField)
    status = GraphQLLeafField("status", AssetWorkflowStepGraphQLField)
    step_id = GraphQLLeafField("stepId", AssetWorkflowStepGraphQLField)
    step_group_id = GraphQLLeafField("stepGroupId", AssetWorkflowStepGraphQLField)
    step_group_name = GraphQLLeafField("stepGroupName", AssetWorkflowStepGraphQLField)
    type_ = GraphQLLeafField("type", AssetWorkflowStepGraphQLField)
    updated_at = GraphQLLeafField("updatedAt", AssetWorkflowStepGraphQLField)

    def fields(
        self, *subfields: AssetWorkflowStepGraphQLField
    ) -> "AssetWorkflowStepFields":
        """Subfields should come from the AssetWorkflowStepFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "AssetWorkflowStepFields":
        self._alias = alias
        return self


class CommentFields(GraphQLField):
    id = GraphQLLeafField("id", CommentGraphQLField)

    @classmethod
    def author_user(cls) -> "UserFields":
        return UserFields("authorUser")

    author_id_user = GraphQLLeafField("authorIdUser", CommentGraphQLField)
    created_at = GraphQLLeafField("createdAt", CommentGraphQLField)
    issue_id = GraphQLLeafField("issueId", CommentGraphQLField)
    text = GraphQLLeafField("text", CommentGraphQLField)
    updated_at = GraphQLLeafField("updatedAt", CommentGraphQLField)

    def fields(
        self, *subfields: Union[CommentGraphQLField, "UserFields"]
    ) -> "CommentFields":
        """Subfields should come from the CommentFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "CommentFields":
        self._alias = alias
        return self


class DataConnectionFields(GraphQLField):
    @classmethod
    def data_differences_summary(cls) -> "DataDifferencesSummaryFields":
        return DataDifferencesSummaryFields("dataDifferencesSummary")

    id = GraphQLLeafField("id", DataConnectionGraphQLField)
    is_checking = GraphQLLeafField("isChecking", DataConnectionGraphQLField)
    is_applying_data_differences = GraphQLLeafField(
        "isApplyingDataDifferences", DataConnectionGraphQLField
    )
    last_check = GraphQLLeafField("lastCheck", DataConnectionGraphQLField)
    number_of_assets = GraphQLLeafField("numberOfAssets", DataConnectionGraphQLField)
    project_id = GraphQLLeafField("projectId", DataConnectionGraphQLField)
    selected_folders = GraphQLLeafField("selectedFolders", DataConnectionGraphQLField)

    @classmethod
    def data_integration(cls) -> "DataIntegrationFields":
        return DataIntegrationFields("dataIntegration")

    data_integration_id = GraphQLLeafField(
        "dataIntegrationId", DataConnectionGraphQLField
    )
    include = GraphQLLeafField("include", DataConnectionGraphQLField)
    exclude = GraphQLLeafField("exclude", DataConnectionGraphQLField)
    prefix = GraphQLLeafField("prefix", DataConnectionGraphQLField)

    def fields(
        self,
        *subfields: Union[
            DataConnectionGraphQLField,
            "DataDifferencesSummaryFields",
            "DataIntegrationFields",
        ],
    ) -> "DataConnectionFields":
        """Subfields should come from the DataConnectionFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "DataConnectionFields":
        self._alias = alias
        return self


class DataDifferencesSummaryFields(GraphQLField):
    added = GraphQLLeafField("added", DataDifferencesSummaryGraphQLField)
    removed = GraphQLLeafField("removed", DataDifferencesSummaryGraphQLField)
    total = GraphQLLeafField("total", DataDifferencesSummaryGraphQLField)
    warnings = GraphQLLeafField("warnings", DataDifferencesSummaryGraphQLField)
    error = GraphQLLeafField("error", DataDifferencesSummaryGraphQLField)

    def fields(
        self, *subfields: DataDifferencesSummaryGraphQLField
    ) -> "DataDifferencesSummaryFields":
        """Subfields should come from the DataDifferencesSummaryFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "DataDifferencesSummaryFields":
        self._alias = alias
        return self


class DataIntegrationFields(GraphQLField):
    id = GraphQLLeafField("id", DataIntegrationGraphQLField)
    allowed_paths = GraphQLLeafField("allowedPaths", DataIntegrationGraphQLField)
    allowed_projects = GraphQLLeafField("allowedProjects", DataIntegrationGraphQLField)
    aws_access_point_arn = GraphQLLeafField(
        "awsAccessPointARN", DataIntegrationGraphQLField
    )
    aws_role_arn = GraphQLLeafField("awsRoleARN", DataIntegrationGraphQLField)
    aws_role_external_id = GraphQLLeafField(
        "awsRoleExternalId", DataIntegrationGraphQLField
    )
    azure_connection_url = GraphQLLeafField(
        "azureConnectionURL", DataIntegrationGraphQLField
    )
    azure_is_using_service_credentials = GraphQLLeafField(
        "azureIsUsingServiceCredentials", DataIntegrationGraphQLField
    )
    azure_tenant_id = GraphQLLeafField("azureTenantId", DataIntegrationGraphQLField)
    created_at = GraphQLLeafField("createdAt", DataIntegrationGraphQLField)
    gcp_bucket_name = GraphQLLeafField("gcpBucketName", DataIntegrationGraphQLField)
    include_root_files = GraphQLLeafField(
        "includeRootFiles", DataIntegrationGraphQLField
    )
    internal_processing_authorized = GraphQLLeafField(
        "internalProcessingAuthorized", DataIntegrationGraphQLField
    )
    last_check = GraphQLLeafField("lastCheck", DataIntegrationGraphQLField)
    name = GraphQLLeafField("name", DataIntegrationGraphQLField)
    organization_id = GraphQLLeafField("organizationId", DataIntegrationGraphQLField)
    platform = GraphQLLeafField("platform", DataIntegrationGraphQLField)
    status = GraphQLLeafField("status", DataIntegrationGraphQLField)
    updated_at = GraphQLLeafField("updatedAt", DataIntegrationGraphQLField)
    s3_bucket_name = GraphQLLeafField("s3BucketName", DataIntegrationGraphQLField)
    s3_endpoint = GraphQLLeafField("s3Endpoint", DataIntegrationGraphQLField)
    s3_region = GraphQLLeafField("s3Region", DataIntegrationGraphQLField)

    def fields(
        self, *subfields: DataIntegrationGraphQLField
    ) -> "DataIntegrationFields":
        """Subfields should come from the DataIntegrationFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "DataIntegrationFields":
        self._alias = alias
        return self


class IssueFields(GraphQLField):
    id = GraphQLLeafField("id", IssueGraphQLField)

    @classmethod
    def asset(cls) -> "AssetFields":
        return AssetFields("asset")

    asset_id = GraphQLLeafField("assetId", IssueGraphQLField)

    @classmethod
    def assignee_user(cls) -> "UserFields":
        return UserFields("assigneeUser")

    assignee_id_user = GraphQLLeafField("assigneeIdUser", IssueGraphQLField)

    @classmethod
    def author_user(cls) -> "UserFields":
        return UserFields("authorUser")

    author_id_user = GraphQLLeafField("authorIdUser", IssueGraphQLField)

    @classmethod
    def comments(cls) -> "CommentFields":
        return CommentFields("comments")

    created_at = GraphQLLeafField("createdAt", IssueGraphQLField)
    label_id = GraphQLLeafField("labelId", IssueGraphQLField)
    object_mid = GraphQLLeafField("objectMid", IssueGraphQLField)
    project_id = GraphQLLeafField("projectId", IssueGraphQLField)
    status = GraphQLLeafField("status", IssueGraphQLField)

    @classmethod
    def step(cls) -> "ProjectWorkflowStepFields":
        return ProjectWorkflowStepFields("step")

    step_id = GraphQLLeafField("stepId", IssueGraphQLField)
    type_ = GraphQLLeafField("type", IssueGraphQLField)
    updated_at = GraphQLLeafField("updatedAt", IssueGraphQLField)

    def fields(
        self,
        *subfields: Union[
            IssueGraphQLField,
            "AssetFields",
            "CommentFields",
            "ProjectWorkflowStepFields",
            "UserFields",
        ],
    ) -> "IssueFields":
        """Subfields should come from the IssueFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "IssueFields":
        self._alias = alias
        return self


class LabelFields(GraphQLField):
    id = GraphQLLeafField("id", LabelGraphQLField)
    asset_id = GraphQLLeafField("assetId", LabelGraphQLField)

    @classmethod
    def author(cls) -> "UserFields":
        return UserFields("author")

    author_id = GraphQLLeafField("authorId", LabelGraphQLField)
    created_at = GraphQLLeafField("createdAt", LabelGraphQLField)
    honeypot_mark = GraphQLLeafField("honeypotMark", LabelGraphQLField)
    inference_mark = GraphQLLeafField("inferenceMark", LabelGraphQLField)
    is_honeypot = GraphQLLeafField("isHoneypot", LabelGraphQLField)
    is_latest_label_for_user = GraphQLLeafField(
        "isLatestLabelForUser", LabelGraphQLField
    )
    is_latest_default_label_for_user = GraphQLLeafField(
        "isLatestDefaultLabelForUser", LabelGraphQLField
    )
    is_latest_review_label_for_user = GraphQLLeafField(
        "isLatestReviewLabelForUser", LabelGraphQLField
    )
    is_latest_prediction_label_for_user = GraphQLLeafField(
        "isLatestPredictionLabelForUser", LabelGraphQLField
    )
    is_sent_back_to_queue = GraphQLLeafField("isSentBackToQueue", LabelGraphQLField)
    json_response_url = GraphQLLeafField("jsonResponseUrl", LabelGraphQLField)
    json_response = GraphQLLeafField("jsonResponse", LabelGraphQLField)
    label_type = GraphQLLeafField("labelType", LabelGraphQLField)
    model_name = GraphQLLeafField("modelName", LabelGraphQLField)
    number_of_annotations = GraphQLLeafField("numberOfAnnotations", LabelGraphQLField)
    project_id = GraphQLLeafField("projectId", LabelGraphQLField)
    review_score = GraphQLLeafField("reviewScore", LabelGraphQLField)
    seconds_to_label = GraphQLLeafField("secondsToLabel", LabelGraphQLField)
    total_seconds_to_label = GraphQLLeafField("totalSecondsToLabel", LabelGraphQLField)
    version = GraphQLLeafField("version", LabelGraphQLField)

    def fields(
        self, *subfields: Union[LabelGraphQLField, "UserFields"]
    ) -> "LabelFields":
        """Subfields should come from the LabelFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "LabelFields":
        self._alias = alias
        return self


class LicenseFields(GraphQLField):
    allow_overage = GraphQLLeafField("allowOverage", LicenseGraphQLField)
    can_use_plugins = GraphQLLeafField("canUsePlugins", LicenseGraphQLField)
    contracted_labeling_hours = GraphQLLeafField(
        "contractedLabelingHours", LicenseGraphQLField
    )
    counting_mode = GraphQLLeafField("countingMode", LicenseGraphQLField)
    enable_smart_tools = GraphQLLeafField("enableSmartTools", LicenseGraphQLField)
    expiry_date = GraphQLLeafField("expiryDate", LicenseGraphQLField)
    input_type = GraphQLLeafField("inputType", LicenseGraphQLField)
    max_number_of_annotations = GraphQLLeafField(
        "maxNumberOfAnnotations", LicenseGraphQLField
    )
    max_number_of_assets = GraphQLLeafField("maxNumberOfAssets", LicenseGraphQLField)
    max_number_of_labeled_assets = GraphQLLeafField(
        "maxNumberOfLabeledAssets", LicenseGraphQLField
    )
    max_number_of_project_users = GraphQLLeafField(
        "maxNumberOfProjectUsers", LicenseGraphQLField
    )
    seats = GraphQLLeafField("seats", LicenseGraphQLField)
    start_date = GraphQLLeafField("startDate", LicenseGraphQLField)
    type_ = GraphQLLeafField("type", LicenseGraphQLField)
    upload_cloud_data = GraphQLLeafField("uploadCloudData", LicenseGraphQLField)
    upload_local_data = GraphQLLeafField("uploadLocalData", LicenseGraphQLField)

    def fields(self, *subfields: LicenseGraphQLField) -> "LicenseFields":
        """Subfields should come from the LicenseFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "LicenseFields":
        self._alias = alias
        return self


class OrganizationFields(GraphQLField):
    id = GraphQLLeafField("id", OrganizationGraphQLField)
    active_users_count = GraphQLLeafField("activeUsersCount", OrganizationGraphQLField)

    @classmethod
    def license(cls) -> "LicenseFields":
        return LicenseFields("license")

    name = GraphQLLeafField("name", OrganizationGraphQLField)
    created_at = GraphQLLeafField("createdAt", OrganizationGraphQLField)

    @classmethod
    def users(cls) -> "UserFields":
        return UserFields("users")

    def fields(
        self, *subfields: Union[OrganizationGraphQLField, "LicenseFields", "UserFields"]
    ) -> "OrganizationFields":
        """Subfields should come from the OrganizationFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "OrganizationFields":
        self._alias = alias
        return self


class PageResolutionFields(GraphQLField):
    page_number = GraphQLLeafField("pageNumber", PageResolutionGraphQLField)
    height = GraphQLLeafField("height", PageResolutionGraphQLField)
    width = GraphQLLeafField("width", PageResolutionGraphQLField)
    rotation = GraphQLLeafField("rotation", PageResolutionGraphQLField)

    def fields(self, *subfields: PageResolutionGraphQLField) -> "PageResolutionFields":
        """Subfields should come from the PageResolutionFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "PageResolutionFields":
        self._alias = alias
        return self


class PluginFields(GraphQLField):
    id = GraphQLLeafField("id", PluginGraphQLField)
    created_at = GraphQLLeafField("createdAt", PluginGraphQLField)
    handler_types = GraphQLLeafField("handlerTypes", PluginGraphQLField)
    event_matcher = GraphQLLeafField("eventMatcher", PluginGraphQLField)
    name = GraphQLLeafField("name", PluginGraphQLField)
    organization_id = GraphQLLeafField("organizationId", PluginGraphQLField)
    project_ids = GraphQLLeafField("projectIds", PluginGraphQLField)
    updated_at = GraphQLLeafField("updatedAt", PluginGraphQLField)

    def fields(self, *subfields: PluginGraphQLField) -> "PluginFields":
        """Subfields should come from the PluginFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "PluginFields":
        self._alias = alias
        return self


class ProjectFields(GraphQLField):
    enforce_step_separation = GraphQLLeafField(
        "enforceStepSeparation", ProjectGraphQLField
    )

    @classmethod
    def steps(cls) -> "ProjectWorkflowStepFields":
        return ProjectWorkflowStepFields("steps")

    @classmethod
    def step_groups(cls) -> "StepGroupFields":
        return StepGroupFields("stepGroups")

    @classmethod
    def roles(cls) -> "ProjectUserFields":
        return ProjectUserFields("roles")

    starred = GraphQLLeafField("starred", ProjectGraphQLField)
    id = GraphQLLeafField("id", ProjectGraphQLField)

    @classmethod
    def author(cls) -> "UserFields":
        return UserFields("author")

    can_navigate_between_assets = GraphQLLeafField(
        "canNavigateBetweenAssets", ProjectGraphQLField
    )
    can_skip_asset = GraphQLLeafField("canSkipAsset", ProjectGraphQLField)
    compliance_tags = GraphQLLeafField("complianceTags", ProjectGraphQLField)
    consensus_mark = GraphQLLeafField("consensusMark", ProjectGraphQLField)
    consensus_tot_coverage = GraphQLLeafField(
        "consensusTotCoverage", ProjectGraphQLField
    )
    created_at = GraphQLLeafField("createdAt", ProjectGraphQLField)
    description = GraphQLLeafField("description", ProjectGraphQLField)
    geospatial_settings = GraphQLLeafField("geospatialSettings", ProjectGraphQLField)
    honeypot_mark = GraphQLLeafField("honeypotMark", ProjectGraphQLField)
    input_type = GraphQLLeafField("inputType", ProjectGraphQLField)
    instructions = GraphQLLeafField("instructions", ProjectGraphQLField)
    is_anonymized = GraphQLLeafField("isAnonymized", ProjectGraphQLField)
    json_interface = GraphQLLeafField("jsonInterface", ProjectGraphQLField)
    metadata_properties = GraphQLLeafField("metadataProperties", ProjectGraphQLField)
    min_consensus_size = GraphQLLeafField("minConsensusSize", ProjectGraphQLField)
    number_of_assets = GraphQLLeafField("numberOfAssets", ProjectGraphQLField)
    number_of_skipped_assets = GraphQLLeafField(
        "numberOfSkippedAssets", ProjectGraphQLField
    )
    number_of_open_issues = GraphQLLeafField("numberOfOpenIssues", ProjectGraphQLField)
    number_of_open_questions = GraphQLLeafField(
        "numberOfOpenQuestions", ProjectGraphQLField
    )
    number_of_remaining_assets = GraphQLLeafField(
        "numberOfRemainingAssets", ProjectGraphQLField
    )
    number_of_solved_issues = GraphQLLeafField(
        "numberOfSolvedIssues", ProjectGraphQLField
    )
    number_of_solved_questions = GraphQLLeafField(
        "numberOfSolvedQuestions", ProjectGraphQLField
    )
    number_of_reviewed_assets = GraphQLLeafField(
        "numberOfReviewedAssets", ProjectGraphQLField
    )
    review_coverage = GraphQLLeafField("reviewCoverage", ProjectGraphQLField)
    should_auto_assign = GraphQLLeafField("shouldAutoAssign", ProjectGraphQLField)
    title = GraphQLLeafField("title", ProjectGraphQLField)
    updated_at = GraphQLLeafField("updatedAt", ProjectGraphQLField)
    archived_at = GraphQLLeafField("archivedAt", ProjectGraphQLField)
    use_honey_pot = GraphQLLeafField("useHoneyPot", ProjectGraphQLField)
    workflow_version = GraphQLLeafField("workflowVersion", ProjectGraphQLField)

    def fields(
        self,
        *subfields: Union[
            ProjectGraphQLField,
            "ProjectUserFields",
            "ProjectWorkflowStepFields",
            "StepGroupFields",
            "UserFields",
        ],
    ) -> "ProjectFields":
        """Subfields should come from the ProjectFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "ProjectFields":
        self._alias = alias
        return self


class ProjectUserFields(GraphQLField):
    id = GraphQLLeafField("id", ProjectUserGraphQLField)
    activated = GraphQLLeafField("activated", ProjectUserGraphQLField)
    status = GraphQLLeafField("status", ProjectUserGraphQLField)
    role = GraphQLLeafField("role", ProjectUserGraphQLField)
    starred = GraphQLLeafField("starred", ProjectUserGraphQLField)

    @classmethod
    def user(cls) -> "UserFields":
        return UserFields("user")

    def fields(
        self, *subfields: Union[ProjectUserGraphQLField, "UserFields"]
    ) -> "ProjectUserFields":
        """Subfields should come from the ProjectUserFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "ProjectUserFields":
        self._alias = alias
        return self


class ProjectWorkflowSettingsFields(GraphQLField):
    enforce_step_separation = GraphQLLeafField(
        "enforceStepSeparation", ProjectWorkflowSettingsGraphQLField
    )

    @classmethod
    def steps(cls) -> "ProjectWorkflowStepFields":
        return ProjectWorkflowStepFields("steps")

    def fields(
        self,
        *subfields: Union[
            ProjectWorkflowSettingsGraphQLField, "ProjectWorkflowStepFields"
        ],
    ) -> "ProjectWorkflowSettingsFields":
        """Subfields should come from the ProjectWorkflowSettingsFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "ProjectWorkflowSettingsFields":
        self._alias = alias
        return self


class ProjectWorkflowStepFields(GraphQLField):
    id = GraphQLLeafField("id", ProjectWorkflowStepGraphQLField)
    step_group_id = GraphQLLeafField("stepGroupId", ProjectWorkflowStepGraphQLField)
    type_ = GraphQLLeafField("type", ProjectWorkflowStepGraphQLField)
    name = GraphQLLeafField("name", ProjectWorkflowStepGraphQLField)
    send_back_step_id = GraphQLLeafField(
        "sendBackStepId", ProjectWorkflowStepGraphQLField
    )
    step_coverage = GraphQLLeafField("stepCoverage", ProjectWorkflowStepGraphQLField)
    number_of_expected_labels_for_consensus = GraphQLLeafField(
        "numberOfExpectedLabelsForConsensus", ProjectWorkflowStepGraphQLField
    )
    consensus_coverage = GraphQLLeafField(
        "consensusCoverage", ProjectWorkflowStepGraphQLField
    )
    order = GraphQLLeafField("order", ProjectWorkflowStepGraphQLField)

    @classmethod
    def assignees(cls) -> "UserFields":
        return UserFields("assignees")

    created_at = GraphQLLeafField("createdAt", ProjectWorkflowStepGraphQLField)
    updated_at = GraphQLLeafField("updatedAt", ProjectWorkflowStepGraphQLField)
    use_honeypot = GraphQLLeafField("useHoneypot", ProjectWorkflowStepGraphQLField)

    def fields(
        self, *subfields: Union[ProjectWorkflowStepGraphQLField, "UserFields"]
    ) -> "ProjectWorkflowStepFields":
        """Subfields should come from the ProjectWorkflowStepFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "ProjectWorkflowStepFields":
        self._alias = alias
        return self


class ResolutionFields(GraphQLField):
    height = GraphQLLeafField("height", ResolutionGraphQLField)
    width = GraphQLLeafField("width", ResolutionGraphQLField)

    def fields(self, *subfields: ResolutionGraphQLField) -> "ResolutionFields":
        """Subfields should come from the ResolutionFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "ResolutionFields":
        self._alias = alias
        return self


class StepGroupFields(GraphQLField):
    id = GraphQLLeafField("id", StepGroupGraphQLField)
    name = GraphQLLeafField("name", StepGroupGraphQLField)
    order = GraphQLLeafField("order", StepGroupGraphQLField)
    allowed_job_names = GraphQLLeafField("allowedJobNames", StepGroupGraphQLField)

    @classmethod
    def steps(cls) -> "ProjectWorkflowStepFields":
        return ProjectWorkflowStepFields("steps")

    def fields(
        self, *subfields: Union[StepGroupGraphQLField, "ProjectWorkflowStepFields"]
    ) -> "StepGroupFields":
        """Subfields should come from the StepGroupFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "StepGroupFields":
        self._alias = alias
        return self


class TagFields(GraphQLField):
    id = GraphQLLeafField("id", TagGraphQLField)
    organization_id = GraphQLLeafField("organizationId", TagGraphQLField)
    color = GraphQLLeafField("color", TagGraphQLField)
    label = GraphQLLeafField("label", TagGraphQLField)
    checked_for_projects = GraphQLLeafField("checkedForProjects", TagGraphQLField)

    def fields(self, *subfields: TagGraphQLField) -> "TagFields":
        """Subfields should come from the TagFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "TagFields":
        self._alias = alias
        return self


class UserFields(GraphQLField):
    id = GraphQLLeafField("id", UserGraphQLField)
    activated = GraphQLLeafField("activated", UserGraphQLField)
    created_at = GraphQLLeafField("createdAt", UserGraphQLField)
    email = GraphQLLeafField("email", UserGraphQLField)
    firstname = GraphQLLeafField("firstname", UserGraphQLField)
    is_service_account = GraphQLLeafField("isServiceAccount", UserGraphQLField)
    lastname = GraphQLLeafField("lastname", UserGraphQLField)
    last_sign_in = GraphQLLeafField("lastSignIn", UserGraphQLField)
    organization_id = GraphQLLeafField("organizationId", UserGraphQLField)
    organization_role = GraphQLLeafField("organizationRole", UserGraphQLField)
    status = GraphQLLeafField("status", UserGraphQLField)
    updated_at = GraphQLLeafField("updatedAt", UserGraphQLField)

    def fields(self, *subfields: UserGraphQLField) -> "UserFields":
        """Subfields should come from the UserFields class"""
        self._subfields.extend(subfields)
        return self

    def alias(self, alias: str) -> "UserFields":
        self._alias = alias
        return self


AssetSelector = Union[
    AssetGraphQLField,
    AssetWorkflowStepFields,
    LabelFields,
    PageResolutionFields,
    ProjectUserFields,
    ResolutionFields,
]
AssetActionOutputSelector = Union[
    AssetActionOutputGraphQLField, AssetFailureFields, AssetRefFields
]
AssetFailureSelector = AssetFailureGraphQLField
AssetRefSelector = AssetRefGraphQLField
AssetWorkflowStepSelector = AssetWorkflowStepGraphQLField
CommentSelector = Union[CommentGraphQLField, UserFields]
DataConnectionSelector = Union[
    DataConnectionGraphQLField, DataDifferencesSummaryFields, DataIntegrationFields
]
DataDifferencesSummarySelector = DataDifferencesSummaryGraphQLField
DataIntegrationSelector = DataIntegrationGraphQLField
IssueSelector = Union[
    IssueGraphQLField, AssetFields, CommentFields, ProjectWorkflowStepFields, UserFields
]
LabelSelector = Union[LabelGraphQLField, UserFields]
LicenseSelector = LicenseGraphQLField
OrganizationSelector = Union[OrganizationGraphQLField, LicenseFields, UserFields]
PageResolutionSelector = PageResolutionGraphQLField
PluginSelector = PluginGraphQLField
ProjectSelector = Union[
    ProjectGraphQLField,
    ProjectUserFields,
    ProjectWorkflowStepFields,
    StepGroupFields,
    UserFields,
]
ProjectUserSelector = Union[ProjectUserGraphQLField, UserFields]
ProjectWorkflowSettingsSelector = Union[
    ProjectWorkflowSettingsGraphQLField, ProjectWorkflowStepFields
]
ProjectWorkflowStepSelector = Union[ProjectWorkflowStepGraphQLField, UserFields]
ResolutionSelector = ResolutionGraphQLField
StepGroupSelector = Union[StepGroupGraphQLField, ProjectWorkflowStepFields]
TagSelector = TagGraphQLField
UserSelector = UserGraphQLField

__all__ = [
    "AssetActionOutputFields",
    "AssetActionOutputSelector",
    "AssetFailureFields",
    "AssetFailureSelector",
    "AssetFields",
    "AssetRefFields",
    "AssetRefSelector",
    "AssetSelector",
    "AssetWorkflowStepFields",
    "AssetWorkflowStepSelector",
    "CommentFields",
    "CommentSelector",
    "DataConnectionFields",
    "DataConnectionSelector",
    "DataDifferencesSummaryFields",
    "DataDifferencesSummarySelector",
    "DataIntegrationFields",
    "DataIntegrationSelector",
    "IssueFields",
    "IssueSelector",
    "LabelFields",
    "LabelSelector",
    "LicenseFields",
    "LicenseSelector",
    "OrganizationFields",
    "OrganizationSelector",
    "PageResolutionFields",
    "PageResolutionSelector",
    "PluginFields",
    "PluginSelector",
    "ProjectFields",
    "ProjectSelector",
    "ProjectUserFields",
    "ProjectUserSelector",
    "ProjectWorkflowSettingsFields",
    "ProjectWorkflowSettingsSelector",
    "ProjectWorkflowStepFields",
    "ProjectWorkflowStepSelector",
    "ResolutionFields",
    "ResolutionSelector",
    "StepGroupFields",
    "StepGroupSelector",
    "TagFields",
    "TagSelector",
    "UserFields",
    "UserSelector",
]
