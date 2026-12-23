"""The tags of the organization, as the methods that are given tag labels find them."""

from collections import defaultdict
from collections.abc import Sequence

from kili.domain_api.graphql.api import GraphQLApi


def tag_ids_of_labels(api: GraphQLApi, labels: Sequence[str]) -> list[str]:
    """The id of the tag of the organization bearing each label, in the order given.

    A label matches a tag exactly, case included. A label given twice gives its id twice.

    Raises:
        ValueError: a label is the label of no tag of the organization, or of several.
    """
    tags = api.operations.organization_tags().list_tags_by_org
    ids_by_label: dict[str, list[str]] = defaultdict(list)
    for tag in tags:
        ids_by_label[tag.label].append(tag.id)

    tag_ids: list[str] = []
    for label in labels:
        if label not in ids_by_label:
            raise ValueError(
                f"Tag `{label}` not found in organization. Its tags: {list(ids_by_label)}"
            )
        if len(ids_by_label[label]) > 1:
            raise ValueError(
                f"Several tags with ids ({ids_by_label[label]}) have the same label `{label}`."
            )
        tag_ids.append(ids_by_label[label][0])
    return tag_ids
