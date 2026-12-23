import pytest

from kili.adapters.kili_api_gateway.project_workflow.mappers import (
    update_labeling_step_properties_input_mapper,
)
from kili.adapters.kili_api_gateway.project_workflow.types import (
    UpdateLabelingStepPropertiesInput,
)


@pytest.mark.parametrize(
    ("properties", "expected"),
    [
        pytest.param({}, {}, id="nothing set"),
        pytest.param({"consensus_coverage": 0}, {"consensusCoverage": 0}, id="coverage of 0"),
        pytest.param({"disable_consensus": False}, {}, id="consensus left as it is"),
        pytest.param(
            {"disable_consensus": True},
            {"consensusCoverage": None, "numberOfExpectedLabelsForConsensus": None},
            id="consensus turned off",
        ),
    ],
)
def test_update_labeling_step_properties_input_mapper(properties, expected):
    data = UpdateLabelingStepPropertiesInput(project_id="project", step_id="step", **properties)

    assert update_labeling_step_properties_input_mapper(data) == {
        "projectId": "project",
        "stepId": "step",
        **expected,
    }
