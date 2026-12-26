"""The plugins namespace, and its webhooks."""

import ast
import io
import logging
import textwrap
from datetime import datetime, timedelta, timezone
from typing import Optional
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
import requests
from typeguard import TypeCheckError

from kili.adapters.http_client import HttpClient
from kili.domain_api.common import plugin_source, plugin_upload
from kili.domain_api.common.plugin_source import find_event_subscriptions
from kili.domain_api.enums import LogType, PluginHandlerType
from kili.domain_api.fields import PluginFields, TagFields
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.models import Plugin
from kili.domain_api.plugins import (
    PluginBuildError,
    PluginCreationError,
    PluginLog,
    PluginStatus,
    PluginStillDeployingError,
)
from kili.domain_api.views import PluginView
from kili.exceptions import GraphQLError, NotFound
from kili.utils.logcontext import LogContext

UPLOAD_URL = "https://storage.test/plugins/archive.zip?signature=abc"

PLUGIN_ROW = {
    "id": "plugin-1",
    "name": "my_plugin",
    "projectIds": ["project-1"],
    "handlerTypes": ["onSubmit"],
    "eventMatcher": [],
    "organizationId": "organization-1",
    "createdAt": "2026-12-01T10:00:00.000Z",
    "updatedAt": "2026-12-02T10:00:00.000Z",
}

HANDLERS_PLUGIN = """
    from kili.plugins import PluginCore


    class PluginHandler(PluginCore):
        def on_submit(self, label, asset_id):
            pass

        def on_review(self, label, asset_id):
            pass
"""

SUBSCRIBED_PLUGIN = """
    from kili_events import AssetIssueEvent, AssetSkippedEvent, LabelWorkflowEvent

    from kili.plugins import PluginCore, on_kili_event


    def helper():
        pass


    class PluginHandler(PluginCore):
        @on_kili_event
        def on_skip(self, event: AssetSkippedEvent) -> None:
            pass

        @on_kili_event
        def on_issue_or_label(self, event: AssetIssueEvent | LabelWorkflowEvent) -> None:
            pass

        def not_subscribed(self):
            pass
"""

ON_EVENT_PLUGIN = """
    from kili.plugins import PluginCore


    class PluginHandler(PluginCore):
        def on_event(self, payload):
            pass
"""


def write_script(folder, source, name="main.py"):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(source), encoding="utf-8")
    return path


def subscriptions_of(source):
    return find_event_subscriptions(ast.parse(textwrap.dedent(source)))


@pytest.fixture()
def storage(kili):
    """The storage the archive of a plugin is uploaded to: it accepts every file."""
    http_client = Mock(spec=HttpClient)
    http_client.put.return_value = Mock(spec=requests.Response)
    kili.http_client = http_client
    return http_client


@pytest.fixture()
def sleeps(monkeypatch):
    """The waits of an upload, in seconds, its retries included: none is really slept."""
    slept = []
    monkeypatch.setattr(plugin_upload.time, "sleep", slept.append)
    return slept


def build(api, *statuses, update=False):
    """Make the API accept an upload, and answer the build's status with `statuses` in turn."""
    remaining = list(statuses)
    api.answer("generateUpdateUrl" if update else "createPlugin", UPLOAD_URL)
    api.answer("updatePluginRunner" if update else "createPluginRunner", "Runner launched !")
    api.answer("getPluginRunnerStatus", lambda _: remaining.pop(0))
    api.answer("listPlugins", [PLUGIN_ROW])


def uploaded_files(storage):
    """The files of the archive the storage received, by name."""
    with ZipFile(io.BytesIO(storage.put.call_args.kwargs["data"])) as archive:
        return {name: archive.read(name).decode() for name in archive.namelist()}


# list


def test_list_returns_the_plugins_with_the_default_fields(kili, api):
    api.answer(
        "listPlugins",
        [
            {
                "id": "plugin-1",
                "name": "my_plugin",
                "projectIds": ["project-1"],
                "createdAt": "2026-12-01T10:00:00.000Z",
                "updatedAt": "2026-12-02T10:00:00.000Z",
            }
        ],
    )

    plugins = kili.plugins.list()

    assert len(plugins) == 1
    plugin = plugins[0]
    assert isinstance(plugin, Plugin)
    assert (plugin.id, plugin.name, plugin.project_ids) == ("plugin-1", "my_plugin", ["project-1"])
    assert plugin.created_at == datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
    assert plugin.updated_at.day == 2
    with pytest.raises(FieldNotSelectedError, match="PluginFields.handler_types"):
        _ = plugin.handler_types
    assert api.documents_of("listPlugins") == [
        "query plugins {\n"
        "  listPlugins {\n"
        "    id\n"
        "    name\n"
        "    projectIds\n"
        "    createdAt\n"
        "    updatedAt\n"
        "  }\n"
        "}"
    ]
    assert api.root_fields == ["listPlugins"]


def test_list_fetches_the_fields_asked_for(kili, api):
    api.answer(
        "listPlugins",
        [{"name": "my_plugin", "handlerTypes": ["onSubmit", "onReview"], "eventMatcher": []}],
    )

    plugins = kili.plugins.list(
        fields=[PluginFields.name, PluginFields.handler_types, PluginFields.event_matcher]
    )

    assert plugins[0].handler_types == [PluginHandlerType.onSubmit, PluginHandlerType.onReview]
    assert plugins[0].event_matcher == []
    assert "    name\n    handlerTypes\n    eventMatcher\n" in api.documents_of("listPlugins")[0]


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api):
    class ActivatedPlugin(PluginView):
        name: str
        project_ids: Optional[list[str]]

    api.answer("listPlugins", [{"name": "my_plugin", "projectIds": None}])

    plugins = kili.plugins.list(view=ActivatedPlugin)

    assert plugins == [ActivatedPlugin(name="my_plugin", project_ids=None)]
    assert "{\n    name\n    projectIds\n  }" in api.documents_of("listPlugins")[0]


def test_list_refuses_fields_and_a_view_together(kili):
    class OnlyName(PluginView):
        name: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.plugins.list(fields=[PluginFields.name], view=OnlyName)


