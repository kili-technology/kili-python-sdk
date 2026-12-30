# Project Workflow (domain client)

The workflow of a project is reached as `kili.projects.workflow` on the domain client:

```python
from kili.client_domain import Kili

kili = Kili()
kili.projects.workflow.steps.list(project_id="my_project")
```

A step is given by its id, by its name when no other step of the project has it, or as
`{"name": ..., "group_name": ...}`. A step group is given by its id or its name. Step groups only
exist in the multi-group workflow. Project members are given by their email.

## Building a workflow

A labeling step only exists with its group: `groups.create` creates a group with its labeling step
and its first review, and `steps.create` adds reviews only.

```python
project_id = "my_project"

# A group, with its labeling step and its first review, which samples every asset
kili.projects.workflow.groups.create(
    project_id=project_id,
    name="Experts",
    labeling_step_name="Expert labeling",
    labelers=["expert@acme.com"],
    review_step_name="Expert review",
    reviewers=["lead@acme.com"],
    sample_percentage=100,
)

# A second review in that group, on 20 % of the assets, which sends its rejects back to labeling
kili.projects.workflow.steps.create(
    project_id=project_id,
    name="Audit",
    assignees=["auditor@acme.com"],
    sample_percentage=20,
    group="Experts",
    send_back_to_step={"name": "Expert labeling", "group_name": "Experts"},
)

# Consensus, on the labeling step of the first group
kili.projects.workflow.steps.update(
    project_id=project_id,
    step={"name": "Labeling", "group_name": "Team"},
    consensus_coverage=20,
    number_of_expected_labels_for_consensus=3,
)

# Consensus off: a coverage of 0 keeps it on, with assets added by hand
kili.projects.workflow.steps.update(
    project_id=project_id,
    step={"name": "Labeling", "group_name": "Team"},
    disable_consensus=True,
)

# One more reviewer on the audit
kili.projects.workflow.steps.add_reviewers(
    project_id=project_id, step="Audit", emails=["lead@acme.com"]
)
```

`steps.list` answers each step's properties: its type, group, assignees, send back target,
honeypot and consensus. Ask for others with `fields`; a review's percentage, `stepCoverage`,
belongs to the Sampling transition into it.

`kili.projects.workflow.update` makes several of these changes in one save, which the server
checks as a whole. Each change takes what the method making it alone takes, and a creation can
name a group or a step the same call creates:

```python
kili.projects.workflow.update(
    project_id=project_id,
    update_step_groups=[{"group": "Experts", "name": "Senior experts"}],
    update_steps=[{"step": "Audit", "name": "Expert audit"}],
    delete_steps=[{"name": "Second review", "group_name": "Team"}],
)
```

A review sends its rejected assets back to a step of its group from which the transitions lead to
it, or to the labeling step of another group from which they lead to its group: give it in
`send_back_to_step` of `steps.create()` or `steps.update()`, as
`{"name": "Labeling", "group_name": "Team"}` for instance.
The server refuses a target no path leads from.

## Transitions

A transition says where an asset goes when a step completes, or when it reaches the end of a group:
to a step, or out of the workflow. The transitions leaving a step are tried by priority, and the
first whose condition holds is taken (`ALWAYS`, `SAMPLE`, `CLASSIFICATION_INCLUDES`,
`ANNOTATION_COUNT_GREATER_THAN`, ...). When none holds, the asset reaches the end of its group,
whose transitions are tried the same way.

A call changes the workflow in one of two modes:

- **Local**, without any transition list (`kili.projects.workflow.steps`, `groups`, and
  `workflow.update` without `create_transitions`, `update_transitions` or `delete_transitions`):
  the server wires each step and group change itself. A new review is sampled after the last step
  of its group, at `sample_percentage`.
- **Explicit**, with a transition list (`kili.projects.workflow.transitions`, and
  `workflow.update` with any of the three lists): the SDK sends every transition back with its id,
  which keeps the outcomes of its samplings, and never adds one of its own. On a multi-group
  workflow project, the server saves them as given and wires nothing for any change of the call:
  the call gives the transition into each review it creates, the entry and the default (`ALWAYS`)
  transition of each group it creates, and reconnects what followed a step it deletes. A
  `sample_percentage` or a `step_coverage` on a step of the call is refused: a review's
  percentage is the `SAMPLE` transition into it. On a multi-step workflow project, only a `SAMPLE`
  percentage can change: the server wires the steps and refuses any other change.

