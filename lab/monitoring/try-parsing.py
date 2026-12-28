import argparse
import datetime
import json
import sys
import time
import urllib.parse
from pathlib import Path

import check

ACCOUNT = "123456789012"


def trail(moment):
    return json.dumps({"eventVersion": "1.11", "userIdentity": {"type": "AWSService", "invokedBy": "eks.amazonaws.com"}, "eventTime": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "eventSource": "sts.amazonaws.com", "eventName": "AssumeRole", "awsRegion": "ap-southeast-5", "sourceIPAddress": "eks.amazonaws.com", "userAgent": "eks.amazonaws.com",
                       "requestParameters": None, "responseElements": None, "eventID": "11111111-2222-3333-4444-555555555555", "readOnly": True, "eventType": "AwsApiCall",
                       "managementEvent": True, "recipientAccountId": ACCOUNT, "eventCategory": "Management"})


def flow(moment):
    end = int(moment.timestamp())
    return f"2 {ACCOUNT} eni-0a1b2c3d4e5f60718 10.50.16.5 10.50.8.4 43418 5432 6 20 4249 {end - 30} {end} ACCEPT OK"


def balancer(moment):
    at = moment.strftime("%Y-%m-%dT%H:%M:%S.000000Z")
    return (f'https {at} app/orvessapay-prod/50dc6c495c0c9188 192.0.2.10:2817 10.50.16.5:30443 0.001 0.002 0.000 200 200 34 366 "GET https://api.orvessapay.example:443/healthz HTTP/1.1" "-" '
            f"TLS_AES_128_GCM_SHA256 TLSv1.3 arn:aws:elasticloadbalancing:ap-southeast-5:{ACCOUNT}:targetgroup/orvessapay-prod/73e2d6bc24d8a067 "
            f'"Root=1-58337262-36d228ad5d99923122bbe354" "api.orvessapay.example" "session-reused" 0 {at} "forward" "-" "-" "10.50.16.5:30443" "200" "-" "-" TID_1234abcd1234abcd')


def cluster(moment):
    return json.dumps({"kind": "Event", "apiVersion": "audit.k8s.io/v1", "level": "Metadata", "verb": "get", "requestReceivedTimestamp": moment.strftime("%Y-%m-%dT%H:%M:%S.000000Z")})


def firewall(moment):
    return json.dumps({"timestamp": int(moment.timestamp() * 1000), "formatVersion": 1,
                       "webaclId": f"arn:aws:wafv2:ap-southeast-5:{ACCOUNT}:regional/webacl/orvessapay-prod/3f2b8c1e-5a4d-4e6f-9b7a-1c2d3e4f5a6b",
                       "terminatingRuleId": "AWS-AWSManagedRulesCommonRuleSet", "terminatingRuleType": "MANAGED_RULE_GROUP", "action": "BLOCK", "terminatingRuleMatchDetails": [],
                       "httpSourceName": "ALB", "httpSourceId": f"{ACCOUNT}-app/orvessapay-prod/50dc6c495c0c9188", "ruleGroupList": [], "rateBasedRuleList": [], "nonTerminatingMatchingRules": [],
                       "requestHeadersInserted": None, "responseCodeSent": None,
                       "httpRequest": {"clientIp": "192.0.2.10", "country": "MY", "headers": [{"name": "Host", "value": "api.orvessapay.example"}, {"name": "User-Agent", "value": "orvessa-lab-live-check/1"}],
                                       "uri": "/healthz", "args": "q=%3Cscript%3Ealert(1)%3C%2Fscript%3E", "httpVersion": "HTTP/1.1", "httpMethod": "GET", "requestId": "1-58337262-36d228ad5d99923122bbe354"},
                       "labels": [{"name": "awswaf:managed:aws:core-rule-set:CrossSiteScripting_QueryArguments"}]})


SOURCES = {"aws.cloudtrail": (trail, False), "aws.vpcflow": (flow, False), "aws.elb_logs": (balancer, False), "aws.cloudwatch_logs": (cluster, True), "aws.waf": (firewall, False)}


def send(target, dataset, moment):
    line, dated_by_the_input = SOURCES[dataset]
    taken = moment if dated_by_the_input else datetime.datetime.now(datetime.timezone.utc)
    path = f"/api/console/proxy?method=POST&path={urllib.parse.quote(f'logs-{dataset}-orvessapay/_doc?refresh=true', safe='')}"
    status, text = check.ask(target, "POST", path, {"@timestamp": taken.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "message": line(moment), "data_stream": {"type": "logs", "dataset": dataset, "namespace": "orvessapay"}})
    if status not in (200, 201):
        raise SystemExit(f"{dataset}: Kibana answered {status}: {text[:300]}")


def counted(target, dataset, since):
    return check.arrived(target, dataset, time.monotonic(), check.happened_since(since.strftime("%Y-%m-%dT%H:%M:%SZ")))


def main():
    parser = argparse.ArgumentParser(description="Send one old and one new line of every AWS log and see that only the new one counts as arrived")
    parser.add_argument("--target", required=True)
    target = json.loads(Path(parser.parse_args().target).read_text(encoding="utf-8"))
    now = datetime.datetime.now(datetime.timezone.utc)
    since, wrong = now - datetime.timedelta(minutes=30), []
    for dataset in SOURCES:
        send(target, dataset, now - datetime.timedelta(hours=8))
        old = counted(target, dataset, since)
        send(target, dataset, now)
        both = counted(target, dataset, since)
        print(f"{dataset}: {old} counted after the old line, {both} after the new one", flush=True)
        if (old, both) != (0, 1):
            wrong.append(dataset)
    if wrong:
        print("error: the arrival check cannot tell old from new for " + ", ".join(wrong), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