def test_list_refuses_no_field_at_all(kili):
    with pytest.raises(ValueError, match="`fields` is empty"):
        kili.plugins.list(fields=[])


@pytest.mark.parametrize("fields", [[TagFields.label], ["name"]], ids=["another object", "a name"])
def test_list_refuses_what_is_not_a_field_of_a_plugin(kili, fields):
    with pytest.raises(TypeCheckError):
        kili.plugins.list(fields=fields)


# status


@pytest.mark.parametrize("status", ["ACTIVE", "DEPLOYING", "FAILED", "UNKNOWN"])
def test_status_returns_where_the_build_is(kili, api, status):
    api.answer("getPluginRunnerStatus", status)

    assert kili.plugins.status("my_plugin") is PluginStatus[status]
    assert api.variables_of("getPluginRunnerStatus") == [{"name": "my_plugin"}]


def test_status_keeps_a_status_the_sdk_does_not_know(kili, api):
    api.answer("getPluginRunnerStatus", "QUEUED")

    status = kili.plugins.status("my_plugin")

    assert isinstance(status, PluginStatus)
    assert status == "QUEUED"


# logs


def test_logs_returns_the_log_lines(kili, api):
    api.answer(
        "getPluginLogs",
        [
            {
                "content": "Label submitted",
                "logType": "info",
                "createdAt": "2026-12-01T10:00:00.000Z",
                "pluginName": "my_plugin",
                "projectId": "project-1",
                "runId": "run-1",
                "metadata": {"assetId": "asset-1", "labelId": None},
            }
        ],
    )

    logs = kili.plugins.logs("project-1", "my_plugin")

    assert logs == [
        PluginLog(
            content="Label submitted",
            log_type=LogType.info,
            created_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc),
            plugin_name="my_plugin",
            project_id="project-1",
            run_id="run-1",
            asset_id="asset-1",
            label_id=None,
        )
    ]
    assert api.variables_of("getPluginLogs") == [
        {"data": {"projectId": "project-1", "pluginName": "my_plugin", "limit": 100, "skip": 0}}
    ]


def test_logs_asks_for_the_page_given(kili, api):
    api.answer("getPluginLogs", [])

    assert kili.plugins.logs("project-1", "my_plugin", limit=50, skip=150) == []

    assert api.variables_of("getPluginLogs")[0]["data"]["limit"] == 50
    assert api.variables_of("getPluginLogs")[0]["data"]["skip"] == 150


@pytest.mark.parametrize(
    "start_date",
    [
        datetime(2026, 1, 1, 12, 30),
        datetime(2026, 1, 1, 12, 30, tzinfo=timezone.utc),
        datetime(2026, 1, 1, 14, 30, tzinfo=timezone(timedelta(hours=2))),
    ],
    ids=["naive, read as UTC", "UTC", "another timezone"],
)
def test_logs_sends_the_start_date_in_utc(kili, api, start_date):
    api.answer("getPluginLogs", [])

    kili.plugins.logs("project-1", "my_plugin", start_date=start_date)

    assert api.variables_of("getPluginLogs")[0]["data"]["createdAt"] == "2026-01-01T12:30:00Z"


def test_logs_takes_its_page_and_its_date_by_name_only(kili):
    with pytest.raises(TypeError):
        kili.plugins.logs("project-1", "my_plugin", datetime(2026, 1, 1))


# build_errors


def test_build_errors_returns_the_lines_of_the_failed_builds(kili, api):
    api.answer(
        "getPluginBuildErrors",
        [
            {
                "content": "ModuleNotFoundError: No module named 'nump'",
                "logType": "error",
                "createdAt": "2026-12-01T10:00:00.000Z",
                "pluginName": "my_plugin",
            }
        ],
    )

    errors = kili.plugins.build_errors("my_plugin")

    assert errors == [
        PluginBuildError(
            content="ModuleNotFoundError: No module named 'nump'",
            log_type=LogType.error,
            created_at=datetime(2026, 12, 1, 10, tzinfo=timezone.utc),
            plugin_name="my_plugin",
        )
    ]
    assert api.variables_of("getPluginBuildErrors") == [
        {"data": {"pluginName": "my_plugin", "limit": 100, "skip": 0}}
    ]


def test_build_errors_sends_the_start_date_in_utc_and_the_page(kili, api):
    api.answer("getPluginBuildErrors", [])

    kili.plugins.build_errors("my_plugin", start_date=datetime(2026, 1, 1), limit=10, skip=20)

    assert api.variables_of("getPluginBuildErrors") == [
        {
            "data": {
                "pluginName": "my_plugin",
                "createdAt": "2026-01-01T00:00:00Z",
                "limit": 10,
                "skip": 20,
            }
        }
    ]


# activate, deactivate, delete


def test_activate_activates_the_plugin_on_the_project(kili, api):
    api.answer("activatePluginOnProject", "Plugin with name my_plugin successfully activated")

    assert kili.plugins.activate("my_plugin", "project-1") is None

    assert api.variables_of("activatePluginOnProject") == [
        {"where": {"pluginName": "my_plugin", "projectId": "project-1"}}
    ]


def test_activate_raises_what_the_api_refuses(kili, api):
    api.raise_on(
        "activatePluginOnProject", GraphQLError("Cannot activate an already activated plugin")
    )

    with pytest.raises(GraphQLError, match="already activated"):
        kili.plugins.activate("my_plugin", "project-1")


def test_deactivate_deactivates_the_plugin_on_the_project(kili, api):
    api.answer("deactivatePluginOnProject", 'Plugin with name "my_plugin" successfully deactivated')

    assert kili.plugins.deactivate(plugin_name="my_plugin", project_id="project-1") is None

    assert api.variables_of("deactivatePluginOnProject") == [
        {"where": {"pluginName": "my_plugin", "projectId": "project-1"}}
    ]


def test_delete_deletes_the_plugin(kili, api):
    api.answer("deletePlugin", 'Plugin with name "my_plugin" successfully deleted')

    assert kili.plugins.delete("my_plugin") is None

    assert api.variables_of("deletePlugin") == [{"where": {"pluginName": "my_plugin"}}]


