"""AWS Boto3 session and client initialization with temporary credential support."""

from __future__ import annotations

from typing import Any, Dict, Optional

import boto3
from botocore.config import Config as BotoConfig

from aws.aws_exceptions import MissingCredentialsError, translate_boto_error
from config.settings import Settings, get_settings
from utils.logger import get_logger

logger = get_logger("cloudbot.aws.client")


class AWSClientFactory:
    """Creates configured Boto3 clients and validates AWS Academy connectivity."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._boto_config = BotoConfig(
            region_name=self.settings.aws_region,
            connect_timeout=5,
            read_timeout=15,
            retries={"max_attempts": 2, "mode": "standard"},
        )

    def _build_session(self) -> boto3.Session:
        """Create a Boto3 Session using explicit environment credentials."""
        if not self.settings.has_aws_credentials():
            raise MissingCredentialsError(
                "AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be set before connecting to AWS. "
                "For AWS Academy, also include AWS_SESSION_TOKEN.",
                error_code="MissingCredentials",
            )

        session_kwargs: Dict[str, Any] = {
            "aws_access_key_id": self.settings.aws_access_key_id,
            "aws_secret_access_key": self.settings.aws_secret_access_key,
            "region_name": self.settings.aws_region,
        }
        if self.settings.aws_session_token:
            session_kwargs["aws_session_token"] = self.settings.aws_session_token

        return boto3.Session(**session_kwargs)

    def get_ec2_client(self) -> Any:
        """Return a configured Boto3 EC2 client."""
        try:
            session = self._build_session()
            return session.client("ec2", config=self._boto_config)
        except Exception as exc:
            raise translate_boto_error(exc, operation="EC2 client initialization") from exc

    def get_sts_client(self) -> Any:
        """Return a configured Boto3 STS client for identity verification."""
        try:
            session = self._build_session()
            return session.client("sts", config=self._boto_config)
        except Exception as exc:
            raise translate_boto_error(exc, operation="STS client initialization") from exc

    def test_connection(self) -> Dict[str, Any]:
        """Verify AWS credentials via STS and EC2 read access via DescribeInstances."""
        try:
            sts_client = self.get_sts_client()
            identity = sts_client.get_caller_identity()
        except Exception as exc:
            err = translate_boto_error(exc, operation="STS GetCallerIdentity")
            logger.warning("AWS STS connection check failed: %s", err.message)
            return {
                "connected": False,
                "ec2_accessible": False,
                "account_id": None,
                "arn": None,
                "region": self.settings.aws_region,
                "error_code": err.error_code,
                "message": err.message,
            }

        account_id = identity.get("Account")
        arn = identity.get("Arn")
        ec2_accessible = False
        ec2_note = "EC2 read access verified."

        try:
            ec2_client = self.get_ec2_client()
            ec2_client.describe_instances(MaxResults=5)
            ec2_accessible = True
        except Exception as exc:
            err = translate_boto_error(exc, operation="EC2 DescribeInstances check")
            ec2_note = err.message
            logger.warning("AWS EC2 probe failed after STS success: %s", err.message)

        return {
            "connected": True,
            "ec2_accessible": ec2_accessible,
            "account_id": account_id,
            "arn": arn,
            "region": self.settings.aws_region,
            "error_code": None if ec2_accessible else "EC2AccessRestricted",
            "message": (
                f"Connected to AWS Account {account_id} in {self.settings.aws_region}. {ec2_note}"
            ),
        }
