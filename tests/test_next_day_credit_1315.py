# -*- coding: utf-8 -*-
import json
import time
import unittest
from datetime import datetime
from unittest.mock import patch

import daxin_test_isolation  # noqa: F401
import sim


class TestNextDayCredit(unittest.TestCase):
    def test_native_settings_apply_once_on_effective_day(self):
        self.assertTrue(sim.STATE_ISOLATED)
        parent, credit, cash = 4327489, 900001, 900002
        query = {"_local_memberid": [str(parent)]}
        saved = {"agent_accounts": [
            {"MemberId": mid, "Account": name, "MemberLevel": level, "ParentId": pid,
             "MoneyType": mode, "Amount": amount, "Credit": amount, "Balance": balance,
             "SafeCodeSkipped": mid == parent}
            for mid, name, level, pid, mode, amount, balance in (
                (parent, "qa-parent", 2, 0, 1, 1000, 880),
                (credit, "qa-credit", 11, parent, 1, 100, 80),
                (cash, "qa-cash", 11, parent, 2, 0, 37),
            )
        ]}
        clock = datetime.fromisoformat("2026-12-15T23:59:59+08:00")
        strftime = time.strftime

        def stage(mid, amount):
            return sim.handle("/Member/UpdateMemberSetting", query, {"Data": json.dumps({
                "MemberId": mid, "BalanceGroupSetting": [{
                    "Amount": amount, "IsNextDayAmountEnabled": True, "NextDayAmount": 60,
                }],
            })}, end="agent")

        def read(mid):
            response = sim.handle("/Member/GetMemberSetting", dict(query, memberid=[str(mid)]), {}, end="agent")
            self.assertEqual(response["Status"], 1)
            return response["Data"]["BalanceGroupSetting"][0]

        def snapshot(at, balances, pending):
            nonlocal clock
            clock = datetime.fromisoformat(at)
            form = read(credit)
            self.assertEqual(
                tuple(form[key] for key in ("Amount", "Balance", "ParentBalance", "IsNextDayAmountEnabled", "NextDayAmount")),
                (*balances, pending, 60 if pending else None),
            )
            self.assertEqual((read(cash)["Amount"], read(cash)["Balance"]), (0, 37))
            state = sim._load_json(sim.STATE_FILE, {})
            print("sim", at, balances, "pending", pending)
            return state

        sim._save_json(sim.STATE_FILE, saved)
        with patch.object(sim, "_credit_shanghai_now", side_effect=lambda: clock), \
                patch.object(time, "time", side_effect=lambda: clock.timestamp()), \
                patch.object(time, "strftime", side_effect=lambda fmt, *args: strftime(fmt, *(args or (clock.timetuple(),)))):
            self.assertEqual(stage(credit, 100)["Status"], 1)
            self.assertEqual(stage(cash, 0)["Status"], 2)
            initial = snapshot("2026-12-15T23:59:59+08:00", (100, 80, 880), True)
            state = snapshot("2026-12-16T00:00:00+08:00", (100, 100, 900), True)
            self.assertEqual(state["member_manage_logs"][2:], initial.get("member_manage_logs", []))
            next(row for row in state["agent_accounts"] if row["MemberId"] == credit)["Balance"] = 87.25
            sim._save_json(sim.STATE_FILE, state)
            before = snapshot("2026-12-16T05:59:59+08:00", (100, 87.25, 900), True)
            at = snapshot("2026-12-16T06:00:00+08:00", (60, 47.25, 940), False)
            self.assertEqual(at, snapshot("2026-12-16T06:00:00+08:00", (60, 47.25, 940), False))
            self.assertEqual(at, snapshot("2026-12-16T06:01:00+08:00", (60, 47.25, 940), False))
            audits = at["member_manage_logs"][:2]
            self.assertEqual(at["member_manage_logs"][2:], before["member_manage_logs"])
            self.assertEqual({row["MemberId"] for row in audits}, {credit, parent})
            self.assertTrue(all(row["OperatorAccount"] == "system" for row in audits))

            sim._save_json(sim.STATE_FILE, before)
            snapshot("2026-12-17T06:00:00+08:00", (100, 100, 900), True)


if __name__ == "__main__":
    unittest.main()