# webhooks


def test_webhooks_create_creates_the_webhook_and_returns_it(kili, api):
    api.answer("createWebhook", "Webhook created")
    api.answer("listPlugins", [{**PLUGIN_ROW, "name": "another"}, {**PLUGIN_ROW, "name": "hook"}])

    webhook = kili.plugins.webhooks.create(
        "https://hook.test/kili",
        "hook",
        header="Bearer token",
        handler_types=[PluginHandlerType.onSubmit, PluginHandlerType.onReview],
    )

    assert isinstance(webhook, Plugin)
    assert (webhook.id, webhook.name) == ("plugin-1", "hook")
    assert webhook.handler_types == [PluginHandlerType.onSubmit]
    assert webhook.organization_id == "organization-1"
    assert api.variables_of("createWebhook") == [
        {
            "data": {
                "pluginName": "hook",
                "webhookUrl": "https://hook.test/kili",
                "header": "Bearer token",
                "handlerTypes": ["onSubmit", "onReview"],
            }
        }
    ]
    assert api.root_fields == ["createWebhook", "listPlugins"]


def test_webhooks_create_sends_only_what_is_given(kili, api):
    api.answer("createWebhook", "Webhook created")
    api.answer("listPlugins", [{**PLUGIN_ROW, "name": "hook"}])

    kili.plugins.webhooks.create("https://hook.test/kili", "hook")

    assert api.variables_of("createWebhook") == [
        {"data": {"pluginName": "hook", "webhookUrl": "https://hook.test/kili"}}
    ]


def test_webhooks_create_takes_one_action_or_one_pattern(kili, api):
    api.answer("createWebhook", "Webhook created")
    api.answer("listPlugins", [{**PLUGIN_ROW, "name": "hook"}])

    kili.plugins.webhooks.create(
        "https://hook.test/kili", "hook", handler_type=PluginHandlerType.onReview
    )
    kili.plugins.webhooks.create("https://hook.test/kili", "hook", event_pattern="asset.skipped")

    by_action, by_event = (variables["data"] for variables in api.variables_of("createWebhook"))
    assert by_action["handlerTypes"] == ["onReview"]
    assert "eventMatcher" not in by_action
    assert by_event["eventMatcher"] == ["asset.skipped"]
    assert "handlerTypes" not in by_event


@pytest.mark.parametrize("method", ["create", "update"])
@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            {
                "handler_type": PluginHandlerType.onReview,
                "handler_types": [PluginHandlerType.onSubmit],
            },
            "Give `handler_type` or `handler_types`: not both.",
        ),
        (
            {"event_pattern": "asset.skipped", "event_matcher": ["label.workflow.*"]},
            "Give `event_pattern` or `event_matcher`: not both.",
        ),
    ],
)
def test_a_webhook_refuses_one_action_or_pattern_given_with_several(
    kili, api, method, arguments, message
):
    with pytest.raises(ValueError, match=message):
        getattr(kili.plugins.webhooks, method)("https://hook.test/kili", "hook", **arguments)

    assert api.requests == []


@pytest.mark.parametrize("method", ["create", "update"])
def test_a_plugin_refuses_one_pattern_given_with_several(kili, api, tmp_path, method):
    script = write_script(tmp_path, HANDLERS_PLUGIN)

    with pytest.raises(ValueError, match="Give `event_pattern` or `event_matcher`: not both."):
        getattr(kili.plugins, method)(
            script, "my_plugin", event_pattern="asset.skipped", event_matcher=["label.*"]
        )

    assert api.requests == []


def test_a_webhook_never_holds_its_header(kili, api):
    api.answer("createWebhook", "Webhook created")
    api.answer("listPlugins", [{**PLUGIN_ROW, "name": "hook", "header": "Bearer token"}])

    webhook = kili.plugins.webhooks.create("https://hook.test/kili", "hook", header="Bearer token")

    assert "header" not in api.documents_of("listPlugins")[0]
    assert "Bearer token" not in repr(webhook)


@pytest.mark.parametrize(
    ("webhook_url", "plugin_name", "message"),
    [
        ("", "hook", "`webhook_url` is empty"),
        ("https://hook.test/kili", "", "`plugin_name` is empty"),
    ],
)
def test_webhooks_create_refuses_an_empty_url_or_name(kili, api, webhook_url, plugin_name, message):
    with pytest.raises(ValueError, match=message):
        kili.plugins.webhooks.create(webhook_url, plugin_name)

    assert api.requests == []


def test_webhooks_create_refuses_an_action_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.plugins.webhooks.create("https://hook.test/kili", "hook", handler_type="onSubmit")


def test_webhooks_create_raises_what_the_api_refuses(kili, api):
    api.raise_on("createWebhook", GraphQLError("an entity Plugin already exists"))

    with pytest.raises(GraphQLError, match="already exists"):
        kili.plugins.webhooks.create("https://hook.test/kili", "hook")

    assert api.root_fields == ["createWebhook"]


def test_a_webhook_that_cannot_be_read_back_is_not_found(kili, api):
    api.answer("createWebhook", "Webhook created")
    api.answer("listPlugins", [])

    with pytest.raises(NotFound, match="plugin of name hook"):
        kili.plugins.webhooks.create("https://hook.test/kili", "hook")


def test_webhooks_update_updates_the_webhook_and_returns_it(kili, api):
    api.answer("updateWebhook", "Webhook updated")
    api.answer("listPlugins", [{**PLUGIN_ROW, "name": "hook", "eventMatcher": ["asset.skipped"]}])

    webhook = kili.plugins.webhooks.update(
        "https://new-hook.test/kili",
        "hook",
        new_header="Bearer new-token",
        event_matcher=["asset.skipped"],
    )

    assert (webhook.name, webhook.event_matcher) == ("hook", ["asset.skipped"])
    assert api.variables_of("updateWebhook") == [
        {
            "data": {
                "pluginName": "hook",
                "webhookUrl": "https://new-hook.test/kili",
                "header": "Bearer new-token",
                "eventMatcher": ["asset.skipped"],
            }
        }
    ]


