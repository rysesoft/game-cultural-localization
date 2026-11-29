"""Shared domain exceptions and CLI exit code constants."""

__layer__ = "domain"
__pattern__ = "Domain Exceptions"
__owns__ = "exit codes, version string and core exception hierarchy"
__version__ = "4.0.0"
MIN_PYTHON = (3, 15)

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2


class L10nError(Exception):
    """A usage or input error that ends CLI tools with EXIT_USAGE (2)."""

class InputBudgetExceeded(L10nError):
    """The next model request would exceed the estimated input allowance."""


class ProviderError(L10nError):
    """A provider call failed after retries or hit a non retryable HTTP status."""


class PermanentProviderError(ProviderError):
    """A non retryable client HTTP error (400, 401, 403, 404)."""


class ModelNotFoundError(ProviderError):
    """The vendor reported that the requested model identifier does not exist."""


class StreamInterrupted(ProviderError):
    """A streamed reply broke off before its completion marker."""


class BatchJobError(ProviderError):
    """A batch job failed, expired or was cancelled."""


class MissingKeyError(L10nError):
    """A required API key environment variable is missing."""


class ContextLeakError(L10nError):
    """Source text leaked into a blind jury slice or blind context view."""
