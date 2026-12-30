# How plugins work

A plugin is Python code that you upload to Kili and activate on projects. Kili runs it when the
events it subscribes to happen in these projects: a label submitted, an asset skipped, a workflow
step changed… Use it to check labels against your business rules, merge consensus labels, or
automate any action of your own.

This page explains what a plugin is made of. To write one step by step, test it on your machine
and upload it, follow the [plugin development tutorial](plugins_development.md). The
[Plugins library](plugins_library.md) holds ready-to-use plugins, and the
[Plugins reference](../plugins.md) documents every class and method.

!!! tip
    [Webhooks](webhooks_example.md) receive the same events, on a web service that you host.

## The plugin file

A plugin is either:

- a single `.py` file;
- a folder with a `main.py` file at its root, which is the entrypoint of the plugin. `main.py` can
  import the other `.py` files of the folder, and the folder can hold a `requirements.txt` file
  listing the packages the plugin needs (not on on-premise deployments: see
  [below](#on-premise-deployments)).

```
plugin_folder
|__ main.py
|__ other_file.py
|__ requirements.txt
|
|___helpers
    |__ helper.py
```

The file (`main.py` for a folder) defines a class named `PluginHandler`, which inherits from
`PluginCore`:

```python
from kili_events import AssetSkippedEvent

from kili.plugins import PluginCore, on_kili_event


class PluginHandler(PluginCore):
    """Logs the assets skipped in the project."""

    @on_kili_event
    def log_skipped_asset(self, event: AssetSkippedEvent) -> None:
        self.logger.info(f"Asset {event.payload.asset_id} skipped by user {event.user_id}")
```

In its methods, the plugin can use:

- `self.kili`: a Kili client, to read and change the project;
- `self.project_id`: the ID of the project the event comes from;
- `self.logger`: a logger, whose messages appear in the logs of the plugin (`kili.get_plugin_logs`).

`PluginHandler` can define any other method, and the file any other function.

!!! note
    A run of a plugin can use up to 512 MB of memory, and is stopped after 60 seconds.

## Receiving events with `@on_kili_event`

Decorate a method of `PluginHandler` with `@on_kili_event`, and annotate its event parameter: the
annotation is the list of events the method receives. Kili calls the method with each of them,
parsed into its [`kili_events`](https://pypi.org/project/kili-events/) model, so its fields are
typed and your IDE completes them. The
[Kili events documentation](https://events-docs.kili-technology.com/latest/) lists every event,
with its model and its fields.

**The name of the method is free**: `check_label`, `on_skip` or `notify_my_team`, Kili only reads
the annotation.

The annotation is one of:

| Annotation | Receives | Example |
| --- | --- | --- |
| an event model | that event | `AssetSkippedEvent` |
| a family of events | every event of the family, including those Kili adds to it later | `AssetWorkflowEvent`: every `asset.workflow.…` event |
| a union of them | every event of each | `Union[AssetSkippedEvent, LabelWorkflowEvent]` |

The union can also be written `AssetWorkflowEvent | LabelWorkflowEvent`, as in `on_workflow`
below. `AnyEvent` receives every event. Events that share no family, such as every `….started` event, are received with a
union of their models or families.

```python
from kili_events import AssetSkippedEvent, AssetWorkflowEvent, LabelWorkflowEvent

from kili.plugins import PluginCore, on_kili_event


class PluginHandler(PluginCore):
    @on_kili_event
    def on_skip(self, event: AssetSkippedEvent) -> None:
        self.logger.info(f"Asset {event.payload.asset_id} skipped by {event.user_id}")

    @on_kili_event
    def on_workflow(self, event: AssetWorkflowEvent | LabelWorkflowEvent) -> None:
        self.logger.info(f"Received {event.event} on project {event.project_id}")
```

### What an event carries

An event carries its subject (`event.event`, for example `asset.skipped`), `organization_id`,
`project_id`, `user_id` (the user who acted) and `payload`, as its model declares them. It has no
event ID or timestamp.

The payload holds IDs, not the objects they name: read what you need with `self.kili`. For
example, to check every label submitted in the project:

```python
from kili_events import LabelWorkflowCreatedDefaultEvent

from kili.plugins import PluginCore, on_kili_event


class PluginHandler(PluginCore):
    @on_kili_event
    def check_label(self, event: LabelWorkflowCreatedDefaultEvent) -> None:
        label = self.kili.labels(
            project_id=self.project_id,
            label_id=event.payload.label_id,
            fields=["id", "jsonResponse"],
        )[0]
        if not label["jsonResponse"]:
            self.kili.send_back_to_queue(asset_ids=[event.payload.asset_id])
```

### Several methods

Every method whose annotation matches an event receives it, in the alphabetical order of their
names. When one of them raises, the others still run: its error is logged, and the run fails with
the first error.

### The events of the plugin's own actions

What the plugin does with `self.kili` produces events too, with the plugin's user as
`event.user_id`. A plugin that creates a label when it receives `LabelWorkflowCreatedDefaultEvent`
receives the event of that label as well. To ignore the events of its own actions, compare
`event.user_id` with the ID of the plugin's user:

```python
@on_kili_event
def merge_labels(self, event: LabelWorkflowCreatedDefaultEvent) -> None:
    if event.user_id == self.kili.get_current_user(fields=["id"])["id"]:
        return  # the label this plugin created
    ...
```

### What the upload checks

The upload reads your code without running it, so:

- the decorated methods are those of the `PluginHandler` class of the plugin file (of `main.py`
  for a folder), not the ones it inherits, and they are plain methods taking `self` and the event,
  not `async` ones;
- the annotation is made of names imported from `kili_events` when the class is defined (not under
  `if TYPE_CHECKING:`; with ruff, list `kili.plugins.on_kili_event` in
  `runtime-evaluated-decorators`), or a module-level alias of them. Anything else stops the upload
  with the reason;
- Kili never sends its system events to plugins, nor the events that belong to no project
  (`assetStorage.integration.…`): an annotation naming only those stops the upload;
- a plugin uses either `@on_kili_event` or the handlers: `on_custom_interface_click` (see
  [below](#custom-interface-clicks)) and the [deprecated handlers](#deprecated-handlers), not both.

### Events Kili adds later

A family is uploaded as the pattern of its folder (`asset.workflow.*`), so an event that Kili adds
to the family later reaches the plugin without changing its code. The method receives it once the
plugin runs with a version of `kili_events` that knows it. On Kili's cloud, the packages of a
plugin are installed when it is uploaded, so update the plugin (`kili.update_plugin`). On-premise,
they are those of the plugins runner. Until then, like any event its version of `kili_events` does
not know, the event is logged and skipped. An event that does not match its model is logged as an
error and skipped.

## Testing a plugin on your machine

`PluginHandler` is a regular class: create it with your Kili client and a project ID, and call
its method with an event. `parse_event` builds the event from the dictionary Kili sends:

```python
from kili_events import parse_event

from kili.client import Kili

kili = Kili()
plugin = PluginHandler(kili, "<PROJECT_ID>")

plugin.check_label(
    parse_event(
        {
            "event": "label.workflow.created.default",
            "organizationId": "<ORGANIZATION_ID>",
            "projectId": "<PROJECT_ID>",
            "userId": "<USER_ID>",
            "payload": {"assetId": "<ASSET_ID>", "labelId": "<LABEL_ID>", "externalId": ""},
        }
    )
)
```

## Uploading and activating a plugin

```python
kili.upload_plugin(plugin_path="./plugin_folder/", plugin_name="my_plugin")
kili.activate_plugin_on_project(plugin_name="my_plugin", project_id="<PROJECT_ID>")
```

The events a plugin receives are read from its annotations: upload it without `event_matcher`.
Kili builds the plugin in a few minutes, then runs it on the events of every project it is
activated on. Follow its runs with `kili.get_plugin_logs`, and change its code with
`kili.update_plugin`. The [Plugins reference](../plugins.md#queries) lists every method to manage
plugins.

## Custom interface clicks

A click on the button of a custom interface that runs the plugin is received by a handler rather
than an event: implement `on_custom_interface_click(self, label: dict, asset_id: str)` in
`PluginHandler`. A plugin with this handler cannot use `@on_kili_event`. The handler is in beta:
the [Plugins reference](../plugins.md) describes its parameters.

## Deprecated handlers

These handlers still run, but are deprecated:

| Deprecated handler | Called when |
| --- | --- |
| `on_submit(self, label: dict, asset_id: str)` | a default label is submitted |
| `on_review(self, label: dict, asset_id: str)` | a label is reviewed |
| `on_send_back_to_queue(self, asset_id: str)` | an asset is sent back to the labeling queue |

### Replacing `on_submit` and `on_review`

Receive the event of the label instead: annotate an `@on_kili_event` method with
`LabelWorkflowCreatedDefaultEvent` instead of `on_submit`, and with
`LabelWorkflowCreatedReviewEvent` instead of `on_review`.

Before:

```python
from kili.plugins import PluginCore


class PluginHandler(PluginCore):
    def on_submit(self, label: dict, asset_id: str) -> None:
        if not label["jsonResponse"]:
            self.kili.send_back_to_queue(asset_ids=[asset_id])
```

After:

```python
from kili_events import LabelWorkflowCreatedDefaultEvent

from kili.plugins import PluginCore, on_kili_event


class PluginHandler(PluginCore):
    @on_kili_event
    def check_label(self, event: LabelWorkflowCreatedDefaultEvent) -> None:
        label = self.kili.labels(
            project_id=self.project_id,
            label_id=event.payload.label_id,
            fields=["id", "jsonResponse"],
        )[0]
        if not label["jsonResponse"]:
            self.kili.send_back_to_queue(asset_ids=[event.payload.asset_id])
```

Three differences to keep in mind:

- the event carries the IDs of the label and its asset (`event.payload.label_id`,
  `event.payload.asset_id`), not the label: read the fields you need with `self.kili.labels`;
- `on_submit` and `on_review` are not called for the labels the plugin creates, the event is: see
  [The events of the plugin's own actions](#the-events-of-the-plugins-own-actions);
- upload the plugin again (`kili.update_plugin`), without `event_matcher`.

## On-premise deployments

Plugins work the same on on-premise deployments, with these exceptions:

1. A plugin cannot install packages with a `requirements.txt` file. It can use the packages of the
   plugins runner, which include `numpy`, `pandas`, `scikit-learn`, `opencv-python-headless`,
   `Pillow`, `requests`, `uuid` and `kili`.
2. Only the messages of `self.logger` are saved in the logs of the plugin, not those of `print`.
   To log from a function outside `PluginHandler`, pass it the logger:

    ```python
    from logging import Logger

    from kili_events import LabelWorkflowCreatedDefaultEvent

    from kili.plugins import PluginCore, on_kili_event


    def check_label(label_id: str, logger: Logger) -> None:
        logger.info(f"Checking label {label_id}")


    class PluginHandler(PluginCore):
        @on_kili_event
        def on_label(self, event: LabelWorkflowCreatedDefaultEvent) -> None:
            check_label(event.payload.label_id, self.logger)
    ```

3. `@on_kili_event` needs version 26.2.3 or later of `kili`, and `kili-events`, in the plugins
   runner. Until your plugins runner ships them, receive labels with `on_submit` and `on_review`.
