"""Custom AWS exception hierarchy and Boto3 error translation."""

from __future__ import annotations

from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    NoCredentialsError,
    PartialCredentialsError,
    ReadTimeoutError,
)


class CloudBotAWSError(Exception):
    """Base exception for AWS integration errors in CloudBot."""

    def __init__(self, message: str, error_code: str = "AWSError") -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code


class MissingCredentialsError(CloudBotAWSError):
    """Raised when AWS credentials are missing or incomplete."""


class ExpiredCredentialsError(CloudBotAWSError):
    """Raised when temporary AWS Academy credentials have expired or are invalid."""


class InsufficientPermissionsError(CloudBotAWSError):
    """Raised when the IAM role/user lacks permission for the requested action."""


class AWSServiceUnavailableError(CloudBotAWSError):
    """Raised when AWS endpoints cannot be reached or return service errors."""


class InvalidResourceError(CloudBotAWSError):
    """Raised when an instance ID, AMI ID, or resource reference is invalid or missing."""


_EXPIRED_CODES = {
    "ExpiredToken",
    "ExpiredTokenException",
    "RequestExpired",
    "AuthFailure",
    "InvalidClientTokenId",
    "SignatureDoesNotMatch",
    "UnrecognizedClientException",
}

_PERMISSION_CODES = {
    "UnauthorizedOperation",
    "AccessDenied",
    "AccessDeniedException",
    "OptInRequired",
}

_RESOURCE_CODES = {
    "InvalidInstanceID.NotFound",
    "InvalidInstanceID.Malformed",
    "InvalidAMIID.NotFound",
    "InvalidAMIID.Malformed",
    "InvalidAMIID.Unavailable",
    "InvalidGroup.NotFound",
    "InvalidSubnetID.NotFound",
}


def translate_boto_error(exc: Exception, operation: str = "AWS operation") -> CloudBotAWSError:
    """Translate low-level Botocore/Boto3 exceptions into actionable CloudBot errors."""
    if isinstance(exc, CloudBotAWSError):
        return exc

    if isinstance(exc, (NoCredentialsError, PartialCredentialsError)):
        return MissingCredentialsError(
            "AWS credentials are missing or incomplete. Please configure "
            "AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and AWS_SESSION_TOKEN in your .env file.",
            error_code="MissingCredentials",
        )

    if isinstance(exc, (EndpointConnectionError, ConnectTimeoutError, ReadTimeoutError)):
        return AWSServiceUnavailableError(
            f"Unable to reach AWS during {operation}. Check your network connectivity, "
            "AWS_REGION, and whether your AWS Academy Sandbox session allows external API access.",
            error_code="ServiceUnavailable",
        )

    if isinstance(exc, ClientError):
        error_info = exc.response.get("Error", {})
        code = str(error_info.get("Code", "ClientError"))
        raw_msg = str(error_info.get("Message", str(exc)))

        if code in _EXPIRED_CODES:
            return ExpiredCredentialsError(
                f"AWS credentials are invalid or expired ({code}) during {operation}. "
                "If using AWS Academy Learner Lab, start a new lab session and copy fresh temporary credentials.",
                error_code=code,
            )

        if code in _PERMISSION_CODES:
            return InsufficientPermissionsError(
                f"Permission denied ({code}) during {operation}: {raw_msg}. "
                "Your AWS Academy role may restrict this action or region.",
                error_code=code,
            )

        if code in _RESOURCE_CODES:
            return InvalidResourceError(
                f"Invalid or missing AWS resource ({code}) during {operation}: {raw_msg}",
                error_code=code,
            )

        if code in {"ServiceUnavailable", "RequestLimitExceeded", "Throttling"}:
            return AWSServiceUnavailableError(
                f"AWS service temporarily unavailable ({code}) during {operation}: {raw_msg}",
                error_code=code,
            )

        return CloudBotAWSError(
            f"AWS error ({code}) during {operation}: {raw_msg}",
            error_code=code,
        )

    if isinstance(exc, BotoCoreError):
        return AWSServiceUnavailableError(
            f"AWS SDK communication error during {operation}: {exc}",
            error_code="BotoCoreError",
        )

    return CloudBotAWSError(
        f"Unexpected error during {operation}: {exc}",
        error_code="UnexpectedAWSError",
    )
