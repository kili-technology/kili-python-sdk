"""Tests for kili.projects.workflow.update."""

from unittest.mock import MagicMock

import pytest
import pytest_mock

from kili.domain_api.project_workflow import WorkflowNamespace
from kili.utils.logcontext import LogContext
from tests.unit.domain_api.project_workflow_fakes import (
    MULTI_GROUP_PROJECT,
    MULTI_STEP_PROJECT,
    FakeWorkflowServer,
    gateway_of,
)

ANSWER = {"enforceStepSeparation": True, "steps": [], "stepGroups": []}


def workflow_of(server: FakeWorkflowServer) -> WorkflowNamespace:
    return WorkflowNamespace(MagicMock(), gateway_of(server))


def test_update_creates_a_group_and_a_review_in_it_naming_them_by_name(
    mocker: pytest_mock.MockerFixture,
):
    mocker.patch(
        "kili.use_cases.project_workflow.workflow_update.cuid",
        side_effect=["chosen-group", "chosen-label"],
    )
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    result = workflow_of(server).update(
        project_id="project",
        create_step_groups=[
            {
                "name": "Audit",
                "allowed_job_names": ["CLASSIFICATION"],
                "steps": [
                    {"type": "DEFAULT", "name": "Label", "assignees": ["labeler@acme.com"]},
                    {
                        "type": "REVIEW",
                        "name": "Review",
                        "assignees": ["reviewer@acme.com"],
                        "sample_percentage": 100,
                    },
                ],
            }
        ],
        create_steps=[
            {
                "type": "REVIEW",
                "name": "Second review",
                "assignees": ["reviewer@acme.com"],
                "group": "Audit",
                "sample_percentage": 20,
                "send_back_to_step": {"name": "Label", "group_name": "Audit"},
            }
        ],
    )

    assert result == ANSWER
    name, sent = server.mutation
    assert name == "editProjectWorkflowSettings"
    assert sent["projectId"] == "project"
    assert sent["stepGroups"]["creates"] == [
        {
            "id": "chosen-group",
            "name": "Audit",
            "allowedJobNames": ["CLASSIFICATION"],
            "steps": [
                {
                    "id": "chosen-label",
                    "type": "DEFAULT",
                    "name": "Label",
                    "assignees": ["labeler"],
                },
                {
                    "type": "REVIEW",
                    "name": "Review",
                    "assignees": ["reviewer"],
                    "stepCoverage": 100,
                },
            ],
        }
    ]
    assert sent["steps"]["creates"] == [
        {
            "type": "REVIEW",
            "name": "Second review",
            "assignees": ["reviewer"],
            "stepGroupId": "chosen-group",
            "stepCoverage": 20,
            "sendBackStepId": "chosen-label",
        }
    ]


def test_update_keeps_the_ids_given_to_what_it_creates():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        create_step_groups=[
            {
                "id": "group-audit",
                "name": "Audit",
                "steps": [
                    {"id": "audit-label", "type": "DEFAULT", "name": "Label", "assignees": ["u1"]},
                    {
                        "type": "REVIEW",
                        "name": "Review",
                        "assignees": ["u2"],
                        "sample_percentage": 100,
                    },
                ],
            }
        ],
        create_steps=[
            {
                "type": "REVIEW",
                "name": "Second review",
                "assignees": ["u2"],
                "group": "group-audit",
                "send_back_to_step": "audit-label",
            }
        ],
    )

    sent = server.mutation[1]
    assert sent["stepGroups"]["creates"][0]["id"] == "group-audit"
    assert sent["stepGroups"]["creates"][0]["steps"][0]["id"] == "audit-label"
    assert sent["steps"]["creates"][0]["stepGroupId"] == "group-audit"
    assert sent["steps"]["creates"][0]["sendBackStepId"] == "audit-label"


def test_update_sends_the_groups_to_update_and_to_delete_by_id():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        update_step_groups=[{"group": "Team", "name": "Juniors"}],
        delete_step_groups=["Experts", "group-2"],
    )

    assert server.mutation[1]["stepGroups"] == {
        "creates": [],
        "updates": [{"id": "group-1", "name": "Juniors"}],
        "deletes": ["group-2"],
    }


