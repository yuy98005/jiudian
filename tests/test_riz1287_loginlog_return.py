"""RIZ-1287 行1.27：管理员登入记录详情返回保留列表页态。

缺陷：列表第 2 页 → 点「登入纪录」→ 返回 → hashchange 重载 `#!operator`
（不带查询参数）→ 掉回第 1 页且筛选丢失。修复仅在前端层：
- operator.list.js：init 用 json.Param/json.Data 还原表单与分页指示；
  stamp_return_state 在 init 与 renderSuccess 把当前表单态以 rtn_* 写入
  登入纪录链接 href。
- operator.log.js：返回按 Param.rtn_* 重算 `#!operator?...`，无态回退
  history.back()。
sim 端无需改动：GetOperatorList 本就按 pageindex/status/keyword 筛选分页，
GetLoginLog 按 memberid 分页——本测试同时核对该返回契约仍成立。
"""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shared'))
import daxin_test_isolation  # noqa: F401
import sim

ROOT = Path(__file__).resolve().parents[1]
LIST_JS = ROOT / 'daxin-frontend/webroot/Scripts/Operator/operator.list.js'
LOG_JS = ROOT / 'daxin-frontend/webroot/Scripts/Operator/operator.log.js'
MODULE_JS = ROOT / 'daxin-frontend/webroot/Scripts/module.js'
LIST_HTML = ROOT / 'daxin-frontend/webroot/Htmls/Operator/list.html'
LOG_HTML = ROOT / 'daxin-frontend/webroot/Htmls/Operator/loginlog.html'


class LoginlogReturnStateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory(prefix='loginlog-return-')
        self.addCleanup(self.tmp.cleanup)
        state = Path(self.tmp.name) / 'state.json'
        state.write_text('{}')
        self.state_patch = patch.object(sim, 'STATE_FILE', str(state))
        self.state_patch.start()
        self.addCleanup(self.state_patch.stop)

    def test_log_link_template_and_state_wiring(self):
        html = LIST_HTML.read_text(encoding='utf-8')
        self.assertIn('href="#!operator.log?memberid={{item.MemberId}}', html)
        js = LIST_JS.read_text(encoding='utf-8')
        self.assertIn('stamp_return_state', js)
        self.assertIn('rtn_$2=', js)
        self.assertIn('a[href^="#!operator.log"]', js)
        # init 同步原页：表单关键字/状态/页码、分页指示从 json.Param/json.Data 还原
        for needle in ('this.json.Param || {}', 'param.keyword', 'param.status',
                       'this.json.Data.PageIndex'):
            self.assertIn(needle, js)
        # 浏览器实际加载打包后的 module.js：同名修复必须在压缩版内同步存在
        bundle = MODULE_JS.read_text(encoding='utf-8')
        list_define = bundle[bundle.index('define("Operator/operator.list"'):]
        list_define = list_define[:list_define.index('define("', 10)]
        for needle in ('this.json.Param||{}', 'stamp_return_state', 'rtn_$2=',
                       'pageIndex:this.json.Data.PageIndex'):
            self.assertIn(needle, list_define)

    def test_log_back_rebuilds_operator_hash_with_fallback(self):
        js = LOG_JS.read_text(encoding='utf-8')
        for needle in ('rtn_pageindex', 'rtn_pagesize', 'rtn_status', 'rtn_keyword',
                       '#!operator?pageindex=', 'G.util.setHash', 'history.back()'):
            self.assertIn(needle, js)
        bundle = MODULE_JS.read_text(encoding='utf-8')
        log_define = bundle[bundle.index('define("Operator/operator.log"'):]
        log_define = log_define[:log_define.index('define("', 10)]
        for needle in ('rtn_pageindex', 'rtn_pagesize', 'rtn_status', 'rtn_keyword',
                       '#!operator?pageindex=', 'G.util.setHash', 'history.back()'):
            self.assertIn(needle, log_define)

    def test_restored_hash_query_contract_still_paginates_and_filters(self):
        # 返回 hash `#!operator?pageindex=2&status=2&keyword=..` 直译为
        # GetOperatorList 查询参数；sim 该契约不变即可由前端独立完成往返恢复。
        names = ['kwop-%02d' % i for i in range(35)]
        st = sim._state()
        st['company_operators'] = [
            {'MemberId': 900000 + i, 'Account': name, 'OperatorName': 'Synthetic',
             'GroupName': 'Fixture', 'IsDisabled': i % 2 == 0}
            for i, name in enumerate(names)]
        sim._save_json(sim.STATE_FILE, st)
        data = sim.handle('/Operator/GetOperatorList',
                          {'pageindex': ['1'], 'pagesize': ['30'], 'status': ['2'],
                           'keyword': ['kwop']}, {}, end='admin')['Data']
        self.assertEqual((data['PageIndex'], data['PageCount'], data['RecordCount'],
                          len(data['Data'])), (1, 1, 18, 18))
        self.assertTrue(all(r['IsDisabled'] for r in data['Data']))
        data = sim.handle('/Operator/GetOperatorList',
                          {'pageindex': ['2'], 'pagesize': [''], 'status': [''],
                           'keyword': ['']}, {}, end='admin')['Data']
        self.assertEqual((data['PageIndex'], data['RecordCount'], len(data['Data'])),
                         (2, 35, 5))

    def test_login_log_pages_by_member(self):
        st = sim._state()
        st['operator_login_logs'] = [
            {'Id': i + 1, 'MemberId': 9100001, 'LoginTime': '2026-12-20 10:%02d:00' % i,
             'ClientIp': '127.0.0.1'}
            for i in range(40)]
        sim._save_json(sim.STATE_FILE, st)
        page2 = sim.handle('/Operator/GetLoginLog',
                           {'memberid': ['9100001'], 'pageindex': ['2'],
                            'pagesize': ['30']}, {}, end='admin')['Data']
        self.assertEqual((page2['PageIndex'], page2['PageCount'],
                          page2['RecordCount'], len(page2['Data'])), (2, 2, 40, 10))
        empty = sim.handle('/Operator/GetLoginLog', {'memberid': ['9100002']},
                           {}, end='admin')['Data']
        self.assertEqual((empty['RecordCount'], empty['Data']), (0, []))


if __name__ == '__main__':
    unittest.main()
