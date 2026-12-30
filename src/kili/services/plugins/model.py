"""Develop Plugins for Kili."""

import logging
from typing import Optional

from kili_events import UnknownEventError, parse_event
from pydantic import ValidationError

from kili.client import Kili
from kili.services.plugins.events import subscribed_methods
from kili.services.plugins.helpers import get_logger


class PluginCore:
    """Base class of the `PluginHandler` class of a plugin.

    Kili calls each method of `PluginHandler` decorated with `@on_kili_event` with the events
    its parameter's annotation names, parsed into their `kili_events` models: see
    `on_kili_event` below. The name of the method is free.

    Instead of `@on_kili_event`, a plugin can implement `on_custom_interface_click`, the handler
    of a click on a custom interface, which is not received as an event. A plugin that uses
    `@on_kili_event` implements no handler.

    The handlers `on_submit`, `on_review` and `on_send_back_to_queue` are deprecated. Instead of
    `on_submit` and `on_review`, annotate an `@on_kili_event` method with
    `LabelWorkflowCreatedDefaultEvent` or `LabelWorkflowCreatedReviewEvent`.

    In its methods, the plugin uses `self.kili`, a Kili client, `self.project_id`, the ID of the
    project the event comes from, and `self.logger`, whose messages appear in the logs of the
    plugin.

    Args:
        kili: Kili client of the plugin.
        project_id: ID of the project the plugin runs on.
        logger: Logger of the plugin. Defaults to the `kili.services.plugins` logger.

    !!! warning
        If `PluginHandler` defines `__init__`, it must call `super().__init__()`.
    """

    logger: logging.Logger
    kili: Kili
    project_id: str

    def __init__(
        self, kili: Kili, project_id: str, logger: Optional[logging.Logger] = None
    ) -> None:
        self.kili = kili
        self.project_id = project_id
        if logger:
            self.logger = logger
        else:
            self.logger = get_logger()

    def on_submit(
        self,
        label: dict,
        asset_id: str,
    ) -> None:
        """Handler for the submit action, triggered when a default label is submitted into Kili.

        !!! warning "Deprecated"
            Annotate an `@on_kili_event` method with `LabelWorkflowCreatedDefaultEvent` instead.
            The event carries the IDs of the label and its asset, `event.payload.label_id` and
            `event.payload.asset_id`: read the label with `self.kili.labels`.

        Args:
            label: Label submitted to Kili: a dictionary containing the following fields:
                `id`, `labelType`, `numberOfAnnotations`, `authorId`, `modelName`, `jsonResponse`,
                `secondsToLabel`, `isSentBackToQueue`, `search` and some technical fields:
                `createdAt`, `updatedAt`, `version`, `isLatestReviewLabelForUser`,
                `isLatestLabelForUser`, `isLatestDefaultLabelForUser`,
                `readPermissionsFromProject`.
            asset_id: Id of the asset on which the label was submitted

        !!! example
            ```python
            def on_submit(self, label: Dict, asset_id: str):
                json_response = label.get('jsonResponse')
                if label_is_respecting_business_rule(json_response):
                    return
                else:
                    self.kili.send_back_to_queue(asset_ids=[asset_id])
            ```
        """
        # pylint: disable=unused-argument
        self.logger.warning("Method not implemented. Define a custom on_submit on your plugin")

    def on_review(
        self,
        label: dict,
        asset_id: str,
    ) -> None:
        """Handler for the review action, triggered when a default label is reviewed on Kili.

        !!! warning "Deprecated"
            Annotate an `@on_kili_event` method with `LabelWorkflowCreatedReviewEvent` instead.
            The event carries the IDs of the review label and its asset, `event.payload.label_id`
            and `event.payload.asset_id`: read the label with `self.kili.labels`.

        Args:
            label: Label submitted to Kili: a dictionary containing the following fields:
                `id`, `labelType`, `numberOfAnnotations`, `authorId`, `modelName`, `jsonResponse`,
                `secondsToLabel`, `isSentBackToQueue` and `search` (dictionary that has a field `id`
                representing the id of the original label that was reviewed). It also contains some
                technical fields: `createdAt`, `updatedAt`, `version`, `isLatestReviewLabelForUser`,
                `isLatestLabelForUser`, `isLatestDefaultLabelForUser`, `readPermissionsFromProject`.
            asset_id: Id of the asset on which the label was submitted

        !!! example
            ```python
            def on_review(self, label: Dict, asset_id: str):
                json_response = label.get('jsonResponse')
                if label_is_respecting_business_rule(json_response):
                    return
                else:
                    self.kili.send_back_to_queue(asset_ids=[asset_id])
            ```
        """
        # pylint: disable=unused-argument
        self.logger.warning("Method not implemented. Define a custom on_review on your plugin")

    def on_custom_interface_click(
        self,
        label: dict,
        asset_id: str,
    ) -> None:
        """Handler for the custom interface click action.

        !!! warning
            This handler is in beta and is still in active development,
            it should be used with caution.

        Args:
            label: Label submitted to Kili: a dictionary containing the following fields:
                `id`, `jsonResponse`.
            asset_id: id of the asset on which the action is called

        !!! example
            ```python
            def on_custom_interface_click(self, label: Dict, asset_id: str):
                json_response = label.get('jsonResponse')
                label_id = label.get('id')
                issue = label_is_respecting_business_rule(json_response)
                if not issue:
                    return
                else:
                    self.kili.create_issues(
                            project_id=self.project_id,
                            label_id_array=[label_id],
                            text_array=[issue]
                        )
            ```
        """
        # pylint: disable=unused-argument
        self.logger.warning("Handler is in active development.")

    def on_send_back_to_queue(
        self,
        asset_id: str,
    ) -> None:
        """Handler for send back to queue.

        Triggered when an asset is sent back to queue

        !!! warning "Deprecated"
            `on_send_back_to_queue` is deprecated.

        Args:
            asset_id: Id of the asset on which was sent back to queue

        !!! example
            ```python
            def on_send_back_to_queue(self, asset_id: str):
                self.logger.info(f"Asset {asset_id} was sent back to queue")
            ```
        """
        # pylint: disable=unused-argument
        self.logger.warning("Handler is in active development.")

    def on_event(
        self,
        payload: dict,
    ) -> None:
        """Receives every event of the plugin, and calls the methods subscribed to it.

        The event is parsed into its kili_events model, then passed to each method decorated
        with `@on_kili_event` whose annotation it is an instance of. Decorate methods rather than
        overriding this one.

        Args:
            payload: The event as Kili sends it: `event` (its subject, e.g. `asset.skipped`),
                `organizationId`, `projectId`, `userId` and `payload`, for the fields the
                event declares.
        """
        try:
            event = parse_event(payload)
        except UnknownEventError as error:
            self.logger.warning(f"{error} The event is ignored.")
            return
        except ValidationError as error:
            self.logger.error(
                f"The event '{payload.get('event')}' does not match its kili_events model, so no"
                f" method receives it: {error}"
            )
            return

        subscriptions = subscribed_methods(type(self))
        handlers = [name for name, models in subscriptions.items() if isinstance(event, models)]
        if not handlers:
            self.logger.warning(
                f"No method of the plugin receives the event '{event.event}' (methods decorated"
                f" with @on_kili_event: {', '.join(subscriptions) or 'none'})."
            )
            return

        # Each method runs even when another one fails, then the run fails with the first error.
        errors: list[Exception] = []
        for name in handlers:
            try:
                getattr(self, name)(event)
            except Exception as error:  # pylint: disable=broad-exception-caught
                self.logger.error(f"{name} failed on '{event.event}': {error!r}")
                errors.append(error)
        if errors:
            raise errors[0]
