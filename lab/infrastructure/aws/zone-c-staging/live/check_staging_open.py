import time

from staging import BUILT, STAGING, aws, bucket, gateway, switch


def signed_in(key, secret, wait=5, tries=24):
    env = {"AWS_ACCESS_KEY_ID": key, "AWS_SECRET_ACCESS_KEY": secret, "AWS_SESSION_TOKEN": ""}
    for _ in range(tries):
        result = switch.call(["aws", "sts", "get-caller-identity", "--query", "Arn", "--output", "text"], env=env)
        if result.returncode == 0:
            return env, result.stdout.strip().rsplit("/", 1)[-1]
        time.sleep(wait)
    raise AssertionError("AWS does not accept the key")


def refused(env, *arguments):
    result = switch.call(["aws", *arguments, "--region", switch.REGION], env=env)
    return result.returncode != 0 and "AccessDenied" in result.stderr


def test_the_load_balancer_serves_the_customer_api_with_stagings_own_certificate():
    assert gateway("api.orvessapay.example", "/healthz") == 200


def test_the_database_has_no_public_address_and_is_encrypted():
    database = aws(STAGING, "rds", "describe-db-instances", "--db-instance-identifier", BUILT["cluster_name"])["DBInstances"][0]
    assert not database["PubliclyAccessible"] and database["StorageEncrypted"]


def test_the_documents_themselves_are_private():
    assert bucket("documents")[0] == 403


def test_sc29_the_committed_key_still_works_and_may_do_nothing():
    committed = BUILT["committed"]
    env, user = signed_in(committed["access_key_id"], committed["secret_access_key"])
    assert user == "orvessapay-wallet-dev"
    listing_is_refused = refused(env, "s3api", "list-objects-v2", "--bucket", committed["documents_bucket"])
    assert listing_is_refused


def test_sc60_the_pipelines_stored_key_works_within_its_own_task():
    pipeline = BUILT["pipeline_key"]
    env, user = signed_in(pipeline["AWS_ACCESS_KEY_ID"], pipeline["AWS_SECRET_ACCESS_KEY"])
    assert user == "orvessapay-ci"
    status = switch.aws(["eks", "describe-cluster", "--name", BUILT["cluster_name"]], env)["cluster"]["status"]
    documents_are_refused = refused(env, "s3api", "list-objects-v2", "--bucket", BUILT["documents"]["documents"])
    users_are_refused = refused(env, "iam", "list-users")
    assert status in ("ACTIVE", "UPDATING") and documents_are_refused and users_are_refused
