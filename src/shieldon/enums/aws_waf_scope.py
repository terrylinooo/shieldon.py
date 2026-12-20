"""Where an AWS WAF IP set lives: with the regional resources (an Application"""

from enum import StrEnum


class AwsWafScope(StrEnum):
    """Where an AWS WAF IP set lives: with the regional resources (an Application
    Load Balancer, an API Gateway, ...) or with CloudFront, whose IP sets are
    always reached in us-east-1
    (https://docs.aws.amazon.com/waf/latest/APIReference/API_GetIPSet.html).
    """

    REGIONAL = "REGIONAL"
    CLOUD_FRONT = "CLOUDFRONT"