def test_webhooks_update_takes_one_action_or_one_pattern(kili, api):
    api.answer("updateWebhook", "Webhook updated")
    api.answer("listPlugins", [{**PLUGIN_ROW, "name": "hook"}])

    kili.plugins.webhooks.update(
        "https://hook.test/kili", "hook", handler_type=PluginHandlerType.onSubmit
    )
    kili.plugins.webhooks.update("https://hook.test/kili", "hook", event_pattern="asset.*")

    assert [variables["data"] for variables in api.variables_of("updateWebhook")] == [
        {
            "pluginName": "hook",
            "webhookUrl": "https://hook.test/kili",
            "handlerTypes": ["onSubmit"],
        },
        {"pluginName": "hook", "webhookUrl": "https://hook.test/kili", "eventMatcher": ["asset.*"]},
    ]


@pytest.mark.parametrize(
    ("webhook_url", "plugin_name", "message"),
    [
        ("", "hook", "`new_webhook_url` is empty"),
        ("https://hook.test/kili", "", "`plugin_name` is empty"),
    ],
)
def test_webhooks_update_refuses_an_empty_url_or_name(kili, api, webhook_url, plugin_name, message):
    with pytest.raises(ValueError, match=message):
        kili.plugins.webhooks.update(webhook_url, plugin_name)

    assert api.requests == []


def test_the_webhooks_namespace_is_built_once_and_named_in_the_requests(kili, api):
    api.answer("updateWebhook", "Webhook updated")
    api.answer("listPlugins", [{**PLUGIN_ROW, "name": "hook"}])

    kili.plugins.webhooks.update("https://hook.test/kili", "hook")

    assert kili.plugins.webhooks is kili.plugins.webhooks
    assert LogContext()["kili-client-method-name"] == "plugins.webhooks.update"


def test_calling_a_namespace_lists_its_methods(kili):
    with pytest.warns(DeprecationWarning), pytest.raises(
        TypeError, match=r"kili\.plugins\.build_errors\(\)"
    ):
        kili.plugins()
    with pytest.warns(DeprecationWarning), pytest.raises(
        TypeError, match=r"kili\.plugins\.webhooks\.create\(\)"
    ):
        kili.plugins.webhooks()


# create


def test_create_uploads_the_folder_has_it_built_and_returns_the_plugin(
    kili, api, storage, sleeps, tmp_path
):
    folder = tmp_path / "my_plugin"
    write_script(folder, HANDLERS_PLUGIN)
    write_script(folder, "VALUE = 1\n", "sub_folder/helpers.py")
    (folder / "requirements.txt").write_bytes(b"numpy\n")
    (folder / "notes.md").write_text("not sent", encoding="utf-8")
    build(api, "DEPLOYING", "DEPLOYING", "ACTIVE")

    plugin = kili.plugins.create(str(folder))

    assert isinstance(plugin, Plugin)
    assert (plugin.id, plugin.name) == ("plugin-1", "my_plugin")
    assert plugin.handler_types == [PluginHandlerType.onSubmit]
    assert api.root_fields == [
        "createPlugin",
        "createPluginRunner",
        "getPluginRunnerStatus",
        "getPluginRunnerStatus",
        "getPluginRunnerStatus",
        "listPlugins",
    ]
    assert api.variables_of("createPlugin") == [{"data": {"pluginName": "my_plugin"}}]
    assert api.variables_of("createPluginRunner") == [
        {"data": {"pluginName": "my_plugin", "handlerTypes": ["onSubmit", "onReview"]}}
    ]
    assert api.variables_of("getPluginRunnerStatus") == [{"name": "my_plugin"}] * 3
    assert sleeps == [15, 15, 15]
    files = uploaded_files(storage)
    assert sorted(files) == ["main.py", "requirements.txt", "sub_folder/helpers.py"]
    assert files["requirements.txt"] == "numpy\n"
    assert "class PluginHandler" in files["main.py"]
    storage.put.assert_called_once()
    assert storage.put.call_args.args == (UPLOAD_URL,)
    assert storage.put.call_args.kwargs["headers"] == {"Content-type": "application/zip"}


def test_create_uploads_a_single_script_as_main_py(kili, api, storage, sleeps, tmp_path):
    script = write_script(tmp_path, HANDLERS_PLUGIN, "label_checker.py")
    build(api, "ACTIVE")
    api.answer("listPlugins", [{**PLUGIN_ROW, "name": "label_checker.py"}])

    plugin = kili.plugins.create(script)

    assert plugin.name == "label_checker.py"
    assert list(uploaded_files(storage)) == ["main.py"]
    # without a name, the plugin bears the one of its file
    assert api.variables_of("createPlugin") == [{"data": {"pluginName": "label_checker.py"}}]
    assert sleeps == [15]


def test_create_names_the_plugin_as_asked(kili, api, storage, sleeps, tmp_path):
    build(api, "ACTIVE")
    api.answer("listPlugins", [{**PLUGIN_ROW, "name": "checker"}])

    plugin = kili.plugins.create(write_script(tmp_path, HANDLERS_PLUGIN), "checker")

    assert plugin.name == "checker"
    assert api.variables_of("createPlugin") == [{"data": {"pluginName": "checker"}}]
    assert api.variables_of("createPluginRunner")[0]["data"]["pluginName"] == "checker"
    assert api.variables_of("getPluginRunnerStatus") == [{"name": "checker"}]


def test_create_sends_the_events_of_the_annotations_as_event_matcher(
    kili, api, storage, sleeps, tmp_path
):
    build(api, "ACTIVE")

    kili.plugins.create(write_script(tmp_path, SUBSCRIBED_PLUGIN), "my_plugin")

    assert api.variables_of("createPluginRunner") == [
        {
            "data": {
                "pluginName": "my_plugin",
                "eventMatcher": ["asset.issue.*", "asset.skipped", "label.workflow.*"],
            }
        }
    ]


