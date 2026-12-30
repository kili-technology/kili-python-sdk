"""Tests for the project workflow gateway common helpers."""

import pytest

from kili.adapters.kili_api_gateway.project_workflow.common import (
    find_step,
    find_step_by_name,
    find_step_group,
    get_assignees_to_add_ids,
)


def _v3_project() -> dict:
    return {
        "workflowVersion": "V3",
        "steps": [
            {"id": "s-g1-label", "name": "Labeling", "type": "DEFAULT", "stepGroupId": "grp-1"},
            {"id": "s-g1-review", "name": "Review", "type": "REVIEW", "stepGroupId": "grp-1"},
            {"id": "s-g2-label", "name": "Labeling", "type": "DEFAULT", "stepGroupId": "grp-2"},
            {"id": "s-g2-review", "name": "Review", "type": "REVIEW", "stepGroupId": "grp-2"},
        ],
        "stepGroups": [
            {"id": "grp-1", "name": "Group 1"},
            {"id": "grp-2", "name": "Group 2"},
        ],
    }


def _v2_project() -> dict:
    return {
        "workflowVersion": "V2",
        "steps": [
            {"id": "s-label", "name": "Labeling", "type": "DEFAULT", "stepGroupId": None},
            {"id": "s-review", "name": "Review", "type": "REVIEW", "stepGroupId": None},
        ],
        "stepGroups": [],
    }


def test_find_step_by_name_without_group_returns_unique_match():
    step = find_step_by_name(_v2_project(), "Review", None)

    assert step["id"] == "s-review"


def test_find_step_by_name_without_group_missing_step_raises():
    with pytest.raises(ValueError, match="Step 'Missing' not found in project workflow"):
        find_step_by_name(_v2_project(), "Missing", None)


def test_find_step_by_name_without_group_ambiguous_raises():
    with pytest.raises(ValueError, match="Multiple steps named 'Review'"):
        find_step_by_name(_v3_project(), "Review", None)


def test_find_step_by_name_with_group_scopes_to_group():
    step = find_step_by_name(_v3_project(), "Review", "Group 2")

    assert step["id"] == "s-g2-review"


def test_find_step_by_name_with_group_on_v2_raises():
    with pytest.raises(
        ValueError, match="group_name is only supported in the multi-group workflow"
    ):
        find_step_by_name(_v2_project(), "Review", "Group 1")


def test_find_step_by_name_with_unknown_group_raises():
    with pytest.raises(ValueError, match="Group 'Missing' not found in project workflow"):
        find_step_by_name(_v3_project(), "Review", "Missing")


def test_find_step_by_name_with_step_not_in_group_raises():
    project = _v3_project()
    project["stepGroups"].append({"id": "grp-3", "name": "Group 3"})

    with pytest.raises(ValueError, match="Step 'Review' not found in group 'Group 3'"):
        find_step_by_name(project, "Review", "Group 3")


def test_find_step_group_by_id_or_by_name():
    assert find_step_group(_v3_project(), "grp-2")["name"] == "Group 2"
    assert find_step_group(_v3_project(), "Group 2")["id"] == "grp-2"


def test_find_step_group_outside_the_multi_group_workflow_raises():
    with pytest.raises(ValueError, match="only available in the multi-group workflow"):
        find_step_group(_v2_project(), "Group 1")


def test_get_assignees_to_add_ids_keeps_labelers_for_a_labeling_step():
    members = [
        {"role": "LABELER", "user": {"id": "u1", "email": "labeler@acme.com"}},
        {"role": "REVIEWER", "user": {"id": "u2", "email": "reviewer@acme.com"}},
    ]

    with pytest.warns(UserWarning, match=r"not project members\): stranger@acme.com"):
        ids = get_assignees_to_add_ids(
            members,
            ["labeler@acme.com", "reviewer@acme.com", "stranger@acme.com"],
            exclude_labelers=False,
        )

    assert ids == ["u1", "u2"]


@pytest.mark.parametrize(
    ("designation", "step_id"),
    [
        ("s-g2-review", "s-g2-review"),
        ({"name": "Review", "group_name": "Group 2"}, "s-g2-review"),
        ("Unique", "s-g2-unique"),
    ],
)
def test_find_step_by_id_by_name_or_by_name_and_group(designation, step_id):
    project = _v3_project()
    project["steps"].append(
        {"id": "s-g2-unique", "name": "Unique", "type": "REVIEW", "stepGroupId": "grp-2"}
    )

    assert find_step(project, designation)["id"] == step_id


def test_find_step_reads_a_string_as_an_id_before_a_name():
    project = _v3_project()
    project["steps"].append(
        {"id": "s-other", "name": "s-g1-label", "type": "REVIEW", "stepGroupId": "grp-2"}
    )

    assert find_step(project, "s-g1-label")["id"] == "s-g1-label"


def test_find_step_by_a_name_several_groups_use_raises():
    with pytest.raises(
        ValueError, match="Several groups have a step named 'Review': give the step"
    ):
        find_step(_v3_project(), "Review")


@pytest.mark.parametrize(
    ("designation", "error"),
    [
        ({"name": "Unique", "group": "Group 1"}, "'group' is not a key of it"),
        ({"group_name": "Group 2"}, r"is given by its 'name'"),
    ],
)
def test_find_step_refuses_a_designation_with_a_wrong_key(designation, error):
    """A key left out would find the step by name alone, maybe in another group."""
    project = _v3_project()
    project["steps"].append(
        {"id": "s-g2-unique", "name": "Unique", "type": "REVIEW", "stepGroupId": "grp-2"}
    )

    with pytest.raises(ValueError, match=error):
        find_step(project, designation)
