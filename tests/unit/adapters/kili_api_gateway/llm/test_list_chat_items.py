from kili.adapters.kili_api_gateway.kili_api_gateway import KiliAPIGateway


def test_every_chat_item_of_a_long_conversation_comes_in_one_call(mocker):
    chat_items = [{"id": f"item-{i}"} for i in range(150)]
    graphql_client = mocker.MagicMock()
    graphql_client.execute.return_value = {"data": chat_items}
    gateway = KiliAPIGateway(graphql_client=graphql_client, http_client=mocker.MagicMock())

    assert gateway.list_chat_items("asset", fields=("id",)) == chat_items
    graphql_client.execute.assert_called_once()
    assert graphql_client.execute.call_args.args[1] == {"where": {"assetId": "asset"}}