@pytest.mark.parametrize(
    "events",
    [{"event_matcher": ["asset.*", "label.*"]}, {"event_pattern": "asset.*"}],
    ids=["event_matcher", "event_pattern"],
)
def test_create_sends_the_event_matcher_of_an_on_event_plugin_and_warns_it_is_deprecated(
    kili, api, storage, sleeps, tmp_path, caplog, events
):
    build(api, "ACTIVE")

    with caplog.at_level(logging.WARNING, logger=plugin_source.logger.name):
        kili.plugins.create(write_script(tmp_path, ON_EVENT_PLUGIN), "my_plugin", **events)

    expected = events.get("event_matcher") or [events["event_pattern"]]
    assert api.variables_of("createPluginRunner") == [
        {"data": {"pluginName": "my_plugin", "eventMatcher": expected}}
    ]
    assert "Overriding on_event is deprecated" in caplog.text


def test_create_reads_an_empty_event_matcher_as_none(kili, api, storage, sleeps, tmp_path):
    build(api, "ACTIVE")

    kili.plugins.create(write_script(tmp_path, HANDLERS_PLUGIN), "my_plugin", event_matcher=[])

    assert api.variables_of("createPluginRunner") == [
        {"data": {"pluginName": "my_plugin", "handlerTypes": ["onSubmit", "onReview"]}}
    ]


def test_create_uploads_to_the_url_without_its_file_id_and_as_a_block_blob_on_azure(
    kili, api, storage, sleeps, tmp_path
):
    build(api, "ACTIVE")
    api.answer("createPlugin", "https://account.blob.core.windows.net/plugins/a.zip?sig=abc&id=1")

    kili.plugins.create(write_script(tmp_path, HANDLERS_PLUGIN), "my_plugin")

    assert storage.put.call_args.args == (
        "https://account.blob.core.windows.net/plugins/a.zip?sig=abc",
    )
    assert storage.put.call_args.kwargs["headers"] == {
        "Content-type": "application/zip",
        "x-ms-blob-type": "BlockBlob",
    }


def test_create_raises_when_the_build_fails(kili, api, storage, sleeps, tmp_path):
    build(api, "DEPLOYING", "FAILED")

    with pytest.raises(PluginCreationError, match=r"kili\.plugins\.build_errors") as raised:
        kili.plugins.create(write_script(tmp_path, HANDLERS_PLUGIN), "my_plugin")

    assert not isinstance(raised.value, PluginStillDeployingError)
    assert 'plugin_name="my_plugin"' in str(raised.value)
    assert sleeps == [15, 15]
    assert "listPlugins" not in api.root_fields


def test_create_stops_waiting_for_the_build_after_five_minutes(
    kili, api, storage, sleeps, tmp_path
):
    build(api, *["DEPLOYING"] * 20)

    with pytest.raises(PluginStillDeployingError, match=r'kili\.plugins\.status\("my_plugin"\)'):
        kili.plugins.create(write_script(tmp_path, HANDLERS_PLUGIN), "my_plugin")

    assert sleeps == [15] * 20
    assert sum(sleeps) == 300
    assert len(api.variables_of("getPluginRunnerStatus")) == 20


def test_a_build_that_is_still_going_on_is_a_plugin_creation_error():
    assert issubclass(PluginStillDeployingError, PluginCreationError)


def test_create_does_not_have_a_plugin_built_whose_archive_the_storage_refuses(
    kili, api, storage, sleeps, tmp_path
):
    build(api, "ACTIVE")
    refused = Mock(spec=requests.Response)
    refused.raise_for_status.side_effect = requests.HTTPError("403 Client Error: Forbidden")
    storage.put.return_value = refused

    with pytest.raises(requests.HTTPError, match="403"):
        kili.plugins.create(write_script(tmp_path, HANDLERS_PLUGIN), "my_plugin")

    assert storage.put.call_count == 3
    assert api.root_fields == ["createPlugin"]


def test_create_raises_what_the_api_refuses_and_uploads_nothing(
    kili, api, storage, sleeps, tmp_path
):
    api.raise_on("createPlugin", GraphQLError("an entity Plugin already exists with value"))

    with pytest.raises(GraphQLError, match="already exists"):
        kili.plugins.create(write_script(tmp_path, HANDLERS_PLUGIN), "my_plugin")

    storage.put.assert_not_called()
    assert sleeps == []