def test_update_names_a_step_it_creates_by_the_id_it_chooses(mocker: pytest_mock.MockerFixture):
    mocker.patch("kili.use_cases.project_workflow.workflow_update.cuid", return_value="chosen")
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        create_steps=[
            {"type": "REVIEW", "name": "Audit", "assignees": ["u2"], "group": "Experts"},
            {
                "type": "REVIEW",
                "name": "Second audit",
                "assignees": ["u2"],
                "group": "group-2",
                "send_back_to_step": {"name": "Audit", "group_name": "Experts"},
            },
        ],
    )

    assert server.mutation[1]["steps"]["creates"] == [
        {
            "id": "chosen",
            "type": "REVIEW",
            "name": "Audit",
            "assignees": ["u2"],
            "stepGroupId": "group-2",
        },
        {
            "type": "REVIEW",
            "name": "Second audit",
            "assignees": ["u2"],
            "stepGroupId": "group-2",
            "sendBackStepId": "chosen",
        },
    ]


def test_update_updates_a_step_given_as_steps_update_takes_it():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        update_steps=[
            {
                "step": {"name": "Expert review", "group_name": "Experts"},
                "name": "Senior review",
                "step_coverage": 30,
                "use_honeypot": True,
                "send_back_to_step": {"name": "Labeling", "group_name": "Experts"},
            }
        ],
        delete_steps=["review-1", {"name": "Review", "group_name": "Team"}],
    )

    assert server.mutation[1]["steps"] == {
        "creates": [],
        "updates": [
            {
                "id": "review-2",
                "name": "Senior review",
                "stepCoverage": 30,
                "useHoneypot": True,
                "sendBackStepId": "label-2",
            }
        ],
        "deletes": ["review-1"],
    }


def test_update_turns_consensus_off_on_the_step_it_is_given_on_only():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        update_steps=[
            {"step": "label-1", "disable_consensus": True},
            {"step": "label-2", "name": "Expert labeling"},
        ],
    )

    assert server.mutation[1]["steps"]["updates"] == [
        {"id": "label-1", "consensusCoverage": None, "numberOfExpectedLabelsForConsensus": None},
        {"id": "label-2", "name": "Expert labeling"},
    ]


def test_update_refuses_consensus_turned_off_and_set_in_one_change():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT)

    with pytest.raises(ValueError, match="disable_consensus cannot be used with"):
        workflow_of(server).update(
            project_id="project",
            update_steps=[{"step": "label-1", "disable_consensus": True, "consensus_coverage": 0}],
        )

    assert server.mutations == []


def test_update_assigns_members_by_email_and_users_by_id():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    with pytest.warns(UserWarning, match="labeler@acme.com"):
        workflow_of(server).update(
            project_id="project",
            create_steps=[
                {
                    "type": "REVIEW",
                    "name": "Second review",
                    "assignees": ["labeler@acme.com", "reviewer@acme.com", "user-3"],
                    "group": "Team",
                }
            ],
        )

    assert server.mutation[1]["steps"]["creates"][0]["assignees"] == ["reviewer", "user-3"]


def test_update_given_ids_only_sends_them_as_before_without_reading_the_project():
    server = FakeWorkflowServer(MULTI_STEP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        enforce_step_separation=False,
        create_steps=[{"type": "REVIEW", "name": "Second review", "assignees": ["u2"]}],
    )

    sent = server.mutation[1]
    assert server.queries == []
    assert "stepGroups" not in sent
    assert sent["enforceStepSeparation"] is False
    assert sent["steps"]["creates"] == [
        {"type": "REVIEW", "name": "Second review", "assignees": ["u2"]}
    ]


@pytest.mark.parametrize(
    ("deprecated", "key", "sent"),
    [
        ({"step_coverage": 20}, "sample_percentage", {"stepCoverage": 20}),
        ({"send_back_step_id": "label-1"}, "send_back_to_step", {"sendBackStepId": "label-1"}),
        ({"step_group_id": "group-1"}, "group", {"stepGroupId": "group-1"}),
    ],
)
def test_update_still_takes_a_deprecated_key_of_create_steps(deprecated, key, sent):
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    with pytest.warns(DeprecationWarning, match=f"give {key} instead"):
        workflow_of(server).update(
            project_id="project",
            create_steps=[
                {"type": "REVIEW", "name": "Second review", "assignees": ["u2"], **deprecated}
            ],
        )

    assert server.mutation[1]["steps"]["creates"] == [
        {"type": "REVIEW", "name": "Second review", "assignees": ["u2"], **sent}
    ]


