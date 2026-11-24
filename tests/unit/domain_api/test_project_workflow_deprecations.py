"""The deprecated workflow methods and keys warn, and keep working."""

import warnings
from unittest.mock import MagicMock

import pytest
import pytest_mock

from kili.domain_api.project_workflow import (
    ASSIGNEE_DEPRECATIONS,
    WORKFLOW_LIST_DEPRECATION,
    WorkflowNamespace,
)
from kili.presentation.client.project_workflow import (
    DELETE_LAST_STEP_DEPRECATION,
    WORKFLOW_DEPRECATIONS,
    ProjectWorkflowClientMethods,
)
from kili.use_cases.project_workflow.steps import STEP_LIST_FIELDS
from kili.use_cases.project_workflow.workflow_update import STEP_COVERAGE_DEPRECATION
from tests.unit.domain_api.project_workflow_fakes import (
    MULTI_GROUP_PROJECT,
    FakeWorkflowServer,
    gateway_of,
)


def test_workflow_list_warns_and_answers_the_steps():
    gateway = MagicMock()
    gateway.get_steps.return_value = [{"id": "label", "name": "Labeling"}]

    with pytest.warns(DeprecationWarning) as records:
        steps = WorkflowNamespace(MagicMock(), gateway).list(project_id="project")

    assert [str(record.message) for record in records] == [WORKFLOW_LIST_DEPRECATION]
    assert steps == [{"id": "label", "name": "Labeling"}]
    gateway.get_steps.assert_called_once_with("project", STEP_LIST_FIELDS)


def test_delete_last_step_warns_and_deletes_the_last_step():
    kili = ProjectWorkflowClientMethods()
    kili.kili_api_gateway = MagicMock()
    kili.kili_api_gateway.get_steps.return_value = [
        {"id": "label", "name": "Labeling"},
        {"id": "review", "name": "Review"},
        {"id": "second-review", "name": "Second review"},
    ]
    kili.kili_api_gateway.delete_step.return_value = {"steps": [{"id": "label"}, {"id": "review"}]}

    with pytest.warns(DeprecationWarning) as records:
        result = kili.delete_last_step(project_id="project")

    assert [str(record.message) for record in records] == [DELETE_LAST_STEP_DEPRECATION]
    assert result == {"steps": [{"id": "label"}, {"id": "review"}]}
    deleted = kili.kili_api_gateway.delete_step.call_args.args[0]
    assert (deleted.project_id, deleted.step_id) == ("project", "second-review")


@pytest.mark.parametrize(
    ("method", "use_case", "kwargs"),
    [
        ("update_project_workflow", "update_project_workflow", {"project_id": "project"}),
        (
            "add_reviewers_to_step",
            "add_reviewers_to_step",
            {"project_id": "project", "step_name": "Review", "emails": ["a@acme.com"]},
        ),
        (
            "remove_reviewers_from_step",
            "remove_reviewers_from_step",
            {"project_id": "project", "step_name": "Review", "emails": ["a@acme.com"]},
        ),
        (
            "add_labelers_to_step",
            "add_labelers_to_step",
            {"project_id": "project", "step_name": "Labeling", "emails": ["a@acme.com"]},
        ),
        (
            "remove_labelers_from_step",
            "remove_labelers_from_step",
            {"project_id": "project", "step_name": "Labeling", "emails": ["a@acme.com"]},
        ),
        (
            "copy_workflow_from_project",
            "copy_workflow_from_project",
            {"destination_project_id": "destination", "source_project_id": "source"},
        ),
        (
            "add_review_step",
            "add_review_step",
            {"project_id": "project", "step_name": "Review", "assignees": []},
        ),
        (
            "update_labeling_step_properties",
            "update_labeling_step_properties",
            {"project_id": "project", "step_name": "Labeling", "use_honeypot": True},
        ),
        (
            "rename_step",
            "rename_step",
            {"project_id": "project", "step_name": "Review", "new_name": "Quality"},
        ),
        ("get_steps", "get_steps", {"project_id": "project"}),
        (
            "update_review_step_properties",
            "update_review_step_properties",
            {"project_id": "project", "step_name": "Review", "step_coverage": 50},
        ),
    ],
)
def test_a_method_client_workflow_method_the_domain_client_replaces_warns_and_works(
    mocker: pytest_mock.MockerFixture, method, use_case, kwargs
):
    use_cases = mocker.patch("kili.presentation.client.project_workflow.ProjectWorkflowUseCases")
    kili = ProjectWorkflowClientMethods()
    kili.kili_api_gateway = MagicMock()

    with pytest.warns(DeprecationWarning) as records:
        getattr(kili, method)(**kwargs)

    assert [str(record.message) for record in records] == [WORKFLOW_DEPRECATIONS[method]]
    getattr(use_cases.return_value, use_case).assert_called_once()


@pytest.mark.parametrize(
    ("method", "use_case"),
    [
        ("add_reviewers", "add_reviewers_to_step"),
        ("remove_reviewers", "remove_reviewers_from_step"),
        ("add_labelers", "add_labelers_to_step"),
        ("remove_labelers", "remove_labelers_from_step"),
    ],
)
def test_a_workflow_assignee_method_warns_and_works(
    mocker: pytest_mock.MockerFixture, method, use_case
):
    use_cases = mocker.patch("kili.domain_api.project_workflow.ProjectWorkflowUseCases")
    getattr(use_cases.return_value, use_case).return_value = ["a@acme.com"]

    with pytest.warns(DeprecationWarning) as records:
        changed = getattr(WorkflowNamespace(MagicMock(), MagicMock()), method)(
            project_id="project", step_name="Review", emails=["a@acme.com"]
        )

    assert [str(record.message) for record in records] == [ASSIGNEE_DEPRECATIONS[method]]
    assert changed == ["a@acme.com"]


def test_workflow_update_warns_of_a_step_coverage_in_update_steps_and_sends_it():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer={"steps": []})

    with pytest.warns(DeprecationWarning) as records:
        WorkflowNamespace(MagicMock(), gateway_of(server)).update(
            project_id="project", update_steps=[{"step": "review-2", "step_coverage": 5}]
        )

    assert [str(record.message) for record in records] == [STEP_COVERAGE_DEPRECATION]
    assert server.mutation[1]["steps"]["updates"] == [{"id": "review-2", "stepCoverage": 5}]


def test_workflow_update_without_step_coverage_does_not_warn():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer={"steps": []})

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        WorkflowNamespace(MagicMock(), gateway_of(server)).update(
            project_id="project", update_steps=[{"step": "review-2", "name": "Senior review"}]
        )

    assert server.mutation[1]["steps"]["updates"] == [{"id": "review-2", "name": "Senior review"}]