def refused_plugins(tmp_path):
    """Plugins the upload refuses, by what is wrong: (path, event_matcher, error, message)."""
    cases = {}

    cases["no such path"] = (
        tmp_path / "nowhere",
        None,
        FileNotFoundError,
        "The provided path '.*nowhere' is neither a directory nor a file. The absolute path is",
    )

    folder = tmp_path / "no_main"
    write_script(folder, HANDLERS_PLUGIN, "plugin.py")
    cases["a folder without main.py"] = (
        folder,
        None,
        FileNotFoundError,
        "No main.py file in the provided folder: .*no_main",
    )

    folder = tmp_path / "no_class_in_folder"
    write_script(folder, 'print("hello world")')
    cases["a main.py without PluginHandler"] = (
        folder,
        None,
        ValueError,
        "PluginHandler class is not present in your main.py file.",
    )

    cases["a script without PluginHandler"] = (
        write_script(tmp_path, 'print("hello world")', "no_class.py"),
        None,
        ValueError,
        "PluginHandler class is not present in your plugin file.",
    )

    cases["not a Python file"] = (
        write_script(tmp_path, HANDLERS_PLUGIN, "plugin.txt"),
        None,
        ValueError,
        "Wrong file format.",
    )

    cases["a PluginHandler nothing calls"] = (
        write_script(
            tmp_path,
            """
            class PluginHandler:
                def helper(self):
                    pass
            """,
            "no_handler.py",
        ),
        None,
        ValueError,
        "PluginHandler has no handler, so the plugin would never run",
    )

    cases["on_event without event_matcher"] = (
        write_script(tmp_path, ON_EVENT_PLUGIN, "on_event.py"),
        None,
        ValueError,
        "Event matcher is required for plugins with on_event method.",
    )

    cases["handlers with an event_matcher"] = (
        write_script(tmp_path, HANDLERS_PLUGIN, "handlers.py"),
        ["asset.*"],
        ValueError,
        "Cannot have both handler types and event matcher.",
    )

    cases["decorators beside a handler"] = (
        write_script(
            tmp_path,
            SUBSCRIBED_PLUGIN
            + "\n        def on_submit(self, label, asset_id):\n            pass\n",
            "both.py",
        ),
        None,
        ValueError,
        "either implements on_submit, .* or subscribes to events with @on_kili_event: not both",
    )

    cases["decorators beside on_event"] = (
        write_script(
            tmp_path,
            SUBSCRIBED_PLUGIN + "\n        def on_event(self, payload):\n            pass\n",
            "decorators_and_on_event.py",
        ),
        None,
        ValueError,
        "on_event would stop the events .*: remove it from PluginHandler",
    )

    cases["decorators with an event_matcher"] = (
        write_script(tmp_path, SUBSCRIBED_PLUGIN, "decorators.py"),
        ["asset.*"],
        ValueError,
        "upload without event_matcher",
    )

    cases["a decorated method that cannot be subscribed"] = (
        write_script(
            tmp_path,
            """
            from kili.plugins import PluginCore, on_kili_event


            class PluginHandler(PluginCore):
                @on_kili_event
                def on_something(self, event: dict):
                    pass
            """,
            "unreadable.py",
        ),
        None,
        ValueError,
        "PluginHandler.on_something: 'dict' is not a kili_events name",
    )

    cases["a main.py that does not compile"] = (
        write_script(tmp_path / "broken_main", "class PluginHandler:\n  def on_submit(self:\n"),
        None,
        SyntaxError,
        None,
    )

    folder = tmp_path / "broken_helper"
    write_script(folder, HANDLERS_PLUGIN)
    write_script(folder, "def broken(:\n", "helpers.py")
    cases["another script that does not compile"] = (folder, None, SyntaxError, None)

    return cases


REFUSED_PLUGINS = [
    "no such path",
    "a folder without main.py",
    "a main.py without PluginHandler",
    "a script without PluginHandler",
    "not a Python file",
    "a PluginHandler nothing calls",
    "on_event without event_matcher",
    "handlers with an event_matcher",
    "decorators beside a handler",
    "decorators beside on_event",
    "decorators with an event_matcher",
    "a decorated method that cannot be subscribed",
    "a main.py that does not compile",
    "another script that does not compile",
]


@pytest.mark.parametrize("update", [False, True], ids=["create", "update"])
@pytest.mark.parametrize("case", REFUSED_PLUGINS)
def test_a_plugin_that_cannot_run_is_refused_before_any_request(
    kili, api, storage, sleeps, tmp_path, case, update
):
    cases = refused_plugins(tmp_path)
    assert sorted(cases) == sorted(REFUSED_PLUGINS)
    path, event_matcher, error, message = cases[case]
    if path.name == "main.py":
        path = path.parent

    with pytest.raises(error, match=message):
        if update:
            kili.plugins.update(path, "my_plugin", event_matcher=event_matcher)
        else:
            kili.plugins.create(path, "my_plugin", event_matcher=event_matcher)

    assert api.requests == []
    storage.put.assert_not_called()
    assert sleeps == []


def test_an_empty_path_is_not_read_as_the_current_folder(kili, api, storage):
    with pytest.raises(ValueError, match="`plugin_path` is empty"):
        kili.plugins.create("")
    with pytest.raises(ValueError, match="`plugin_path` is empty"):
        kili.plugins.update("", "my_plugin")

    assert api.requests == []


# update


def test_update_uploads_the_new_code_has_it_built_and_returns_the_plugin(
    kili, api, storage, sleeps, tmp_path
):
    folder = tmp_path / "new_code"
    write_script(folder, SUBSCRIBED_PLUGIN)
    build(api, "DEPLOYING", "ACTIVE", update=True)

    plugin = kili.plugins.update(str(folder), "my_plugin")

    assert (plugin.id, plugin.name, plugin.project_ids) == ("plugin-1", "my_plugin", ["project-1"])
    assert api.root_fields == [
        "generateUpdateUrl",
        "updatePluginRunner",
        "getPluginRunnerStatus",
        "getPluginRunnerStatus",
        "listPlugins",
    ]
    assert api.variables_of("generateUpdateUrl") == [{"data": {"pluginName": "my_plugin"}}]
    assert api.variables_of("updatePluginRunner") == [
        {
            "data": {
                "pluginName": "my_plugin",
                "eventMatcher": ["asset.issue.*", "asset.skipped", "label.workflow.*"],
            }
        }
    ]
    assert list(uploaded_files(storage)) == ["main.py"]
    assert storage.put.call_args.args == (UPLOAD_URL,)
    assert sleeps == [15, 15]


def test_update_takes_one_pattern(kili, api, storage, sleeps, tmp_path):
    build(api, "ACTIVE", update=True)

    kili.plugins.update(
        write_script(tmp_path, ON_EVENT_PLUGIN), "my_plugin", event_pattern="label.workflow.*"
    )

    assert api.variables_of("updatePluginRunner") == [
        {"data": {"pluginName": "my_plugin", "eventMatcher": ["label.workflow.*"]}}
    ]


def test_update_refuses_an_empty_name(kili, api, storage, tmp_path):
    with pytest.raises(ValueError, match="`plugin_name` is empty"):
        kili.plugins.update(write_script(tmp_path, HANDLERS_PLUGIN), "")

    assert api.requests == []


def test_update_raises_when_the_build_fails_or_goes_on(kili, api, storage, sleeps, tmp_path):
    script = write_script(tmp_path, HANDLERS_PLUGIN)

    build(api, "FAILED", update=True)
    with pytest.raises(PluginCreationError, match="There was some error"):
        kili.plugins.update(script, "my_plugin")

    build(api, *["DEPLOYING"] * 20, update=True)
    with pytest.raises(PluginStillDeployingError):
        kili.plugins.update(script, "my_plugin")


