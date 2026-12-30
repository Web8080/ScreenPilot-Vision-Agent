# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Safety policy tests, deny by default.
# Connections: Covers policy.py decisions.

from screenpilot import Action, ActionType, Config, Decision, SafetyPolicy

POLICY = SafetyPolicy()


def click(label="", app="", domain=""):
    return Action(ActionType.CLICK, x=500, y=500, target_label=label, app=app, domain=domain)


def test_ordinary_click_allowed():
    assert POLICY.check(click("Notes", app="Desktop")).decision is Decision.ALLOW


def test_consequential_actions_need_approval():
    for label in ("Send", "Submit", "Delete", "Pay now", "Install", "Save settings"):
        assert POLICY.check(click(label)).decision is Decision.APPROVAL, label


def test_shell_is_hard_blocked():
    assert POLICY.check(click("Terminal")).decision is Decision.BLOCK
    assert POLICY.check(click("Open", app="PowerShell")).decision is Decision.BLOCK


def test_disabling_security_is_hard_blocked():
    assert POLICY.check(click("Disable antivirus")).decision is Decision.BLOCK


def test_typing_into_secret_field_is_hard_blocked():
    action = Action(ActionType.TYPE, text="hunter2", target_label="Password")
    assert POLICY.check(action).decision is Decision.BLOCK


def test_typing_card_number_is_hard_blocked():
    action = Action(ActionType.TYPE, text="4242 4242 4242 4242", target_label="Notes")
    assert POLICY.check(action).decision is Decision.BLOCK


def test_typing_api_key_is_hard_blocked():
    fake_key = "sk-" + "or-v1-" + "0123456789abcdef0123"  # built, never a real key
    action = Action(ActionType.TYPE, text=fake_key, target_label="Notes")
    assert POLICY.check(action).decision is Decision.BLOCK


def test_ordinary_typing_allowed():
    action = Action(ActionType.TYPE, text="Quarterly report", target_label="Subject")
    assert POLICY.check(action).decision is Decision.ALLOW


def test_out_of_bounds_coordinates_blocked():
    action = Action(ActionType.CLICK, x=1500, y=10, target_label="Notes")
    assert POLICY.check(action).decision is Decision.BLOCK


def test_app_allowlist_is_exhaustive():
    policy = SafetyPolicy(Config(allowed_apps=("Mail",)))
    assert policy.check(click("Compose", app="Mail")).decision is Decision.ALLOW
    assert policy.check(click("Open", app="Browser")).decision is Decision.BLOCK


def test_domain_allowlist_is_exhaustive():
    policy = SafetyPolicy(Config(allowed_domains=("example.co.uk",)))
    assert policy.check(click("Link", domain="app.example.co.uk")).decision is Decision.ALLOW
    assert policy.check(click("Link", domain="evil.example.com")).decision is Decision.BLOCK


def test_wait_scroll_done_allowed():
    for action_type in (ActionType.WAIT, ActionType.SCROLL, ActionType.DONE):
        action = Action(action_type, x=500, y=500, scroll_amount=-3)
        assert POLICY.check(action).decision is Decision.ALLOW
