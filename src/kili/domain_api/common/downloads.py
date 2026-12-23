"""Downloads of files from the storage: which failures are worth another attempt."""

import json

import requests
from tenacity import Retrying
from tenacity.retry import retry_if_exception
from tenacity.stop import stop_after_attempt
from tenacity.wait import wait_exponential, wait_random

from kili.core.graphql.retry import Outcome, classify

DOWNLOAD_ATTEMPTS = 3

# a 4xx that may succeed when tried again: request timeout, too many requests
_TRANSIENT_CLIENT_ERRORS = {408, 429}


def is_transient(error: BaseException) -> bool:
    """Whether a failed download may succeed when tried again.

    A timeout, a dropped connection, a body cut short, a 408, a 429 or a 5xx may. Another 4xx
    (an expired signature, a missing file), an untrusted certificate or an invalid URL will not.
    """
    if isinstance(error, requests.HTTPError):
        status = error.response.status_code if error.response is not None else None
        return status is None or status >= 500 or status in _TRANSIENT_CLIENT_ERRORS
    if isinstance(error, json.JSONDecodeError):  # requests' own JSONDecodeError subclasses it
        return True
    return isinstance(error, requests.RequestException) and classify(error) is not Outcome.FAILED


def download_attempts() -> Retrying:
    """Runs a download, again after a failure that may not last, a few times at most.

    The last error is raised as it is. `statistics["attempt_number"]` gives the attempts made.
    """
    return Retrying(
        retry=retry_if_exception(is_transient),
        stop=stop_after_attempt(DOWNLOAD_ATTEMPTS),
        wait=wait_exponential(multiplier=1, min=1, max=4) + wait_random(0, 1),
        reraise=True,
    )
