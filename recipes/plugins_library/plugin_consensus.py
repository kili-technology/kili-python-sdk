from kili_events import LabelWorkflowCreatedDefaultEvent

from kili.plugins import PluginCore, on_kili_event


class PluginHandler(PluginCore):
    """Custom plugin instance."""

    def aggregate_object_detection_label(self, object_job_key, labels_array):
        json_response = {}

        for key in object_job_key:
            job_annotation = []
            for label in labels_array:
                if key in label["jsonResponse"]:
                    for annotation in label["jsonResponse"][key]["annotations"]:
                        job_annotation.append(annotation)
            json_response.update({key: {"annotations": job_annotation}})

        return json_response

    @on_kili_event
    def merge_consensus_labels(self, event: LabelWorkflowCreatedDefaultEvent) -> None:
        """Called with every default label created in the project, as when a labeler submits."""
        # The label this plugin creates below is a default label too: skip its event.
        if event.user_id == self.kili.get_current_user(fields=["id"])["id"]:
            return

        asset_id = event.payload.asset_id
        project_id = self.project_id

        project_info = self.kili.projects(
            project_id=project_id, fields=["minConsensusSize", "jsonInterface"]
        )[0]

        json_interface = project_info["jsonInterface"]
        min_consensus_size = project_info["minConsensusSize"]

        object_job_key = [
            k for k, v in json_interface["jobs"].items() if v["mlTask"] == "OBJECT_DETECTION"
        ]

        labels_array = self.kili.labels(
            project_id=project_id,
            asset_id=asset_id,
            type_in=["DEFAULT"],
            fields=[
                "id",
                "jsonResponse",
                "isLatestLabelForUser",
            ],
        )

        latest_labels = list(filter(lambda x: x["isLatestLabelForUser"] is True, labels_array))

        if len(latest_labels) == min_consensus_size:
            json_response_array = self.aggregate_object_detection_label(
                object_job_key, latest_labels
            )
            self.kili.append_labels(
                asset_id_array=[asset_id], json_response_array=[json_response_array]
            )
