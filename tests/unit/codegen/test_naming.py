"""The Python names of the fields of the API."""

import pytest
from codegen.naming import snake_case


@pytest.mark.parametrize(
    ("api_name", "python_name"),
    [
        ("externalId", "external_id"),
        ("labelID", "label_id"),
        ("azureSASToken", "azure_sas_token"),
        ("jsonResponse", "json_response"),
        ("s3BucketName", "s3_bucket_name"),
        ("awsS3Region", "aws_s3_region"),
        ("newPassword1", "new_password_1"),
        ("id", "id"),
    ],
)
def test_a_field_is_named_in_snake_case(api_name, python_name):
    assert snake_case(api_name) == python_name