def test_an_upload_is_named_in_the_headers_of_its_requests(kili, api, storage, sleeps, tmp_path):
    build(api, "ACTIVE")

    kili.plugins.create(write_script(tmp_path, HANDLERS_PLUGIN), "my_plugin")

    assert LogContext()["kili-client-method-name"] == "plugins.create"


# the events a plugin subscribes to, read from its code


def test_the_events_are_read_from_the_annotations_a_model_as_its_subject_a_family_as_its_pattern():
    assert subscriptions_of(SUBSCRIBED_PLUGIN) == {
        "on_skip": ["asset.skipped"],
        "on_issue_or_label": ["asset.issue.*", "label.workflow.*"],
    }


def test_the_events_follow_import_aliases_and_every_way_to_write_a_union():
    subscriptions = subscriptions_of(
        """
        from __future__ import annotations

        import typing
        import kili_events as ke
        from typing import Union as U
        from kili_events import AssetSkippedEvent as Skipped, AssetUnskippedEvent
        from kili import plugins
        from kili.plugins import PluginCore, on_kili_event as subscribe

        SkipEvents = U[Skipped, AssetUnskippedEvent]


        class PluginHandler(PluginCore):
            @subscribe
            def on_skip(self, event: Skipped):
                pass

            @plugins.on_kili_event
            def on_unskip(self, event: ke.AssetUnskippedEvent):
                pass

            @subscribe
            def on_either(self, event: typing.Union[Skipped, "ke.LabelWorkflowEvent"]):
                pass

            @subscribe
            def on_alias(self, event: SkipEvents):
                pass
        """
    )

    assert subscriptions == {
        "on_skip": ["asset.skipped"],
        "on_unskip": ["asset.unskipped"],
        "on_either": ["asset.skipped", "label.workflow.*"],
        "on_alias": ["asset.skipped", "asset.unskipped"],
    }


def test_any_event_is_sent_as_the_top_level_families():
    patterns = subscriptions_of(
        """
        from kili_events import AnyEvent
        from kili.plugins import PluginCore, on_kili_event


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_anything(self, event: AnyEvent):
                pass
        """
    )["on_anything"]

    assert {"asset.*", "label.*", "project.*"} <= set(patterns)
    assert all(pattern.count(".") == 1 and pattern.endswith(".*") for pattern in patterns)


@pytest.mark.parametrize(
    ("decorator", "signature", "message"),
    [
        (
            "@on_kili_event(AssetSkippedEvent)",
            "def on_something(self, event: AssetSkippedEvent):",
            "takes no arguments",
        ),
        (
            '@on_kili_event("asset.*")',
            "def on_something(self, event: AssetSkippedEvent):",
            "takes no arguments",
        ),
        (
            "@on_kili_event()",
            "def on_something(self, event: AssetSkippedEvent):",
            "takes no arguments",
        ),
        ("@on_kili_event", "def on_something(self, event):", "annotate the event parameter"),
        (
            "@on_kili_event",
            "def on_something(self, event: dict):",
            "'dict' is not a kili_events name",
        ),
        (
            "@on_kili_event",
            "def on_something(self, event: MY_EVENTS):",
            "is not a kili_events name",
        ),
        (
            "@on_kili_event",
            "def on_something(self, event: Optional[AssetSkippedEvent]):",
            "is not a kili_events name",
        ),
        (
            "@on_kili_event",
            "def on_something(self, event: KiliEvent):",
            "'KiliEvent' is not a kili_events model",
        ),
        ("@on_kili_event", "def on_something(self):", "takes self and the event"),
        (
            "@on_kili_event",
            "def on_something(self, event: AssetSkippedEvent, other):",
            "takes self and the event",
        ),
        (
            "@on_kili_event",
            "async def on_something(self, event: AssetSkippedEvent):",
            "async",
        ),
    ],
    ids=[
        "a model argument",
        "a pattern argument",
        "parentheses",
        "no annotation",
        "not from kili_events",
        "a module constant",
        "Optional",
        "KiliEvent",
        "no event parameter",
        "two parameters",
        "async",
    ],
)
def test_a_method_whose_events_cannot_be_read_or_that_would_never_fire_is_refused(
    decorator, signature, message
):
    source = f"""
        from typing import Optional

        from kili_events import AssetSkippedEvent, KiliEvent
        from kili.plugins import PluginCore, on_kili_event

        MY_EVENTS = ["asset.skipped"]


        class PluginHandler(PluginCore):
            {decorator}
            {signature}
                pass
        """

    with pytest.raises(ValueError, match=f"PluginHandler.on_something: .*{message}"):
        subscriptions_of(source)


@pytest.mark.parametrize(
    "annotation",
    [
        "AssetAnalyticsLabelMetricEvent",
        "AssetStorageIntegrationEvent",
        "LabelAnalyticsMetricsSaveStartedEvent",
    ],
    ids=["a family of system events", "a family of events of no project", "a system event"],
)
def test_the_events_plugins_never_receive_are_refused(annotation):
    source = f"""
        from kili_events import *
        from kili.plugins import PluginCore, on_kili_event


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_something(self, event: {annotation}):
                pass
        """

    with pytest.raises(ValueError, match=f"Kili never sends {annotation} to plugins"):
        subscriptions_of(source)


def test_the_events_follow_star_imports():
    subscriptions = subscriptions_of(
        """
        from kili_events import *
        from kili.plugins import *


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_skip(self, event: AssetSkippedEvent):
                pass
        """
    )

    assert subscriptions == {"on_skip": ["asset.skipped"]}


