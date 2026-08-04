from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    Stack,
    Tags,
    aws_ec2 as ec2,
    aws_rds as rds,
)
from constructs import Construct


class SmartParkingDatabaseStack(Stack):
    """Minimal RDS PostgreSQL used by localhost or a future VPS."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        allowed_client_cidr: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        Tags.of(self).add("Project", "SmartParkingWorkshop")
        Tags.of(self).add("Environment", "workshop-database")
        Tags.of(self).add("DeploymentMode", "database-only")

        vpc = ec2.Vpc.from_lookup(self, "DefaultVpc", is_default=True)
        database_security_group = ec2.SecurityGroup(
            self,
            "DatabaseSecurityGroup",
            vpc=vpc,
            description=(
                "Allow PostgreSQL only from the current Smart Parking "
                "localhost/VPS public IP"
            ),
            allow_all_outbound=False,
        )
        database_security_group.add_ingress_rule(
            ec2.Peer.ipv4(allowed_client_cidr),
            ec2.Port.tcp(5432),
            "Smart Parking application PostgreSQL access",
        )

        database = rds.DatabaseInstance(
            self,
            "ParkingDatabase",
            instance_identifier="smart-parking-workshop-db",
            engine=rds.DatabaseInstanceEngine.postgres(
                version=rds.PostgresEngineVersion.of("16.14", "16")
            ),
            credentials=rds.Credentials.from_generated_secret(
                "parking_admin",
                secret_name="smart-parking/workshop/rds",
            ),
            database_name="smart_parking",
            instance_type=ec2.InstanceType.of(
                ec2.InstanceClass.BURSTABLE4_GRAVITON,
                ec2.InstanceSize.MICRO,
            ),
            allocated_storage=20,
            storage_type=rds.StorageType.GP3,
            storage_encrypted=True,
            multi_az=False,
            publicly_accessible=True,
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PUBLIC,
            ),
            security_groups=[database_security_group],
            backup_retention=Duration.days(1),
            auto_minor_version_upgrade=True,
            deletion_protection=True,
            delete_automated_backups=False,
            removal_policy=RemovalPolicy.RETAIN,
            cloudwatch_logs_exports=["postgresql"],
        )
        if not database.secret:
            raise ValueError("RDS credentials must create a Secrets Manager secret")

        CfnOutput(self, "DatabaseIdentifier", value=database.instance_identifier)
        CfnOutput(
            self,
            "DatabaseEndpoint",
            value=database.db_instance_endpoint_address,
        )
        CfnOutput(
            self,
            "DatabasePort",
            value=database.db_instance_endpoint_port,
        )
        CfnOutput(self, "DatabaseName", value="smart_parking")
        CfnOutput(
            self,
            "DatabaseSecretArn",
            value=database.secret.secret_arn,
        )
        CfnOutput(
            self,
            "DatabaseSecurityGroupId",
            value=database_security_group.security_group_id,
        )
        CfnOutput(self, "AllowedClientCidr", value=allowed_client_cidr)
