"""My custom plugin for bills."""

from typing import Optional

from kili_events import LabelWorkflowCreatedDefaultEvent

from kili.plugins import PluginCore, on_kili_event


def check_rules_on_label(label: dict) -> list[Optional[str]]:
    # custom methods
    print("Custom method - checking number of bboxes")

    counter = 0
    for annotation in label["jsonResponse"]["JOB_0"]["annotations"]:
        if annotation["categories"][0]["name"] == "OBJECT_A":
            counter += 1

    if counter <= 1:
        return []
    return [f"There are too many BBox ({counter}) - Only 1 BBox of Object A accepted"]


class PluginHandler(PluginCore):
    """Custom plugin instance."""

    @on_kili_event
    def check_label(self, event: LabelWorkflowCreatedDefaultEvent) -> None:
        """Called with every default label created in the project, as when a labeler submits."""
        self.logger.info("Label submitted")

        label = self.kili.labels(
            project_id=self.project_id,
            label_id=event.payload.label_id,
            fields=["id", "jsonResponse"],
        )[0]
        issues_array = check_rules_on_label(label)

        project_id = self.project_id

        if len(issues_array) > 0:
            print("Creating an issue...")

            self.kili.create_issues(
                project_id=project_id,
                label_id_array=[label["id"]] * len(issues_array),
                text_array=issues_array,
            )

            print("Issue created!")

            self.kili.send_back_to_queue(asset_ids=[event.payload.asset_id])
