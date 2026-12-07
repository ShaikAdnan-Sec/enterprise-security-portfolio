from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck

OPEN_SOURCES = {"0.0.0.0/0", "::/0", "*", "internet", "any"}


def flatten(value):
    if isinstance(value, list):
        for item in value:
            yield from flatten(item)
    elif value is not None:
        yield value


def first(conf, key, default=None):
    values = list(flatten(conf.get(key)))
    return values[0] if values else default


def is_open(values):
    return any(isinstance(item, str) and item.strip().lower() in OPEN_SOURCES for item in values)


def blocks(conf, key):
    for block in flatten(conf.get(key)):
        if isinstance(block, dict):
            yield block


class NoOpenIngress(BaseResourceCheck):
    def __init__(self):
        super().__init__(
            name="Lab safety rule: no ingress from the whole internet; use the lab allowlist",
            id="CKV_ORV_1",
            categories=[CheckCategories.NETWORKING],
            supported_resources=[
                "aws_security_group",
                "aws_security_group_rule",
                "aws_vpc_security_group_ingress_rule",
                "azurerm_network_security_group",
                "azurerm_network_security_rule",
            ],
        )

    def scan_resource_conf(self, conf):
        if self.entity_type == "aws_security_group":
            for rule in blocks(conf, "ingress"):
                if is_open(flatten(rule.get("cidr_blocks"))) or is_open(flatten(rule.get("ipv6_cidr_blocks"))):
                    return CheckResult.FAILED
            return CheckResult.PASSED

        if self.entity_type == "aws_security_group_rule":
            if first(conf, "type") != "ingress":
                return CheckResult.PASSED
            open_v4 = is_open(flatten(conf.get("cidr_blocks")))
            open_v6 = is_open(flatten(conf.get("ipv6_cidr_blocks")))
            return CheckResult.FAILED if open_v4 or open_v6 else CheckResult.PASSED

        if self.entity_type == "aws_vpc_security_group_ingress_rule":
            sources = list(flatten(conf.get("cidr_ipv4"))) + list(flatten(conf.get("cidr_ipv6")))
            return CheckResult.FAILED if is_open(sources) else CheckResult.PASSED

        if self.entity_type == "azurerm_network_security_group":
            rules = blocks(conf, "security_rule")
        else:
            rules = [conf]
        for rule in rules:
            direction = str(first(rule, "direction", "")).lower()
            access = str(first(rule, "access", "")).lower()
            if direction != "inbound" or access != "allow":
                continue
            sources = list(flatten(rule.get("source_address_prefix"))) + list(flatten(rule.get("source_address_prefixes")))
            if is_open(sources):
                return CheckResult.FAILED
        return CheckResult.PASSED


check = NoOpenIngress()
