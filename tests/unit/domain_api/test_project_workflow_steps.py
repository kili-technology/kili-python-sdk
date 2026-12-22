"""Tests for kili.projects.workflow.steps."""

from unittest.mock import MagicMock

import pytest

from kili.domain_api.project_workflow import WorkflowNamespace
from kili.utils.logcontext import LogContext
from tests.unit.domain_api.project_workflow_fakes import (
    MULTI_GROUP_PROJECT,
    MULTI_STEP_PROJECT,
    FakeWorkflowServer,
    assignees,
    gateway_of,
)

NEW_REVIEW = {
    "id": "review-new",
    "name": "Second review",
    "type": "REVIEW",
    "stepGroupId": "group-2",
    "assignees": assignees("reviewer"),
}


def steps_of(server: FakeWorkflowServer):
    return WorkflowNamespace(MagicMock(), gateway_of(server)).steps


def without_emails(step: dict) -> dict:
    """A step as a mutation answers it: the server loads no email of its assignees there."""
    return {**step, "assignees": [{"id": assignee["id"]} for assignee in step["assignees"]]}


def answer_with(*steps: dict) -> dict:
    return {"steps": [without_emails(step) for step in [*MULTI_GROUP_PROJECT["steps"], *steps]]}


def test_list_answers_the_steps():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    steps = steps_of(server).list(project_id="project")

    assert [step["id"] for step in steps] == ["label-1", "review-1", "label-2", "review-2"]
    assert "assignees{" in server.queries[0]


def test_list_answers_the_properties_of_a_step_by_default():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    steps_of(server).list(project_id="project")

    (query,) = server.queries
    for field in (
        "sendBackStepId",
        "useHoneypot",
        "consensusCoverage",
        "numberOfExpectedLabelsForConsensus",
    ):
        assert field in query
    assert "stepCoverage" not in query


def test_list_answers_the_fields_asked():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    steps_of(server).list(project_id="project", fields=["name", "sendBackStepId"])

    (query,) = server.queries
    assert "sendBackStepId" in query
    assert "assignees" not in query


def test_list_refuses_the_percentage_of_a_review():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    with pytest.raises(ValueError, match="steps.list does not answer stepCoverage"):
        steps_of(server).list(project_id="project", fields=["name", "stepCoverage"])

    assert server.queries == []


def test_create_adds_a_review_through_add_review_step():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with(NEW_REVIEW))

    step = steps_of(server).create(
        project_id="project",
        name="Second review",
        assignees=["reviewer@acme.com"],
        sample_percentage=20,
        group="Experts",
        send_back_to_step="review-1",
        use_honeypot=True,
    )

    assert step == NEW_REVIEW
    assert server.mutation == (
        "addReviewStep",
        {
            "projectId": "project",
            "name": "Second review",
            "assignees": ["reviewer"],
            "stepCoverage": 20,
            "useHoneypot": True,
            "sendBackStepId": "review-1",
            "stepGroupId": "group-2",
        },
    )


def test_create_assigns_a_member_given_twice_once():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with(NEW_REVIEW))

    steps_of(server).create(
        project_id="project",
        name="Second review",
        assignees=["reviewer@acme.com", "reviewer@acme.com"],
        sample_percentage=20,
        group="Experts",
    )

    assert server.mutation[1]["assignees"] == ["reviewer"]


def test_create_resolves_the_send_back_target_over_the_whole_project():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with(NEW_REVIEW))

    steps_of(server).create(
        project_id="project",
        name="Second review",
        assignees=["reviewer@acme.com"],
        sample_percentage=20,
        group="Experts",
        send_back_to_step={"name": "Labeling", "group_name": "Team"},
    )

    assert server.mutation[1]["sendBackStepId"] == "label-1"


def test_create_adds_a_review_to_the_only_group_of_a_multi_step_project():
    new_review = {**NEW_REVIEW, "stepGroupId": "default"}
    server = FakeWorkflowServer(
        MULTI_STEP_PROJECT,
        answer={
            "steps": [without_emails(step) for step in [*MULTI_STEP_PROJECT["steps"], new_review]]
        },
    )

    step = steps_of(server).create(
        project_id="project",
        name="Second review",
        assignees=["reviewer@acme.com"],
        sample_percentage=0,
    )

    assert step == new_review
    assert "stepGroupId" not in server.mutation[1]
    assert server.mutation[1]["stepCoverage"] == 0


