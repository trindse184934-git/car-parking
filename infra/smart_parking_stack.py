import hashlib
from pathlib import Path

from aws_cdk import (
    CfnOutput,
    CustomResource,
    Duration,
    RemovalPolicy,
    Stack,
    Tags,
    aws_apigateway as apigateway,
    aws_cognito as cognito,
    aws_cloudfront as cloudfront,
    aws_cloudfront_origins as origins,
    custom_resources as custom_resources,
    aws_ec2 as ec2,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_logs as logs,
    aws_rds as rds,
    aws_s3 as s3,
)
from constructs import Construct


class SmartParkingStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        Tags.of(self).add("Project", "SmartParkingWorkshop")
        Tags.of(self).add("Environment", "workshop")

        images = s3.Bucket(
            self,
            "ParkingImages",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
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

        vpc = ec2.Vpc(self, "ParkingVpc", max_azs=2, nat_gateways=1)
        vpc.add_gateway_endpoint(
            "S3GatewayEndpoint",
            service=ec2.GatewayVpcEndpointAwsService.S3,
        )
        database = rds.DatabaseInstance(
            self,
            "ParkingDatabase",
            engine=rds.DatabaseInstanceEngine.postgres(
                version=rds.PostgresEngineVersion.VER_16_2
            ),
            credentials=rds.Credentials.from_generated_secret("parking_admin"),
            database_name="smart_parking",
            instance_type=ec2.InstanceType.of(
                ec2.InstanceClass.BURSTABLE3,
                ec2.InstanceSize.MICRO,
            ),
            allocated_storage=20,
            max_allocated_storage=50,
            storage_encrypted=True,
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS
            ),
            backup_retention=Duration.days(1),
            deletion_protection=False,
            removal_policy=RemovalPolicy.DESTROY,
        )
        if not database.secret:
            raise ValueError("RDS credentials must create a Secrets Manager secret")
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
        api_function = lambda_.DockerImageFunction(
            self,
            "FastApiFunction",
            code=lambda_.DockerImageCode.from_image_asset(
                str(source_root / "backend"),
                file="Dockerfile.lambda",
            ),
            architecture=lambda_.Architecture.X86_64,
            memory_size=1024,
            timeout=Duration.seconds(30),
            reserved_concurrent_executions=5,
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS
            ),
            environment={
                "DATABASE_SECRET_ARN": database.secret.secret_arn,
                "DATABASE_HOST": database.db_instance_endpoint_address,
                "DATABASE_NAME": "smart_parking",
                "DATABASE_PORT": "5432",
                "STORAGE_PROVIDER": "s3",
                "S3_BUCKET": images.bucket_name,
                "COGNITO_USER_POOL_ID": user_pool.user_pool_id,
                "COGNITO_APP_CLIENT_ID": user_pool_client.user_pool_client_id,
            },
            log_retention=logs.RetentionDays.ONE_DAY,
        )
        database.connections.allow_default_port_from(api_function)
        database.secret.grant_read(api_function)
        images.grant_read_write(api_function)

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
            iam.PolicyStatement(actions=["rekognition:DetectLabels"], resources=["*"])
        )
        ai_function.grant_invoke(api_function)
        api_function.add_environment("AI_FUNCTION_NAME", ai_function.function_name)

        migration_function = lambda_.DockerImageFunction(
            self,
            "DatabaseMigrationFunction",
            code=lambda_.DockerImageCode.from_image_asset(
                str(source_root / "backend"),
                file="Dockerfile.lambda",
                cmd=["app.migration_handler.handler"],
            ),
            architecture=lambda_.Architecture.X86_64,
            memory_size=1024,
            timeout=Duration.minutes(5),
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS
            ),
            environment={
                "DATABASE_SECRET_ARN": database.secret.secret_arn,
                "DATABASE_HOST": database.db_instance_endpoint_address,
                "DATABASE_NAME": "smart_parking",
                "DATABASE_PORT": "5432",
            },
            log_retention=logs.RetentionDays.ONE_DAY,
        )
        database.secret.grant_read(migration_function)
        database.connections.allow_default_port_from(migration_function)
        migration_provider = custom_resources.Provider(
            self,
            "DatabaseMigrationProvider",
            on_event_handler=migration_function,
        )
        migration_version = hashlib.sha256(
            b"".join(
                path.read_bytes()
                for path in (
                    *sorted((source_root / "backend" / "migration").rglob("*.py")),
                    source_root / "backend" / "app" / "migration_handler.py",
                )
            )
        ).hexdigest()
        migration = CustomResource(
            self,
            "DatabaseMigration",
            service_token=migration_provider.service_token,
            properties={"MigrationVersion": migration_version},
        )
        migration.node.add_dependency(database)
        api_function.node.add_dependency(migration)

        api_function.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "cognito-idp:DescribeUserPool",
                    "cognito-idp:AdminAddUserToGroup",
                ],
                resources=[user_pool.user_pool_arn],
            )
        )
        api_function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["lambda:GetFunctionConfiguration"],
                resources=[ai_function.function_arn],
            )
        )

        api = apigateway.LambdaRestApi(
            self,
            "ParkingApi",
            handler=api_function,
            proxy=True,
            deploy_options=apigateway.StageOptions(
                logging_level=apigateway.MethodLoggingLevel.ERROR,
                metrics_enabled=True,
            ),
        )

        website = s3.Bucket(
            self,
            "ParkingWebsite",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )
        api_path_rewrite = cloudfront.Function(
            self,
            "ApiPathRewrite",
            code=cloudfront.FunctionCode.from_inline(
                "function handler(event) {"
                "var request = event.request;"
                "request.uri = request.uri.replace(/^\\/api/, '') || '/';"
                "return request;"
                "}"
            ),
        )
        website_distribution = cloudfront.Distribution(
            self,
            "ParkingWebsiteDistribution",
            default_root_object="index.html",
            default_behavior=cloudfront.BehaviorOptions(
                origin=origins.S3Origin(website),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
            ),
            additional_behaviors={
                "/api/*": cloudfront.BehaviorOptions(
                    origin=origins.HttpOrigin(
                        f"{api.rest_api_id}.execute-api.{self.region}.{self.url_suffix}",
                        origin_path=f"/{api.deployment_stage.stage_name}",
                        protocol_policy=cloudfront.OriginProtocolPolicy.HTTPS_ONLY,
                    ),
                    allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
                    cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                    origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                    viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                    function_associations=[
                        cloudfront.FunctionAssociation(
                            event_type=cloudfront.FunctionEventType.VIEWER_REQUEST,
                            function=api_path_rewrite,
                        )
                    ],
                )
            },
            error_responses=[
                cloudfront.ErrorResponse(
                    http_status=403,
                    response_http_status=200,
                    response_page_path="/index.html",
                ),
                cloudfront.ErrorResponse(
                    http_status=404,
                    response_http_status=200,
                    response_page_path="/index.html",
                ),
            ],
        )

        CfnOutput(self, "ApiUrl", value=api.url)
        CfnOutput(self, "ImageBucketName", value=images.bucket_name)
        CfnOutput(self, "CognitoUserPoolId", value=user_pool.user_pool_id)
        CfnOutput(self, "CognitoWebClientId", value=user_pool_client.user_pool_client_id)
        CfnOutput(self, "DatabaseSecretArn", value=database.secret.secret_arn)
        CfnOutput(self, "WebsiteBucketName", value=website.bucket_name)
        CfnOutput(self, "WebsiteDistributionId", value=website_distribution.distribution_id)
        CfnOutput(self, "WebsiteUrl", value=f"https://{website_distribution.domain_name}")
