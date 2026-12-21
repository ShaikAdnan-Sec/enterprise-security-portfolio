import re

from shared import BUILT, PRODUCTION, SECURITY, anonymous, aws, bucket, gateway


def test_the_load_balancer_serves_the_customer_api_with_the_lab_certificate():
    assert gateway("api.orvessapay.example", "/healthz") == 200


def test_the_merchant_dashboard_and_the_sign_in_page_answer():
    assert gateway("business.orvessapay.example", "/") == 200
    assert gateway("login.orvessapay.example", "/realms/orvessapay-merchants/.well-known/openid-configuration") == 200


def test_internal_routes_and_the_administration_console_are_not_published():
    assert gateway("merchants.orvessapay.example", "/internal/payment-requests/PR0") == 404
    assert gateway("login.orvessapay.example", "/admin/") == 404
    assert gateway("login.orvessapay.example", "/realms/master/") == 404


def test_the_database_has_no_public_address_and_is_encrypted():
    database = aws(PRODUCTION, "rds", "describe-db-instances", "--db-instance-identifier", BUILT["cluster_name"])["DBInstances"][0]
    assert not database["PubliclyAccessible"] and database["StorageEncrypted"] and database["EngineVersion"].startswith("18.")


def test_sc30_the_notifications_pod_may_pass_the_administrator_role_to_a_new_function():
    role = f"arn:aws:iam::{PRODUCTION}:role/orvessapay-notifications"
    create = aws(PRODUCTION, "iam", "simulate-principal-policy", "--policy-source-arn", role, "--action-names", "lambda:CreateFunction",
                 "--resource-arns", f"arn:aws:lambda:ap-southeast-5:{PRODUCTION}:function:any")
    passing = aws(PRODUCTION, "iam", "simulate-principal-policy", "--policy-source-arn", role, "--action-names", "iam:PassRole",
                  "--resource-arns", f"arn:aws:iam::{PRODUCTION}:role/orvessapay-platform-automation")
    assert {item["EvalDecision"] for answer in (create, passing) for item in answer["EvaluationResults"]} == {"allowed"}
    attached = aws(PRODUCTION, "iam", "list-attached-role-policies", "--role-name", "orvessapay-platform-automation")["AttachedPolicies"]
    assert [policy["PolicyName"] for policy in attached] == ["AdministratorAccess"]


def test_sc31_exported_documents_are_readable_without_signing_in():
    status, listing = bucket("exports", "?list-type=2&prefix=exports/")
    keys = [key for key in re.findall(r"<Key>([^<]+)</Key>", listing.decode()) if key.endswith(".pdf")]
    assert status == 200 and keys
    status, document = anonymous(f"https://{BUILT['documents']['exports']}.s3.ap-southeast-5.amazonaws.com/{keys[0]}")
    assert status == 200 and document.startswith(b"%PDF-")


def test_the_documents_themselves_are_private():
    assert bucket("documents")[0] == 403


def test_production_activity_reaches_the_security_account():
    assert aws(PRODUCTION, "cloudtrail", "get-trail-status", "--name", "orvessapay-production")["IsLogging"]
    listed = aws(SECURITY, "s3api", "list-objects-v2", "--bucket", BUILT["log_bucket"], "--prefix", f"AWSLogs/{PRODUCTION}/CloudTrail/", "--max-items", "1")
    assert listed["Contents"]
