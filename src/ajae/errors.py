"""Domain exceptions for the application engine."""


class EngineError(Exception):
    """Base class for recoverable engine errors."""


class ConfigError(EngineError):
    """Raised when config or command input is invalid."""


class RobotsDeniedError(EngineError):
    """Raised when robots.txt policy does not allow fetching a URL."""


class ProposalNotFoundError(EngineError):
    """Raised when a proposal ID does not exist."""


class ApprovalRequiredError(EngineError):
    """Raised when a submit action is attempted before approval."""
