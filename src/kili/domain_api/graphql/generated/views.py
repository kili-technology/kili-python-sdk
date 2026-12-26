from kili.domain_api.graphql.views import View

from .fragments import (
    Asset,
    AssetActionOutput,
    AssetFailure,
    AssetRef,
    AssetWorkflowStep,
    Comment,
    DataConnection,
    DataDifferencesSummary,
    DataIntegration,
    Issue,
    Label,
    License,
    Organization,
    PageResolution,
    Plugin,
    Project,
    ProjectUser,
    ProjectWorkflowSettings,
    ProjectWorkflowStep,
    Resolution,
    StepGroup,
    Tag,
    User,
)


class AssetView(View):
    """Base of the views of Asset: subclass it, and list the fields to fetch."""

    __entity__ = Asset


class AssetActionOutputView(View):
    """Base of the views of AssetActionOutput: subclass it, and list the fields to fetch."""

    __entity__ = AssetActionOutput


class AssetFailureView(View):
    """Base of the views of AssetFailure: subclass it, and list the fields to fetch."""

    __entity__ = AssetFailure


class AssetRefView(View):
    """Base of the views of AssetRef: subclass it, and list the fields to fetch."""

    __entity__ = AssetRef


class AssetWorkflowStepView(View):
    """Base of the views of AssetWorkflowStep: subclass it, and list the fields to fetch."""

    __entity__ = AssetWorkflowStep


class CommentView(View):
    """Base of the views of Comment: subclass it, and list the fields to fetch."""

    __entity__ = Comment


class DataConnectionView(View):
    """Base of the views of DataConnection: subclass it, and list the fields to fetch."""

    __entity__ = DataConnection


class DataDifferencesSummaryView(View):
    """Base of the views of DataDifferencesSummary: subclass it, and list the fields to fetch."""

    __entity__ = DataDifferencesSummary


class DataIntegrationView(View):
    """Base of the views of DataIntegration: subclass it, and list the fields to fetch."""

    __entity__ = DataIntegration


class IssueView(View):
    """Base of the views of Issue: subclass it, and list the fields to fetch."""

    __entity__ = Issue


class LabelView(View):
    """Base of the views of Label: subclass it, and list the fields to fetch."""

    __entity__ = Label


class LicenseView(View):
    """Base of the views of License: subclass it, and list the fields to fetch."""

    __entity__ = License


class OrganizationView(View):
    """Base of the views of Organization: subclass it, and list the fields to fetch."""

    __entity__ = Organization


class PageResolutionView(View):
    """Base of the views of PageResolution: subclass it, and list the fields to fetch."""

    __entity__ = PageResolution


class PluginView(View):
    """Base of the views of Plugin: subclass it, and list the fields to fetch."""

    __entity__ = Plugin


class ProjectView(View):
    """Base of the views of Project: subclass it, and list the fields to fetch."""

    __entity__ = Project


class ProjectUserView(View):
    """Base of the views of ProjectUser: subclass it, and list the fields to fetch."""

    __entity__ = ProjectUser


class ProjectWorkflowSettingsView(View):
    """Base of the views of ProjectWorkflowSettings: subclass it, and list the fields to fetch."""

    __entity__ = ProjectWorkflowSettings


class ProjectWorkflowStepView(View):
    """Base of the views of ProjectWorkflowStep: subclass it, and list the fields to fetch."""

    __entity__ = ProjectWorkflowStep


class ResolutionView(View):
    """Base of the views of Resolution: subclass it, and list the fields to fetch."""

    __entity__ = Resolution


class StepGroupView(View):
    """Base of the views of StepGroup: subclass it, and list the fields to fetch."""

    __entity__ = StepGroup


class TagView(View):
    """Base of the views of Tag: subclass it, and list the fields to fetch."""

    __entity__ = Tag


class UserView(View):
    """Base of the views of User: subclass it, and list the fields to fetch."""

    __entity__ = User


__all__ = [
    "AssetActionOutputView",
    "AssetFailureView",
    "AssetRefView",
    "AssetView",
    "AssetWorkflowStepView",
    "CommentView",
    "DataConnectionView",
    "DataDifferencesSummaryView",
    "DataIntegrationView",
    "IssueView",
    "LabelView",
    "LicenseView",
    "OrganizationView",
    "PageResolutionView",
    "PluginView",
    "ProjectUserView",
    "ProjectView",
    "ProjectWorkflowSettingsView",
    "ProjectWorkflowStepView",
    "ResolutionView",
    "StepGroupView",
    "TagView",
    "UserView",
]