Saving transitions that route by conditions requires the organization's conditional routing
feature (`lab_conditional_routing`); those keeping a chain of steps per group, such as a `SAMPLE`
percentage changed, need nothing.
`kili.projects.workflow.get()` tells whether a project `usesConditionalRouting`, and whether you
`canEditTransitions`. A project that routes by conditions cannot be copied with
`copy_from_project()`.

After a send back, the transitions decide again each time the asset completes a step. With
`workflow.update(keep_path_after_send_back=True)`, an asset sent back goes again through the steps
it went through, whatever its new label, as long as a transition still leads there.

`kili.assets.move_to_next_step(to_step_id=...)` moves assets by hand to any step their transitions
lead to, whatever the conditions of these transitions. An asset that cannot go there is declined
and the others move.

These methods need a version of Kili that serves the conditional routing workflow.

## Moving from the method client

| `kili.client.Kili` | `kili.client_domain.Kili` |
| --- | --- |
| `update_project_workflow` | `kili.projects.workflow.update` |
| `get_steps` | `kili.projects.workflow.steps.list`, and `kili.projects.workflow.get` for a review's percentage |
| `add_review_step` | `kili.projects.workflow.steps.create` |
| `update_labeling_step_properties`, `update_review_step_properties`, `rename_step` | `kili.projects.workflow.steps.update`, and `kili.projects.workflow.transitions.update` for a review's percentage |
| `delete_last_step` | `kili.projects.workflow.steps.delete` |
| `add_reviewers_to_step`, `remove_reviewers_from_step` | `kili.projects.workflow.steps.add_reviewers`, `remove_reviewers` |
| `add_labelers_to_step`, `remove_labelers_from_step` | `kili.projects.workflow.steps.add_labelers`, `remove_labelers` |
| `copy_workflow_from_project` | `kili.projects.workflow.copy_from_project` |

Each method of the left column is deprecated, and keeps working. A review's percentage is read
and changed on the `SAMPLE` transition leading to it.

What changes on the way:

- `steps.create` takes the review's group as `group`, and its percentage as `sample_percentage`,
  which it requires. A review's percentage is then changed with `transitions.update()`, on the
  `SAMPLE` transition leading to it.
- `steps.update` changes a step's properties in one call, and refuses one that does not fit the
  step's type. It changes no assignees: `steps.add_reviewers`, `steps.add_labelers` and their
  `remove_` pairs do.
- `steps.delete` deletes any step, not only the last one.
- Every step method takes the step as `step`: its id, its name, or `{"name", "group_name"}`.

In `kili.projects.workflow`, `list`, `add_reviewers`, `remove_reviewers`, `add_labelers` and
`remove_labelers` are deprecated for their `steps` counterparts.

`kili.projects.workflow.update` takes the keys the method client's `update_project_workflow`
takes, with a deprecation warning:

| Deprecated | Instead |
| --- | --- |
| `create_steps`: `step_group_id` | `group`, by id or name |
| `create_steps`: `step_coverage` | `sample_percentage` |
| `create_steps`, `update_steps`: `send_back_step_id` | `send_back_to_step`, by id, name, or `{"name", "group_name"}` |
| `update_steps`: the step by `id`, or by `name` with `group_name` | `step`, by id, name, or `{"name", "group_name"}` |
| `update_steps`: `step_coverage` | `update_transitions`, on the `SAMPLE` transition leading to the review |

User ids in `assignees` are still accepted beside emails.

## `kili.projects.workflow`

::: kili.domain_api.project_workflow.WorkflowNamespace
    options:
      filters: ["!^_"]

## `kili.projects.workflow.steps`

::: kili.domain_api.project_workflow.WorkflowStepsNamespace
    options:
      filters: ["!^_"]

## `kili.projects.workflow.groups`

::: kili.domain_api.project_workflow.WorkflowGroupsNamespace
    options:
      filters: ["!^_"]

## `kili.projects.workflow.transitions`

::: kili.domain_api.project_workflow.WorkflowTransitionsNamespace
    options:
      filters: ["!^_"]

## Types

::: kili.domain.project.WorkflowStepToCreate

::: kili.domain.project.WorkflowStepToUpdate

::: kili.domain.project.WorkflowStepGroupToCreate

::: kili.domain.project.WorkflowStepGroupToUpdate

::: kili.domain.project.WorkflowTransitionToCreate

::: kili.domain.project.WorkflowTransitionToUpdate

::: kili.domain.project.WorkflowTransitionCondition
