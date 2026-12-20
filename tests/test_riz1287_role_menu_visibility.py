"""RIZ-1287: 受限角色会话的外壳菜单可见性最小切片。

外壳抓取快照把 Global.Privileges 21 位权限快照写死全 true，#nav 菜单
不含权限信息：任何登录会话都看到完整菜单与模板 {{if Privileges.X}}
动作面。服务端按会话有效权限（覆盖夹具 → 操作员会话 → 默认）回填
Global.Privileges，并注入 RESTRICTED_MENUS 交 header 菜单渲染层压制。
目录 CategoryName 即菜单名（47 调赔记录=快照改名的操盘记录，
53/54/55/60 为个人中心子项）；目录外「系统日志」与快照位外权限
（Report*/SubCompany*/FastClose* 等）保持原状。
"""

import importlib.util
import json
import re
import unittest
from pathlib import Path

import daxin_test_isolation  # noqa: F401
import sim

ROOT = Path(__file__).resolve().parents[1]
ACCOUNT = 'restop-qa'
MEMBER_ID = 9100501
GROUP_ID = 9000501
RESTRICTED_IDS = [44, 49, 52]


def load_frontend_server():
    spec = importlib.util.spec_from_file_location(
        'frontend_server_riz1287_menu', ROOT / 'daxin-frontend' / 'server.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _shell_page():
    return (ROOT / 'daxin-frontend' / 'webroot' / '_pages' / 'index.html'
            ).read_text(encoding='utf-8')


def _shell_privileges(page):
    m = re.search(r'(?<![A-Za-z_])Privileges: (\{[^{}]*\})', page)
    assert m, 'Global.Privileges snapshot missing'
    try:
        return json.loads(m.group(1))
    except ValueError:  # 原快照为 JS 字面量（键未加引号）
        return {k: v == 'true' for k, v in
                re.findall(r'(\w+):\s*(true|false)', m.group(1))}


def _restricted_menus(page):
    m = re.search(r'Global\.RESTRICTED_MENUS = (\[.*?\]);', page, re.S)
    return json.loads(m.group(1)) if m else None


class ShellPrivilegeMergeTest(daxin_test_isolation.IsolatedSimTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server_module = load_frontend_server()

    def setUp(self):
        super().setUp()
        self.assert_using_isolated_sim_files(sim)
        row = {'MemberId': MEMBER_ID, 'Account': ACCOUNT, 'CustomAccount': '',
               'GroupId': GROUP_ID, 'IsDisabled': False,
               'PasswordHash': sim._hash_local_password('x')}
        group = {'GroupId': GROUP_ID, 'GroupName': 'restgrp',
                 'PrivilegeId': list(RESTRICTED_IDS)}
        sim._save_json(sim.STATE_FILE, {
            'operators': [dict(row)],
            'company_operators': [dict(row)],
            'company_operator_groups': [dict(group)],
            'operator_seed_version': sim._OPERATOR_SEED_VERSION})

    def test_restricted_operator_shell(self):
        page = self.server_module._patch_shell_privileges(_shell_page(), ACCOUNT)
        flags = _shell_privileges(page)
        # 44/49/52 → Account*/DrawNum*/OperatorGroup* 为真；51 缺失 → Operator* 为假
        self.assertTrue(flags['AccountView'])
        self.assertTrue(flags['AccountUpdate'])
        self.assertTrue(flags['DrawNumView'])
        self.assertTrue(flags['OperatorGroupView'])
        self.assertTrue(flags['OperatorGroupUpdate'])
        self.assertFalse(flags['OperatorView'])
        self.assertFalse(flags['OperatorUpdate'])
        self.assertFalse(flags['MonitoringView'])
        self.assertFalse(flags['SystemSettingView'])
        # 快照位外权限保持 true（本地目录未建模，不存在误裁）
        self.assertTrue(flags['NotifyView'])
        self.assertTrue(flags['SubCompanyView'])
        self.assertTrue(flags['FastCloseOpenPeriod'])
        menus = _restricted_menus(page)
        self.assertIsNotNone(menus)
        self.assertIn('span[name="即时注单"]', menus)
        self.assertIn('span[name="盈亏统计"]', menus)
        self.assertIn('span[name="操盘记录"]', menus)
        self.assertIn('span[name="报表"]', menus)
        self.assertIn('span[name="系统设置"]', menus)
        self.assertIn('span[name="管理员"]', menus)
        self.assertIn('span[name="跟投"]', menus)
        self.assertIn('span[name="个人中心"]', menus)
        self.assertIn('a[href="#!password"]', menus)
        # 保留菜单不进裁剪：44/49/52 + 目录外系统日志
        self.assertNotIn('span[name="账户管理"]', menus)
        self.assertNotIn('span[name="开奖结果"]', menus)
        self.assertNotIn('span[name="管理员组"]', menus)
        self.assertNotIn('span[name="系统日志"]', menus)

    def test_unrestricted_session_shell_unchanged(self):
        page = _shell_page()
        out = self.server_module._patch_shell_privileges(page, 'nonexistent-acct')
        self.assertEqual(out, page)

    def test_override_fixture_path(self):
        # 夹具级覆盖（真实站受限会话对照档）：位映射回目录 id，菜单裁一致
        state = sim._load_json(sim.STATE_FILE, {})
        state['company_operator_current_privileges'] = dict(
            {k: False for k in sim._OPERATOR_DEFAULT_PRIVILEGES},
            AccountView=True, AccountUpdate=True, AccountLog=True,
            DrawNumView=True, DrawNumUpdate=True,
            OperatorGroupView=True, OperatorGroupUpdate=True)
        sim._save_json(sim.STATE_FILE, state)
        page = self.server_module._patch_shell_privileges(_shell_page(), ACCOUNT)
        flags = _shell_privileges(page)
        self.assertFalse(flags['OperatorView'])
        self.assertTrue(flags['AccountView'])
        menus = _restricted_menus(page)
        self.assertIsNotNone(menus)
        self.assertIn('span[name="管理员"]', menus)
        self.assertNotIn('span[name="管理员组"]', menus)

    def test_full_group_no_clipping(self):
        # 全权限组会话：RESTRICTED_MENUS 为空数组，快照位回填全真
        state = sim._load_json(sim.STATE_FILE, {})
        state['company_operator_groups'][0]['PrivilegeId'] = [
            44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 60]
        sim._save_json(sim.STATE_FILE, state)
        page = self.server_module._patch_shell_privileges(_shell_page(), ACCOUNT)
        flags = _shell_privileges(page)
        self.assertTrue(flags['OperatorView'])
        self.assertEqual(_restricted_menus(page), [])

    def test_send_html_patches_main_shell_only(self):
        # send_html 只在主管理外壳 _pages/index.html 上回填（/g/ 游戏壳不动）
        src = (ROOT / 'daxin-frontend' / 'server.py').read_text(encoding='utf-8')
        self.assertIn("if rel == '_pages/index.html':", src)
        self.assertIn('page = _patch_shell_privileges(page, account)', src)

    def test_header_wiring(self):
        header = (ROOT / 'daxin-frontend' / 'webroot' / 'Scripts' / 'Common'
                  / 'header.js').read_text(encoding='utf-8')
        menu_each = header.find('$("#nav span[name=" + key + "]")')
        hide = header.find('Global.RESTRICTED_MENUS')
        self.assertGreater(hide, menu_each)
        self.assertIn('$("#nav " + sel).hide()', header)
        shell = _shell_page()
        self.assertIn('Global.TOKEN = "";', shell)


if __name__ == '__main__':
    unittest.main()