@pytest.mark.parametrize(
    ("deprecated", "sent"),
    [
        ({"id": "review-2", "name": "Senior review"}, {"id": "review-2", "name": "Senior review"}),
        (
            {"name": "Labeling", "group_name": "Experts", "use_honeypot": True},
            {"id": "label-2", "useHoneypot": True},
        ),
        (
            {"step": "review-2", "send_back_step_id": "label-1"},
            {"id": "review-2", "sendBackStepId": "label-1"},
        ),
    ],
)
def test_update_still_takes_a_step_to_update_given_the_deprecated_way(deprecated, sent):
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    with pytest.warns(DeprecationWarning, match="is deprecated and will be removed"):
        workflow_of(server).update(project_id="project", update_steps=[deprecated])

    assert server.mutation[1]["steps"]["updates"] == [sent]


@pytest.mark.parametrize(
    ("step", "message"),
    [
        ({"group": "Team", "step_group_id": "group-1"}, "gives both group and step_group_id"),
        ({"sample_percentage": 20, "step_coverage": 20}, "gives both sample_percentage"),
        ({"sample_percentag": 20}, "Unknown key 'sample_percentag' in a step of create_steps"),
        ({"use_honeypot": True}, "Unknown key 'use_honeypot'"),
        ({"sample_percentage": 120}, "sample_percentage must be between 0 and 100"),
    ],
)
def test_update_refuses_a_step_to_create_it_cannot_send_as_given(step, message):
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)
    valid = {"type": "REVIEW", "name": "Second review", "assignees": ["u2"]}

    # Second in the list: typeguard checks the first item of a list only.
    with pytest.raises(ValueError, match=message):
        workflow_of(server).update(
            project_id="project", create_steps=[valid, {**valid, "name": "Third review", **step}]
        )

    assert server.mutations == []


def test_update_keeps_an_asset_s_path_after_a_send_back_when_asked():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(project_id="project", keep_path_after_send_back=True)

    assert server.mutation[1]["keepPathAfterSendBack"] is True


def test_update_sends_no_path_setting_when_not_given():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(project_id="project", enforce_step_separation=False)

    assert "keepPathAfterSendBack" not in server.mutation[1]


def test_update_refuses_a_step_of_a_new_group_given_a_group():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    with pytest.raises(ValueError, match="take no group"):
        workflow_of(server).update(
            project_id="project",
            create_step_groups=[
                {
                    "name": "Audit",
                    "steps": [
                        {
                            "type": "DEFAULT",
                            "name": "Label",
                            "assignees": ["u1"],
                            "group": "Team",
                        }
                    ],
                }
            ],
        )

    assert server.mutations == []


def test_update_names_itself_by_its_path_in_the_log_context():
    server = FakeWorkflowServer(MULTI_STEP_PROJECT, answer=ANSWER)

    workflow_of(server).update(project_id="project", enforce_step_separation=True)

    assert LogContext()["kili-client-method-name"] == "projects.workflow.update"


def test_update_refuses_a_review_of_a_new_group_without_its_percentage():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    with pytest.raises(ValueError, match="The review 'Review' of the new group 'Audit' needs its"):
        workflow_of(server).update(
            project_id="project",
            create_step_groups=[
                {
                    "name": "Audit",
                    "steps": [
                        {"type": "DEFAULT", "name": "Label", "assignees": ["u1"]},
                        {"type": "REVIEW", "name": "Review", "assignees": ["u2"]},
                    ],
                }
            ],
        )

    assert server.mutations == []


def test_update_creates_a_review_outside_a_new_group_without_its_percentage():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        create_steps=[
            {"type": "REVIEW", "name": "Second review", "assignees": ["u2"], "group": "Team"}
        ],
    )

    assert "stepCoverage" not in server.mutation[1]["steps"]["creates"][0]


NEW_EXPERTS = {
    "name": "Experts",
    "steps": [
        {"type": "DEFAULT", "name": "Labeling", "assignees": ["u1"]},
        {"type": "REVIEW", "name": "Review", "assignees": ["u2"], "sample_percentage": 100},
    ],
}


@pytest.mark.parametrize(
    "freeing_the_name",
    [
        {"update_step_groups": [{"group": "Experts", "name": "Old experts"}]},
        {"delete_step_groups": ["Experts"]},
    ],
    ids=["renamed", "deleted"],
)
def test_update_puts_a_step_in_the_new_group_named_as_one_it_renames_or_deletes(
    mocker: pytest_mock.MockerFixture, freeing_the_name
):
    """The server renames and deletes before it creates: the name is the new group's."""
    mocker.patch("kili.use_cases.project_workflow.workflow_update.cuid", return_value="chosen")
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        **freeing_the_name,
        create_step_groups=[NEW_EXPERTS],
        create_steps=[{"type": "REVIEW", "name": "Audit", "assignees": ["u2"], "group": "Experts"}],
    )

    sent = server.mutation[1]
    assert sent["stepGroups"]["creates"][0]["id"] == "chosen"
    assert sent["steps"]["creates"][0]["stepGroupId"] == "chosen"


