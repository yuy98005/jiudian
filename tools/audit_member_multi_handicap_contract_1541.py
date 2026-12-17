#!/usr/bin/env python3
"""Audit the local member-PC multi-handicap contract without changing product state."""

import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SelectParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.selects = []

    def handle_starttag(self, tag, attrs):
        if tag == "select":
            self.selects.append(dict(attrs))


def function_source(text, name):
    match = re.search(r"^def " + re.escape(name) + r"\([^\n]*\):", text, re.MULTILINE)
    if not match:
        raise RuntimeError("missing function " + name)
    next_match = re.search(r"^def ", text[match.end():], re.MULTILINE)
    end = match.end() + next_match.start() if next_match else len(text)
    return text[match.start():end]


def js_function_source(text, signature, next_signature):
    start = text.index(signature)
    end = text.index(next_signature, start + len(signature))
    return text[start:end]


def file_fact(path):
    blob = path.read_bytes()
    return {
        "path": str(path.relative_to(ROOT)),
        "sha256": hashlib.sha256(blob).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dynamic-result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    profile_path = ROOT / "daxin-member/mock/data/App/GetPersonalInfo.json"
    sim_path = ROOT / "shared/sim.py"
    template_path = ROOT / "daxin-member/webroot/_pages/games/game2002_index.html"
    bet_js_path = ROOT / "daxin-member/webroot/g/Scripts/Bet/bet.js"
    bundle_path = ROOT / "daxin-member/webroot/game-assets/type1/Scripts/module.js"
    source_paths = [profile_path, sim_path, template_path, bet_js_path, bundle_path]

    profile = json.loads(profile_path.read_text(encoding="utf-8"))["Data"]
    sim = sim_path.read_text(encoding="utf-8")
    bet_data = function_source(sim, "api_bet_data")
    personal_info = (function_source(sim, "api_personal_info")
                     + function_source(sim, "_personal_info_limit_waters_from_account")
                     + function_source(sim, "_member_handicap_ids"))
    do_bet = function_source(sim, "api_do_bet")
    place_bet = function_source(sim, "place_bet")
    bet_js = bet_js_path.read_text(encoding="utf-8")
    refresh_js = js_function_source(bet_js, "Bet.prototype.refresh = function", "Bet.prototype.render = function")
    save_js = js_function_source(bet_js, "Bet.prototype.doSave = function", "Bet.prototype.doReOpen = function")
    bundle = bundle_path.read_text(encoding="utf-8")
    bundle_refresh = js_function_source(
        bundle, "t.prototype.refresh=function(){doc.triggerHandler", "t.prototype.render=function")
    bundle_save = js_function_source(
        bundle, "t.prototype.doSave=function(t){var e,i,o,s=this,a=[]", "t.prototype.doReOpen=function")
    bundle_send = js_function_source(
        bundle, "t.prototype.beforeSend=function(){var i=[]", "t.prototype.destroy=function")

    select_parser = SelectParser()
    template = template_path.read_text(encoding="utf-8")
    select_parser.feed(template)
    for script_body in re.findall(
        r'<script\b[^>]*type=["\']text/html["\'][^>]*>(.*?)</script>',
        template,
        flags=re.IGNORECASE | re.DOTALL,
    ):
        select_parser.feed(script_body)
    handicap_selects = [
        attrs for attrs in select_parser.selects
        if "handicap" in json.dumps(attrs).lower()
    ]

    dynamic = json.loads(args.dynamic_result.read_text(encoding="utf-8"))
    handicap_ids = profile.get("HandicapIds") or []
    water_ids = sorted({
        int(item.get("HandicapId"))
        for row in profile.get("LimitWaters") or []
        for item in row.get("WaterSettingList") or []
        if item.get("HandicapId") is not None
    })

    checks = [
        {
            "id": "multi_handicap_member_profile",
            "passed": 1 in handicap_ids and 2 in handicap_ids and set(water_ids) >= {1, 2},
            "observed": {
                "blueprint_handicap_ids": handicap_ids,
                "blueprint_handicap_names": profile.get("HandicapNames"),
                "blueprint_water_handicap_ids": water_ids,
                "dynamic_handicap_ids": [row.get("handicap_ids") for row in dynamic.get("personal_info") or []],
                "dynamic_handicap_names": dynamic.get("info_handicap_names"),
            },
            "expected": "A/B permissions and matching A/B limit-water rows for one member",
        },
        {
            "id": "personal_info_derives_member_handicaps",
            "passed": all(token in personal_info for token in (
                "HandicapIds", "LimitWaterSettings", "EarnWaterHandicap", "ParentHandicapIds")),
            "observed": {
                "assigns_handicap_ids": "HandicapIds" in personal_info,
                "reads_member_limit_water_settings": "LimitWaterSettings" in personal_info,
                "reads_earn_water_handicap": "EarnWaterHandicap" in personal_info,
                "reads_parent_handicap_ids": "ParentHandicapIds" in personal_info,
            },
            "expected": "runtime profile derives authorized handicaps from the current member fixture",
        },
        {
            "id": "native_member_handicap_control",
            "passed": bool(handicap_selects),
            "observed": {
                "all_selects": select_parser.selects,
                "handicap_selects": handicap_selects,
                "dynamic_b_selectable": dynamic.get("b_selectable"),
            },
            "expected": "a native member-PC 2002 A/B control, not an agent monitor selector",
        },
        {
            "id": "bet_data_consumes_handicap",
            "passed": "handicapid" in bet_data.lower(),
            "observed": {"function": "shared/sim.py:api_bet_data", "handicap_reference": "handicapid" in bet_data.lower()},
            "expected": "validate the selected handicap and return that handicap's quote",
        },
        {
            "id": "refresh_preserves_handicap",
            "passed": ("handicapid" in refresh_js.lower() and "handicapid" in bundle_refresh.lower()
                       and "dochangehandicap" in bundle.lower()),
            "observed": {
                "function": "bet.js:Bet.prototype.refresh",
                "handicap_reference": "handicapid" in refresh_js.lower(),
                "active_bundle_refresh": "handicapid" in bundle_refresh.lower(),
                "active_bundle_change_handler": "dochangehandicap" in bundle.lower(),
            },
            "expected": "refresh request and restored selection retain handicapId",
        },
        {
            "id": "submit_and_readback_retain_handicap",
            "passed": ("handicapid" in save_js.lower() and "handicapid" in bundle_save.lower()
                       and "handicapid" in bundle_send.lower() and "handicapid" in do_bet.lower()
                       and "'HandicapId': 1" not in place_bet),
            "observed": {
                "do_save_has_handicap": "handicapid" in save_js.lower(),
                "active_bundle_save_has_handicap": "handicapid" in bundle_save.lower(),
                "active_bundle_send_has_handicap": "handicapid" in bundle_send.lower(),
                "api_do_bet_has_handicap": "handicapid" in do_bet.lower(),
                "fixed_a_response_present": "'HandicapId': 1" in place_bet,
            },
            "expected": "submit, persisted bet and member readback retain HandicapId=2 instead of fixed A",
        },
        {
            "id": "dynamic_b_reinitialization",
            "passed": bool(dynamic.get("b_reinit_passed")),
            "observed": {
                "capture_complete": dynamic.get("capture_complete"),
                "b_selected": dynamic.get("b_selected"),
                "b_reinit_passed": dynamic.get("b_reinit_passed"),
                "dobet_count": dynamic.get("dobet_count"),
                "phases": sorted((dynamic.get("phases") or {}).keys()),
                "reason": dynamic.get("reason"),
            },
            "expected": "selected B survives refresh, same-game reopen and full reload with quote and period evidence",
        },
    ]

    result = {
        "ticket": "RIZ-1541",
        "step": "provide-local-multi-handicap-member-contract",
        "base_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "product_files_modified": False,
        "sources": [file_fact(path) for path in source_paths],
        "dynamic_result": str(args.dynamic_result),
        "checks": checks,
        "contract_ready": all(check["passed"] for check in checks),
        "acceptance_passed": all(check["passed"] for check in checks),
        "product_defect_confirmed": not any(check["passed"] for check in checks),
        "required_fixture_after_product_delivery": {
            "game_id": 2002,
            "handicap_ids": [1, 2],
            "authorization_source": "EarnWaterHandicap plus matching ParentHandicapIds",
            "water_settings": "distinct A/B WaterSetting rows; authorization must not be inferred from WaterSetting count alone",
        },
        "invalid_shortcuts": [
            "route.fulfill or DOM injection presented as native product behavior",
            "static GetPersonalInfo JSON-only changes without UI, quote, submit and readback support",
            "agent or admin handicap selectors presented as member-PC evidence",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(args.output),
        "contract_ready": result["contract_ready"],
        "failed_checks": [check["id"] for check in checks if not check["passed"]],
    }, ensure_ascii=False))
    return 0 if result["contract_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