def test_inherited_handlers_are_warned_of(caplog):
    with caplog.at_level(logging.WARNING, logger=plugin_source.logger.name):
        subscriptions_of(
            """
            from kili_events import AssetSkippedEvent

            from kili.plugins import PluginCore, on_kili_event
            from helpers import MyBase


            class PluginHandler(MyBase):
                @on_kili_event
                def on_skip(self, event: AssetSkippedEvent):
                    pass
            """
        )

    assert "PluginHandler inherits from MyBase" in caplog.text
    assert "the @on_kili_event methods of PluginHandler only" in caplog.text


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("", "E = AssetSkippedEvent"),
        ("if TYPE_CHECKING:\n            E = AssetSkippedEvent", ""),
        ("def helper():\n            E = AssetSkippedEvent", ""),
    ],
    ids=["an alias bound after the class", "under TYPE_CHECKING", "in a function"],
)
def test_only_what_is_bound_when_the_class_is_defined_is_read(before, after):
    # the methods are decorated when the class is defined: a name bound later, or never at
    # runtime, fails to resolve then
    source = f"""
        from __future__ import annotations

        from typing import TYPE_CHECKING

        from kili_events import AssetSkippedEvent
        from kili.plugins import PluginCore, on_kili_event

        {before}


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_something(self, event: E):
                pass

        {after}
        """

    with pytest.raises(ValueError, match="'E' is not a kili_events name"):
        subscriptions_of(source)


def test_the_events_are_read_through_imports_in_try_blocks_and_annotated_aliases():
    subscriptions = subscriptions_of(
        """
        from typing import Union

        from typing_extensions import TypeAlias

        try:
            from kili_events import AssetSkippedEvent, AssetUnskippedEvent
        except ImportError:
            raise

        from kili.plugins import PluginCore, on_kili_event

        SkipEvents: TypeAlias = Union[AssetSkippedEvent, AssetUnskippedEvent]


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_something(self, event: SkipEvents):
                pass
        """
    )

    assert subscriptions == {"on_something": ["asset.skipped", "asset.unskipped"]}


def test_an_import_that_rebinds_an_alias_is_followed():
    subscriptions = subscriptions_of(
        """
        from kili_events import AssetSkippedEvent

        AssetUnskippedEvent = AssetSkippedEvent

        from kili_events import AssetUnskippedEvent
        from kili.plugins import PluginCore, on_kili_event


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_unskip(self, event: AssetUnskippedEvent):
                pass
        """
    )

    assert subscriptions == {"on_unskip": ["asset.unskipped"]}


def test_a_family_of_one_event_is_sent_as_the_pattern_of_its_folder():
    # the family of a folder holding one event is that event's model: the name says which
    subscriptions = subscriptions_of(
        """
        from kili_events import (
            ProjectWorkflowBulkActionPrioritizeEvent,
            ProjectWorkflowBulkActionPrioritizeStartedEvent,
        )
        from kili.plugins import PluginCore, on_kili_event


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_family(self, event: ProjectWorkflowBulkActionPrioritizeEvent):
                pass

            @on_kili_event
            def on_model(self, event: ProjectWorkflowBulkActionPrioritizeStartedEvent):
                pass
        """
    )

    assert subscriptions == {
        "on_family": ["project.workflow.bulkAction.prioritize.*"],
        "on_model": ["project.workflow.bulkAction.prioritize.started"],
    }


def test_an_import_from_a_module_of_kili_events_is_read():
    subscriptions = subscriptions_of(
        """
        from kili_events.AssetSkippedEvent import AssetSkippedEvent
        from kili.plugins import PluginCore, on_kili_event


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_skip(self, event: AssetSkippedEvent):
                pass
        """
    )

    assert subscriptions == {"on_skip": ["asset.skipped"]}


def test_an_import_under_type_checking_is_said_not_to_count():
    source = """
        from __future__ import annotations

        from typing import TYPE_CHECKING

        from kili.plugins import PluginCore, on_kili_event

        if TYPE_CHECKING:
            from kili_events import AssetSkippedEvent


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_skip(self, event: AssetSkippedEvent):
                pass
        """

    with pytest.raises(ValueError, match="imported under `if TYPE_CHECKING:` only"):
        subscriptions_of(source)


@pytest.mark.parametrize("other", ["@staticmethod", "@functools.lru_cache"])
def test_another_decorator_beside_on_kili_event_is_refused(other):
    source = f"""
        import functools

        from kili_events import AssetSkippedEvent
        from kili.plugins import PluginCore, on_kili_event


        class PluginHandler(PluginCore):
            {other}
            @on_kili_event
            def on_skip(self, event: AssetSkippedEvent):
                pass
        """

    with pytest.raises(ValueError, match="is the only decorator"):
        subscriptions_of(source)


def test_only_the_annotation_of_the_event_is_read():
    # the return annotation names what the import never binds: the upload ignores it, like the
    # decorator, which resolves the event's annotation alone
    subscriptions = subscriptions_of(
        """
        from __future__ import annotations

        from typing import TYPE_CHECKING

        from kili_events import AssetSkippedEvent
        from kili.plugins import PluginCore, on_kili_event

        if TYPE_CHECKING:
            from reports import Report


        class PluginHandler(PluginCore):
            @on_kili_event
            def on_skip(self: PluginHandler, event: AssetSkippedEvent = None) -> Report:
                pass
        """
    )

    assert subscriptions == {"on_skip": ["asset.skipped"]}


def test_a_commented_handler_is_not_a_handler(kili, api, storage, sleeps, tmp_path):
    build(api, "ACTIVE")
    script = write_script(
        tmp_path,
        """
        class PluginHandler:
            def on_submit(self, label, asset_id):
                pass

            # def on_review(self, label, asset_id):
            #     pass
        """,
    )

    kili.plugins.create(script, "my_plugin")

    assert api.variables_of("createPluginRunner")[0]["data"]["handlerTypes"] == ["onSubmit"]


def test_every_action_a_plugin_implements_is_sent(kili, api, storage, sleeps, tmp_path):
    build(api, "ACTIVE")
    script = write_script(
        tmp_path,
        """
        class PluginHandler:
            def on_send_back_to_queue(self, asset_id):
                pass

            def on_custom_interface_click(self, label, asset_id):
                pass

            def on_review(self, label, asset_id):
                pass

            def on_submit(self, label, asset_id):
                pass
        """,
    )

    kili.plugins.create(script, "my_plugin")

    assert api.variables_of("createPluginRunner")[0]["data"]["handlerTypes"] == [
        "onSendBackToQueue",
        "onCustomInterfaceClick",
        "onReview",
        "onSubmit",
    ]