@pytest.mark.parametrize(
    "freeing_the_name",
    [
        {"update_steps": [{"step": "review-2", "name": "Old review"}]},
        {"delete_steps": ["review-2"]},
    ],
    ids=["renamed", "deleted"],
)
def test_update_sends_back_to_the_new_step_named_as_one_it_renames_or_deletes(
    mocker: pytest_mock.MockerFixture, freeing_the_name
):
    mocker.patch("kili.use_cases.project_workflow.workflow_update.cuid", return_value="chosen")
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        **freeing_the_name,
        create_steps=[
            {"type": "REVIEW", "name": "Expert review", "assignees": ["u2"], "group": "Experts"},
            {
                "type": "REVIEW",
                "name": "Audit",
                "assignees": ["u2"],
                "group": "Experts",
                "send_back_to_step": "Expert review",
            },
        ],
    )

    created = server.mutation[1]["steps"]["creates"]
    assert created[0]["id"] == "chosen"
    assert created[1]["sendBackStepId"] == "chosen"


def test_update_finds_a_group_it_renames_by_its_id():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        update_step_groups=[{"group": "Experts", "name": "Old experts"}],
        create_step_groups=[NEW_EXPERTS],
        create_steps=[{"type": "REVIEW", "name": "Audit", "assignees": ["u2"], "group": "group-2"}],
    )

    assert server.mutation[1]["steps"]["creates"][0]["stepGroupId"] == "group-2"


def test_update_lets_two_steps_of_a_group_it_creates_name_each_other(
    mocker: pytest_mock.MockerFixture,
):
    mocker.patch(
        "kili.use_cases.project_workflow.workflow_update.cuid",
        side_effect=["chosen-group", "chosen-a1"],
    )
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        create_step_groups=[{**NEW_EXPERTS, "name": "New"}],
        create_steps=[
            {"type": "REVIEW", "name": "A1", "assignees": ["u2"], "group": "New"},
            {
                "type": "REVIEW",
                "name": "A2",
                "assignees": ["u2"],
                "group": "New",
                "send_back_to_step": {"name": "A1", "group_name": "New"},
            },
        ],
    )

    sent = server.mutation[1]
    assert sent["stepGroups"]["creates"][0]["id"] == "chosen-group"
    a1, a2 = sent["steps"]["creates"]
    assert (a1["id"], a1["stepGroupId"]) == ("chosen-a1", "chosen-group")
    assert (a2["stepGroupId"], a2["sendBackStepId"]) == ("chosen-group", "chosen-a1")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        (
            {
                "create_steps": [
                    {"type": "REVIEW", "name": "A", "assignees": ["u2"]},
                    {"type": "REVIEW", "name": "B"},
                ]
            },
            r"a step of create_steps .* needs 'assignees'",
        ),
        (
            {"create_step_groups": [NEW_EXPERTS, {"name": "Audit"}]},
            r"a group of create_step_groups .* needs 'steps'",
        ),
        (
            {"update_step_groups": [{"group": "Team", "name": "A"}, {"name": "B"}]},
            r"a group of update_step_groups .* needs 'group'",
        ),
    ],
)
def test_update_refuses_a_change_without_a_key_it_needs(changes, message):
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    # Second in the list: typeguard checks the first item of a list only.
    with pytest.raises(ValueError, match=message):
        workflow_of(server).update(project_id="project", **changes)

    assert server.mutations == []


def test_update_refuses_a_step_to_delete_given_with_a_wrong_key():
    """Read by its name alone, it would delete the step of another group."""
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    with pytest.raises(ValueError, match="'group' is not a key of it"):
        workflow_of(server).update(
            project_id="project",
            delete_steps=["review-1", {"name": "Expert review", "group": "Team"}],
        )

    assert server.mutations == []


def test_update_assigns_a_user_id_given_twice_once():
    server = FakeWorkflowServer(MULTI_GROUP_PROJECT, answer=ANSWER)

    workflow_of(server).update(
        project_id="project",
        create_steps=[
            {"type": "REVIEW", "name": "Audit", "assignees": ["u2", "u2"], "group": "Team"}
        ],
    )

    assert server.mutation[1]["steps"]["creates"][0]["assignees"] == ["u2"]
