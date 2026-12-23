"""Tests of the warnings reported at the line of the caller."""

import warnings

from kili.domain_api.common.caller_warning import warn_caller


def test_a_warning_is_reported_where_the_sdk_was_called_with_its_category():
    with warnings.catch_warnings(record=True) as warned:
        warnings.simplefilter("always")
        warn_caller("soon removed", DeprecationWarning)
        warn_caller("look at this")

    assert [(warning.category, warning.filename) for warning in warned] == [
        (DeprecationWarning, __file__),
        (UserWarning, __file__),
    ]
