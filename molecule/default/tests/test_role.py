import json

import pytest

API = "http://127.0.0.1:8080/client/v4/accounts/" + "0" * 32 + "/"


def get(host, path, base=API):
    script = (
        "import json, urllib.request; "
        f"request = urllib.request.Request({base + path!r}, "
        "headers={'Authorization': 'Bearer test-token'}); "
        "print(json.dumps(json.load(urllib.request.urlopen(request))['result']))"
    )
    return json.loads(host.check_output(f'python3 -c "{script}"'))


def test_organization_keeps_unmanaged_settings(host):
    organization = get(host, "access/organizations")
    assert organization["auth_domain"] == "example.cloudflareaccess.com"
    assert organization["name"] == "Example"
    assert organization["session_duration"] == "8h"


def test_read_only_fields_are_not_sent(host):
    writes = get(host, "_writes", base="http://127.0.0.1:8080/")
    for write in writes:
        assert not {"aud", "created_at", "domain", "id", "updated_at"} & set(
            write["keys"]
        )


def test_gateway_logging_is_off(host):
    logging = get(host, "gateway/logging")
    assert logging["redact_pii"] is True
    for settings in logging["settings_by_rule_type"].values():
        assert settings == {"log_all": False, "log_blocks": False}


def test_one_time_pin_is_added_once(host):
    types = [idp["type"] for idp in get(host, "access/identity_providers")]
    assert sorted(types) == ["cloudflare", "onetimepin"]


def test_enrollment_policy_drift_is_reverted(host):
    policies = get(host, "access/policies")
    assert policies == [
        {
            "id": "drifted-policy",
            "name": "Team members",
            "decision": "allow",
            "include": [
                {"email": {"email": "alice@example.com"}},
                {"email": {"email": "bob@example.com"}},
            ],
        }
    ]


def test_enrollment_application(host):
    otp = [
        idp["id"]
        for idp in get(host, "access/identity_providers")
        if idp["type"] == "onetimepin"
    ]
    apps = get(host, "access/apps")
    assert len(apps) == 1
    assert apps[0]["id"] == "existing-app"
    assert apps[0]["type"] == "warp"
    assert apps[0]["session_duration"] == "720h"
    assert apps[0]["allowed_idps"] == otp
    assert apps[0]["auto_redirect_to_identity"] is True
    assert [policy["name"] for policy in apps[0]["policies"]] == ["Team members"]


def test_device_profile_is_in_include_mode(host):
    profile = get(host, "devices/policy")
    assert "exclude" not in profile
    assert profile["include"] == [
        {"address": "172.64.128.0/20", "description": "Hostname routes"},
        {
            "description": "Team domain, for the login",
            "host": "example.cloudflareaccess.com",
        },
    ]


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH"])
def test_only_the_first_converge_writes(host, method):
    expected = {"POST": 1, "PUT": 3, "PATCH": 2}
    writes = get(host, "_writes", base="http://127.0.0.1:8080/")
    assert [write["method"] for write in writes].count(method) == expected[method]
