"""The workflow methods of the domain client send their own path, not a method client's name."""

from unittest.mock import MagicMock

import pytest

from kili.domain_api.project_workflow import WorkflowNamespace
from kili.presentation.client.project_workflow import ProjectWorkflowClientMethods
from kili.utils.logcontext import LogContext


class _RequestSent(Exception):
    """Stops a call at its first request, once the method name it carries is read."""


@pytest.fixture()
def gateway():
    return MagicMock()


@pytest.fixture()
def client(gateway):
    # A real method client, whose own log_call would rename the request if the domain called it.
    client = ProjectWorkflowClientMethods()
    client.kili_api_gateway = gateway
    return client


def _method_name_sent_by(gateway_method: MagicMock) -> list[str]:
    sent = []

    def send(*_, **__):
        sent.append(LogContext()["kili-client-method-name"])
        raise _RequestSent

    gateway_method.side_effect = send
    return sent


@pytest.mark.parametrize(
    ("method", "gateway_method", "kwargs"),
    [
        ("add_reviewers", "add_reviewers_to_step", {"step_name": "Review", "emails": ["a@b.c"]}),
        (
            "remove_reviewers",
            "remove_reviewers_from_step",
            {"step_name": "Review", "emails": ["a@b.c"]},
        ),
        ("add_labelers", "add_labelers_to_step", {"step_name": "Labeling", "emails": ["a@b.c"]}),
        (
            "remove_labelers",
            "remove_labelers_from_step",
            {"step_name": "Labeling", "emails": ["a@b.c"]},
        ),
        ("list", "get_steps", {}),
    ],
)
@pytest.mark.filterwarnings("ignore:kili.projects.workflow:DeprecationWarning")
def test_a_workflow_method_sends_its_own_path(client, gateway, method, gateway_method, kwargs):
    sent = _method_name_sent_by(getattr(gateway, gateway_method))

    with pytest.raises(_RequestSent):
        getattr(WorkflowNamespace(client, gateway), method)(project_id="project", **kwargs)

    assert sent == [f"projects.workflow.{method}"]


def test_copy_from_project_sends_its_own_path(client, gateway):
    sent = _method_name_sent_by(gateway.get_steps)

    with pytest.raises(_RequestSent):
        WorkflowNamespace(client, gateway).copy_from_project(
            destination_project_id="destination", source_project_id="source"
        )

    assert sent == ["projects.workflow.copy_from_project"]


@pytest.mark.filterwarnings("ignore:kili.projects.workflow:DeprecationWarning")
def test_an_assignee_method_still_requires_emails(client, gateway):
    with pytest.raises(ValueError, match="emails is required"):
        WorkflowNamespace(client, gateway).add_reviewers(project_id="project", step_name="Review")
