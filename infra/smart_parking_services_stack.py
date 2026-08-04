from pathlib import Path

from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    Stack,
    Tags,
    aws_cognito as cognito,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_logs as logs,
    aws_s3 as s3,
)
from constructs import Construct


class SmartParkingServicesStack(Stack):
    """AWS services consumed by the application running on localhost or a VPS."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        Tags.of(self).add("Project", "SmartParkingWorkshop")
        Tags.of(self).add("Environment", "workshop-services")
        Tags.of(self).add("DeploymentMode", "services-only")

        images = s3.Bucket(
            self,
            "ParkingImages",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
            cors=[
                s3.CorsRule(
                    allowed_methods=[s3.HttpMethods.PUT, s3.HttpMethods.GET],
                    allowed_origins=["*"],
                    allowed_headers=["*"],
                    exposed_headers=["ETag"],
                    max_age=300,
                )
            ],
        )

        user_pool = cognito.UserPool(
            self,
            "ParkingUserPool",
            self_sign_up_enabled=True,
            sign_in_aliases=cognito.SignInAliases(email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            password_policy=cognito.PasswordPolicy(min_length=8),
            removal_policy=RemovalPolicy.RETAIN,
        )
        user_pool.add_group("AdminGroup", group_name="ADMIN")
        user_pool.add_group("UserGroup", group_name="USER")
        user_pool_client = user_pool.add_client(
            "ParkingWebClient",
            auth_flows=cognito.AuthFlow(user_password=True, user_srp=True),
            generate_secret=False,
        )

        source_root = Path(__file__).resolve().parents[1]
        ai_function = lambda_.Function(
            self,
            "SlotOccupancyAiFunction",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="ai_handler.handler",
            code=lambda_.Code.from_asset(str(source_root / "infra" / "lambda")),
            timeout=Duration.seconds(20),
            memory_size=512,
            log_retention=logs.RetentionDays.ONE_DAY,
        )
        images.grant_read(ai_function)
        ai_function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["rekognition:DetectLabels"],
                resources=["*"],
            )
        )

        runtime_policy = iam.ManagedPolicy(
            self,
            "ParkingRuntimePolicy",
            description=(
                "Least-privilege AWS permissions for the Smart Parking backend "
                "when it runs on localhost or a VPS"
            ),
            statements=[
                iam.PolicyStatement(
                    actions=["s3:ListBucket"],
                    resources=[images.bucket_arn],
                ),
                iam.PolicyStatement(
                    actions=[
                        "s3:GetObject",
                        "s3:PutObject",
                        "s3:DeleteObject",
                    ],
                    resources=[images.arn_for_objects("*")],
                ),
                iam.PolicyStatement(
                    actions=[
                        "lambda:GetFunctionConfiguration",
                        "lambda:InvokeFunction",
                    ],
                    resources=[ai_function.function_arn],
                ),
                iam.PolicyStatement(
                    actions=[
                        "cognito-idp:DescribeUserPool",
                        "cognito-idp:AdminAddUserToGroup",
                    ],
                    resources=[user_pool.user_pool_arn],
                ),
            ],
        )

        CfnOutput(self, "DeploymentMode", value="services-only")
        CfnOutput(self, "AwsRegion", value=self.region)
        CfnOutput(self, "ImageBucketName", value=images.bucket_name)
        CfnOutput(self, "CognitoUserPoolId", value=user_pool.user_pool_id)
        CfnOutput(
            self,
            "CognitoWebClientId",
            value=user_pool_client.user_pool_client_id,
        )
        CfnOutput(
            self,
            "SlotOccupancyFunctionName",
            value=ai_function.function_name,
        )
        CfnOutput(
            self,
            "RuntimePolicyArn",
            value=runtime_policy.managed_policy_arn,
        )
