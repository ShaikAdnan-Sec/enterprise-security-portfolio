import re
import time

import boto3
from botocore.exceptions import ClientError

REGION = "ap-southeast-5"
SECRET_ID = "orvessa-lab/variant-seed"
READER_ROLE = "lab-seed-reader"
ROLE_ATTEMPTS = 12
ROLE_WAIT_SECONDS = 5
STAGE_PATTERN = re.compile(r"draw-(\d{3})")


def stage_name(draw):
    return f"draw-{draw:03d}"


class SecretStore:
    def __init__(self, session=None):
        self.session = session or boto3.Session(region_name=REGION)

    def stored_draws(self):
        secret = self.session.client("secretsmanager", region_name=REGION).describe_secret(SecretId=SECRET_ID)
        stages = [stage for names in secret.get("VersionIdsToStages", {}).values() for stage in names]
        return sorted(int(match[1]) for match in map(STAGE_PATTERN.fullmatch, stages) if match)

    def put(self, draw, seed):
        self.session.client("secretsmanager", region_name=REGION).put_secret_value(
            SecretId=SECRET_ID, SecretString=seed, VersionStages=[stage_name(draw)])

    def reader_credentials(self, draw):
        sts = self.session.client("sts", region_name=REGION)
        account = sts.get_caller_identity()["Account"]
        for attempt in range(1, ROLE_ATTEMPTS + 1):
            try:
                return sts.assume_role(
                    RoleArn=f"arn:aws:iam::{account}:role/{READER_ROLE}",
                    RoleSessionName=stage_name(draw))["Credentials"]
            except ClientError as error:
                if error.response["Error"]["Code"] != "AccessDenied" or attempt == ROLE_ATTEMPTS:
                    raise
                time.sleep(ROLE_WAIT_SECONDS)

    def reader(self, draw):
        credentials = self.reader_credentials(draw)
        return boto3.client(
            "secretsmanager", region_name=REGION,
            aws_access_key_id=credentials["AccessKeyId"],
            aws_secret_access_key=credentials["SecretAccessKey"],
            aws_session_token=credentials["SessionToken"])

    def read(self, draw, retry_on):
        for attempt in range(1, ROLE_ATTEMPTS + 1):
            try:
                return self.reader(draw).get_secret_value(SecretId=SECRET_ID, VersionStage=stage_name(draw))["SecretString"]
            except ClientError as error:
                if error.response["Error"]["Code"] not in retry_on or attempt == ROLE_ATTEMPTS:
                    raise
                time.sleep(ROLE_WAIT_SECONDS)

    def wait_until_readable(self):
        try:
            self.read(0, {"AccessDeniedException"})
        except ClientError as error:
            if error.response["Error"]["Code"] != "ResourceNotFoundException":
                raise

    def get(self, draw):
        return self.read(draw, {"AccessDeniedException", "ResourceNotFoundException"})
