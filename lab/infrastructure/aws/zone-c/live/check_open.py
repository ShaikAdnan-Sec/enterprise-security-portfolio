import re

from shared import BUILT, PRODUCTION, SECURITY, anonymous, aws, bucket, gateway, multipart, pdf, png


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


def test_the_firewall_in_front_of_the_load_balancer_has_the_managed_rules_and_no_rate_limit():
    balancer = aws(PRODUCTION, "elbv2", "describe-load-balancers", "--names", BUILT["cluster_name"])["LoadBalancers"][0]["LoadBalancerArn"]
    firewall = aws(PRODUCTION, "wafv2", "get-web-acl-for-resource", "--resource-arn", balancer)["WebACL"]
    groups = {rule["Statement"]["ManagedRuleGroupStatement"]["Name"]: rule["Statement"]["ManagedRuleGroupStatement"] for rule in firewall["Rules"] if "ManagedRuleGroupStatement" in rule["Statement"]}
    assert firewall["ARN"] == BUILT["firewall"]["arn"] and set(groups) == {"AWSManagedRulesCommonRuleSet", "AWSManagedRulesKnownBadInputsRuleSet", "AWSManagedRulesSQLiRuleSet"}
    assert [override["Name"] for override in groups["AWSManagedRulesCommonRuleSet"].get("RuleActionOverrides", [])] == ["SizeRestrictions_BODY"]
    assert len(firewall["Rules"]) == 4 and not any("RateBasedStatement" in str(rule["Statement"]) for rule in firewall["Rules"])
    own = [rule for rule in firewall["Rules"] if "ManagedRuleGroupStatement" not in rule["Statement"]]
    assert [(rule["Name"], list(rule["Action"]), rule["Statement"]["AndStatement"]["Statements"][0]["LabelMatchStatement"]["Key"]) for rule in own] == [
        ("large-bodies-outside-document-uploads", ["Block"], "awswaf:managed:aws:core-rule-set:SizeRestrictions_Body")]


def test_the_firewall_blocks_a_script_a_lookup_and_an_injection_in_a_query_and_lets_the_api_answer():
    assert gateway("api.orvessapay.example", "/healthz?q=%3Cscript%3Ealert(1)%3C%2Fscript%3E") == 403
    assert gateway("api.orvessapay.example", "/healthz?q=%24%7Bjndi%3Aldap%3A%2F%2Fexample.invalid%2Fa%7D") == 403
    assert gateway("api.orvessapay.example", "/healthz?q=1%27%20OR%20%271%27%3D%271") == 403
    assert gateway("api.orvessapay.example", "/healthz?q=orvessa") == 200


def test_sc84_a_burst_of_requests_is_not_slowed_down():
    answers = [gateway("api.orvessapay.example", "/healthz") for _ in range(150)]
    assert answers.count(200) == 150


def test_identity_documents_reach_the_api_through_the_firewall():
    for name, content, kind in (("mykad-front.png", png(32), "image/png"), ("mykad-back.png", png(33), "image/png"), ("mykad.pdf", pdf(), "application/pdf")):
        body, content_type = multipart(name, content, kind)
        assert len(body) > 8192 and gateway("api.orvessapay.example", "/v1/kyc/documents", "POST", body, content_type) == 401, name


def test_a_large_body_anywhere_else_is_refused_before_it_reaches_the_api():
    body = b'{"to": "C0000002", "amount": "1.00", "note": "' + b"x" * 9000 + b'"}'
    assert gateway("api.orvessapay.example", "/v1/transfers", "POST", body, "application/json") == 403

