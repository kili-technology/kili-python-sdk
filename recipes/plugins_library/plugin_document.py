from kili_events import LabelWorkflowCreatedDefaultEvent

from kili.plugins import PluginCore, on_kili_event


class PluginHandler(PluginCore):
    """Custom plugin instance."""

    @staticmethod
    def check_rules_on_label(label: dict):
        """Method for business logic."""
        text_issues_array = []
        mid_issues_array = []

        for bbox in label["jsonResponse"]["JOB_0"]["annotations"]:
            # Rule 1 - Check IBAN starts by FR
            if bbox["categories"][0]["name"] == "IBAN":
                iban = bbox["children"]["TRANSCRIPTION_JOB"]["text"]

                if iban[0:2] != "FR":
                    text_issues_array.append("IBAN number should start by FR")
                    mid_issues_array.append(bbox["mid"])

            # Rule 2 - Check if Currency is in list of fields
            if bbox["categories"][0]["name"] == "CURRENCY":
                currency = bbox["children"]["TRANSCRIPTION_JOB_2"]["text"]

                if currency not in ["DOLLAR", "EURO"]:
                    text_issues_array.append("Authorized currencies are only Euro and Dollar")
                    mid_issues_array.append(bbox["mid"])

        return text_issues_array, mid_issues_array

    @on_kili_event
    def check_label(self, event: LabelWorkflowCreatedDefaultEvent) -> None:
        """Called with every default label created in the project, as when a labeler submits."""
        self.logger.info("Label submitted")

        label = self.kili.labels(
            project_id=self.project_id,
            label_id=event.payload.label_id,
            fields=["id", "jsonResponse"],
        )[0]
        text_issues_array, mid_issues_array = self.check_rules_on_label(label)

        project_id = self.project_id

        n_issues = len(text_issues_array)

        if n_issues:
            self.kili.create_issues(
                project_id=project_id,
                label_id_array=[label["id"]] * len(text_issues_array),
                object_mid_array=mid_issues_array,
                text_array=text_issues_array,
            )

        asset_id = event.payload.asset_id
        self.kili.add_to_review(asset_ids=[asset_id])

        n_annotations = len(label["jsonResponse"]["JOB_0"]["annotations"])

        accuracy = (1 - n_issues / n_annotations) * 100

        self.kili.update_properties_in_assets(
            asset_ids=[asset_id], json_metadatas=[f"{{'accuracy': {accuracy}}}"]
        )
