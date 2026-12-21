from shared import BUILT, bucket, cluster_endpoint, reachable


def test_the_load_balancer_refuses_an_address_outside_the_allowlist():
    assert not reachable(BUILT["balancer_address"])


def test_elastic_security_refuses_an_address_outside_the_allowlist():
    assert not reachable(BUILT["monitoring"]["public_address"])


def test_the_cluster_refuses_an_address_outside_the_allowlist():
    assert not reachable(cluster_endpoint())


def test_exported_documents_are_refused_outside_the_allowlist():
    assert bucket("exports")[0] == 403
