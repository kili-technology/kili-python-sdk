from .base_operation import GraphQLField


class AssetGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "AssetGraphQLField":
        self._alias = alias
        return self


class AssetActionOutputGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "AssetActionOutputGraphQLField":
        self._alias = alias
        return self


class AssetFailureGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "AssetFailureGraphQLField":
        self._alias = alias
        return self


class AssetRefGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "AssetRefGraphQLField":
        self._alias = alias
        return self


class AssetWorkflowStepGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "AssetWorkflowStepGraphQLField":
        self._alias = alias
        return self


class CommentGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "CommentGraphQLField":
        self._alias = alias
        return self


class DataConnectionGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "DataConnectionGraphQLField":
        self._alias = alias
        return self


class DataDifferencesSummaryGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "DataDifferencesSummaryGraphQLField":
        self._alias = alias
        return self


class DataIntegrationGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "DataIntegrationGraphQLField":
        self._alias = alias
        return self


class IssueGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "IssueGraphQLField":
        self._alias = alias
        return self


class LabelGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "LabelGraphQLField":
        self._alias = alias
        return self


class LicenseGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "LicenseGraphQLField":
        self._alias = alias
        return self


class OrganizationGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "OrganizationGraphQLField":
        self._alias = alias
        return self


class PageResolutionGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "PageResolutionGraphQLField":
        self._alias = alias
        return self


class PluginGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "PluginGraphQLField":
        self._alias = alias
        return self


class ProjectGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "ProjectGraphQLField":
        self._alias = alias
        return self


class ProjectUserGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "ProjectUserGraphQLField":
        self._alias = alias
        return self


class ProjectWorkflowSettingsGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "ProjectWorkflowSettingsGraphQLField":
        self._alias = alias
        return self


class ProjectWorkflowStepGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "ProjectWorkflowStepGraphQLField":
        self._alias = alias
        return self


class ResolutionGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "ResolutionGraphQLField":
        self._alias = alias
        return self


class StepGroupGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "StepGroupGraphQLField":
        self._alias = alias
        return self


class TagGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "TagGraphQLField":
        self._alias = alias
        return self


class UserGraphQLField(GraphQLField):
    def alias(self, alias: str) -> "UserGraphQLField":
        self._alias = alias
        return self
