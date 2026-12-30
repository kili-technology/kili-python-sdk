"""Tests for kili.assets.move_to_next_step and its to_step_id."""

from unittest.mock import MagicMock

import pytest

from kili.adapters.kili_api_gateway.kili_api_gateway import KiliAPIGateway
from kili.domain_api.assets import AssetsNamespace
from kili.exceptions import GraphQLError

OUTCOME = {
    "succeeded": [{"assetId": "asset-1", "externalId": "image-1"}],
    "declined": [],
    "failed": [],
}


@pytest.fixture()
def legacy_client():
    return MagicMock()


@pytest.fixture()
def gateway():
    graphql_client = MagicMock()
    graphql_client.execute.return_value = {"data": OUTCOME}
    return KiliAPIGateway(graphql_client, MagicMock())


@pytest.fixture()
def assets(legacy_client, gateway):
    return AssetsNamespace(legacy_client, gateway)


def test_move_to_a_chosen_step_sends_it_to_move_assets_to_step(assets, legacy_client, gateway):
    outcome = assets.move_to_next_step(asset_ids=["asset-1"], to_step_id="review-2")

    assert outcome == OUTCOME
    document, variables = gateway.graphql_client.execute.call_args.args
    assert "moveAssetsToStep(where: $where, stepId: $stepId)" in document
    assert variables == {"stepId": "review-2", "where": {"idIn": ["asset-1"]}}
    legacy_client.add_to_review.assert_not_called()


def test_move_to_a_chosen_step_sends_every_asset_in_one_call(assets, gateway):
    # More than a batch of asset actions: the server checks them all before moving any
    asset_ids = [f"asset-{index}" for index in range(150)]

    assets.move_to_next_step(asset_ids=asset_ids, to_step_id="review-2")

    gateway.graphql_client.execute.assert_called_once()
    _, variables = gateway.graphql_client.execute.call_args.args
    assert variables["where"] == {"idIn": asset_ids}


def test_move_to_a_chosen_step_refused_moves_none(assets, gateway):
    gateway.graphql_client.execute.side_effect = GraphQLError(
        "An asset cannot be moved to Team 1 · Review: no transition leads there from Team 1 · Label."
    )

    with pytest.raises(GraphQLError, match="no transition leads there"):
        assets.move_to_next_step(
            asset_ids=[f"asset-{index}" for index in range(150)], to_step_id="review-2"
        )
    gateway.graphql_client.execute.assert_called_once()


def test_move_without_a_step_is_unchanged(assets, legacy_client, gateway):
    legacy_client.add_to_review.return_value = OUTCOME

    outcome = assets.move_to_next_step(asset_id="asset-1")

    assert outcome == OUTCOME
    legacy_client.add_to_review.assert_called_once_with(
        asset_ids=["asset-1"], external_ids=None, project_id=""
    )
    gateway.graphql_client.execute.assert_not_called()


def test_move_to_a_chosen_step_explains_a_server_that_predates_it(assets, gateway):
    gateway.graphql_client.execute.side_effect = GraphQLError(
        'Cannot query field "moveAssetsToStep" on type "Mutation".'
    )

    with pytest.raises(GraphQLError, match=r"move_to_next_step\(to_step_id=...\) needs a version"):
        assets.move_to_next_step(asset_ids=["asset-1"], to_step_id="review-2")


def test_move_to_a_chosen_step_with_no_asset_does_nothing(assets, gateway):
    with pytest.warns(UserWarning):
        outcome = assets.move_to_next_step(asset_ids=[], to_step_id="review-2")

    assert outcome == {"succeeded": [], "declined": [], "failed": []}
    gateway.graphql_client.execute.assert_not_called()
