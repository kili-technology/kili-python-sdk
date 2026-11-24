"""GraphQL Asset operations."""


def get_assets_query(fragment: str) -> str:
    """Return the GraphQL assets query."""
    return f"""
        query assets($where: AssetWhere!, $first: PageSize!, $skip: Int!) {{
            data: assets(where: $where, skip: $skip, first: $first) {{
                {fragment}
            }}
        }}
        """


GQL_COUNT_ASSETS = """
query countAssets($where: AssetWhere!) {
    data: countAssets(where: $where)
}
"""

GQL_CREATE_UPLOAD_BUCKET_SIGNED_URLS = """
query($filePaths: [String!]) {
  urls: createUploadBucketSignedUrls(filePaths: $filePaths)
}
"""


GQL_FILTER_EXISTING_ASSETS = """
query FilterExistingAssets($projectID: ID!, $externalIDs: [String!]!) {
  external_ids: filterExistingAssets(projectID: $projectID, externalIDs: $externalIDs)
}
"""

GQL_COUNT_ASSET_ANNOTATIONS = """
query countAssetAnnotations($where: AssetWhere!) {
    data: countAssetAnnotations(where: $where)
}
"""

# The move to a chosen step, which a server predating the conditional routing workflow does not
# serve.
GQL_MOVE_ASSETS_TO_STEP = """
mutation($where: AssetWhere!, $stepId: ID!) {
  data: moveAssetsToStep(where: $where, stepId: $stepId) {
    succeeded {
      assetId
      externalId
    }
    declined {
      assetId
      externalId
    }
    failed {
      assetId
      externalId
      details
    }
  }
}
"""