def test_create_asks_the_mutation_for_the_assignee_ids_only():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with(NEW_REVIEW))

    steps_of(server).create(
        project_id="project",
        name="Second review",
        assignees=["reviewer@acme.com"],
        sample_percentage=20,
        group="Experts",
    )

    (document,) = server.mutation_documents
    assert "assignees{id}" in document.replace(" ", "")
    assert "email" not in document


def test_create_finds_the_group_by_id():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with(NEW_REVIEW))

    steps_of(server).create(
        project_id="project",
        name="Second review",
        assignees=["reviewer@acme.com"],
        sample_percentage=20,
        group="group-2",
    )

    assert server.mutation[1]["stepGroupId"] == "group-2"


def test_create_needs_the_group_when_the_project_has_several():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    with pytest.raises(ValueError, match="several groups: give the group of the new step"):
        steps_of(server).create(
            project_id="project",
            name="Second review",
            assignees=["reviewer@acme.com"],
            sample_percentage=20,
        )


def test_create_refuses_a_group_outside_the_multi_group_workflow():
    server = FakeWorkflowServer(MULTI_STEP_PROJECT)

    with pytest.raises(ValueError, match="only available in the multi-group workflow"):
        steps_of(server).create(
            project_id="project",
            name="Second review",
            assignees=["reviewer@acme.com"],
            sample_percentage=20,
            group="Default",
        )

    assert server.mutations == []


@pytest.mark.parametrize("sample_percentage", [-1, 101])
def test_create_refuses_a_sample_percentage_out_of_0_to_100(sample_percentage):
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    with pytest.raises(ValueError, match="sample_percentage must be between 0 and 100"):
        steps_of(server).create(
            project_id="project",
            name="Second review",
            assignees=["reviewer@acme.com"],
            sample_percentage=sample_percentage,
            group="Experts",
        )

    assert server.mutations == []


def test_update_sends_every_change_in_one_call():
    updated = {**MULTI_GROUP_PROJECT["steps"][3], "name": "Senior review"}
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer={"steps": [without_emails(updated)]})

    step = steps_of(server).update(
        project_id="project",
        step={"name": "Expert review", "group_name": "Experts"},
        name="Senior review",
        use_honeypot=False,
        send_back_to_step={"name": "Labeling", "group_name": "Team"},
    )

    assert step == updated
    name, sent = server.mutation
    assert name == "editProjectWorkflowSettings"
    assert sent["steps"]["updates"] == [
        {
            "id": "review-2",
            "name": "Senior review",
            "sendBackStepId": "label-1",
            "useHoneypot": False,
        }
    ]


def test_update_asks_the_mutation_for_the_assignee_ids_only():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with())

    steps_of(server).update(project_id="project", step="review-1", name="First review")

    (document,) = server.mutation_documents
    assert "assignees{id}" in document.replace(" ", "")
    assert "email" not in document


def test_update_finds_a_step_by_a_name_no_other_step_has():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with())

    steps_of(server).update(project_id="project", step="Expert review", use_honeypot=True)

    assert server.mutation[1]["steps"]["updates"] == [{"id": "review-2", "useHoneypot": True}]


def test_update_sends_the_consensus_of_a_labeling_step():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with())

    steps_of(server).update(
        project_id="project",
        step="label-1",
        consensus_coverage=40,
        number_of_expected_labels_for_consensus=3,
    )

    assert server.mutation[1]["steps"]["updates"] == [
        {"id": "label-1", "consensusCoverage": 40, "numberOfExpectedLabelsForConsensus": 3}
    ]


def test_update_sends_a_consensus_coverage_of_0_which_keeps_consensus_on():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with())

    steps_of(server).update(project_id="project", step="label-1", consensus_coverage=0)

    assert server.mutation[1]["steps"]["updates"] == [{"id": "label-1", "consensusCoverage": 0}]


def test_update_turns_consensus_off_by_clearing_its_coverage_and_labels():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=answer_with())

    steps_of(server).update(project_id="project", step="label-1", disable_consensus=True)

    assert server.mutation[1]["steps"]["updates"] == [
        {"id": "label-1", "consensusCoverage": None, "numberOfExpectedLabelsForConsensus": None}
    ]


