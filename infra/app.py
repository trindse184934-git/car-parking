#!/usr/bin/env python3
import os
import sys
from pathlib import Path

local_dependencies = Path(__file__).resolve().parent / ".deps"
if local_dependencies.exists():
    sys.path.insert(0, str(local_dependencies))

import aws_cdk as cdk

from smart_parking_stack import SmartParkingStack
from smart_parking_database_stack import SmartParkingDatabaseStack
from smart_parking_services_stack import SmartParkingServicesStack


app = cdk.App()
deployment_mode = (
    app.node.try_get_context("deploymentMode")
    or os.environ.get("SMART_PARKING_DEPLOYMENT_MODE")
    or "services-only"
)
environment = cdk.Environment(
    account=(
        os.environ.get("CDK_DEFAULT_ACCOUNT")
        or app.node.try_get_context("awsAccount")
    ),
    region=(
        os.environ.get("CDK_DEFAULT_REGION")
        or app.node.try_get_context("awsRegion")
        or "ap-southeast-1"
    ),
)

if deployment_mode == "services-only":
    SmartParkingServicesStack(
        app,
        "SmartParkingWorkshopServicesStack",
        env=environment,
    )
elif deployment_mode == "full":
    SmartParkingStack(
        app,
        "SmartParkingWorkshopStack",
        env=environment,
    )
elif deployment_mode == "database-only":
    allowed_client_cidr = app.node.try_get_context("allowedClientCidr")
    if not allowed_client_cidr:
        raise ValueError(
            "database-only mode requires -c allowedClientCidr=x.x.x.x/32"
        )
    SmartParkingDatabaseStack(
        app,
        "SmartParkingWorkshopDatabaseStack",
        env=environment,
        allowed_client_cidr=allowed_client_cidr,
    )
else:
    raise ValueError(
        "deploymentMode must be 'services-only', 'database-only', or 'full'"
    )
app.synth()