@pytest.mark.parametrize(
    "consensus", [{"consensus_coverage": 0}, {"number_of_expected_labels_for_consensus": 2}]
)
def test_update_refuses_consensus_turned_off_and_set_at_once(consensus):
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    with pytest.raises(ValueError, match="disable_consensus cannot be used with"):
        steps_of(server).update(
            project_id="project", step="label-1", disable_consensus=True, **consensus
        )

    assert server.mutations == []


def test_update_refuses_a_name_several_groups_use():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    with pytest.raises(ValueError, match="Several groups have a step named 'Labeling'"):
        steps_of(server).update(project_id="project", step="Labeling", name="Label")


@pytest.mark.parametrize("consensus", [{"consensus_coverage": 50}, {"disable_consensus": True}])
def test_update_refuses_consensus_on_a_review(consensus):
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    with pytest.raises(ValueError, match="step 'Review' is a review"):
        steps_of(server).update(project_id="project", step="review-1", **consensus)


def test_update_refuses_a_send_back_target_on_a_labeling_step():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    with pytest.raises(ValueError, match="step 'Labeling' is a labeling step"):
        steps_of(server).update(project_id="project", step="label-1", send_back_to_step="label-2")


def test_update_refuses_a_call_that_changes_nothing():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    with pytest.raises(ValueError, match="at least one property"):
        steps_of(server).update(project_id="project", step="review-1")


def test_delete_sends_the_step_by_id():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=MULTI_GROUP_PROJECT)

    deleted = steps_of(server).delete(
        project_id="project", step={"name": "Labeling", "group_name": "Experts"}
    )

    assert deleted == {"id": "label-2"}
    assert server.mutation[1]["steps"] == {"creates": [], "updates": [], "deletes": ["label-2"]}


def test_a_step_method_names_itself_by_its_path_in_the_log_context():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=MULTI_GROUP_PROJECT)

    steps_of(server).delete(project_id="project", step="review-1")

    assert LogContext()["kili-client-method-name"] == "projects.workflow.steps.delete"


@pytest.fixture()
def assignee_gateway():
    gateway = MagicMock()
    gateway.get_project_workflow_context.return_value = MULTI_GROUP_PROJECT
    return gateway


@pytest.mark.parametrize(
    ("method", "gateway_method", "step", "step_id"),
    [
        ("add_reviewers", "add_reviewers_to_step", "Expert review", "review-2"),
        ("remove_reviewers", "remove_reviewers_from_step", "review-1", "review-1"),
        (
            "add_labelers",
            "add_labelers_to_step",
            {"name": "Labeling", "group_name": "Experts"},
            "label-2",
        ),
        ("remove_labelers", "remove_labelers_from_step", "label-1", "label-1"),
    ],
)
def test_an_assignee_method_takes_the_step_as_the_other_step_methods_do(
    assignee_gateway, method, gateway_method, step, step_id
):
    getattr(assignee_gateway, gateway_method).return_value = ["someone@acme.com"]
    namespace = WorkflowNamespace(MagicMock(), assignee_gateway).steps

    changed = getattr(namespace, method)(
        project_id="project", step=step, emails=["someone@acme.com"]
    )

    assert changed == ["someone@acme.com"]
    getattr(assignee_gateway, gateway_method).assert_called_once_with(
        "project", None, ["someone@acme.com"], step_id=step_id
    )


def test_an_assignee_method_refuses_a_name_several_groups_use(assignee_gateway):
    namespace = WorkflowNamespace(MagicMock(), assignee_gateway).steps

    with pytest.raises(ValueError, match="Several groups have a step named 'Labeling'"):
        namespace.add_labelers(project_id="project", step="Labeling", emails=["a@acme.com"])

    assignee_gateway.add_labelers_to_step.assert_not_called()


def test_an_assignee_method_sends_its_path(assignee_gateway):
    assignee_gateway.add_reviewers_to_step.return_value = ["a@acme.com"]

    WorkflowNamespace(MagicMock(), assignee_gateway).steps.add_reviewers(
        project_id="project", step="review-1", emails=["a@acme.com"]
    )

    assert LogContext()["kili-client-method-name"] == "projects.workflow.steps.add_reviewers"
