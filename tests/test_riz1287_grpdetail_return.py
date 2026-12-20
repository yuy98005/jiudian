"""RIZ-1287 行1.26 同族：管理员组详情返回保留列表筛选/页码。

缺陷：组列表第 2 页 → 点「修改/查看」→ 返回 → `#!operator_group` 无参数，
初始 JSON 请求不带查询态 → 掉回第 1 页且关键字框清空。与 438 登入记录棒
同族不同行；机制相同但净差独立（本棒只覆盖 operator_group.edit 往返）。
修复仅在前端层：
- operatorgroup.list.js：init 用 json.Param/json.Data 还原关键字/页码/
  页大小与分页指示；stamp_return_state 在 init 与 renderSuccess 把表单态
  以 rtn_* 写入 `#!operator_group.edit` 链接 href。
- edit.html：返回按钮改为 class=fn-back（交模块托管）。
- operatorgroup.edit.js：返回按 Param.rtn_* 重算 `#!operator_group?...`，
  无态回退 history.back()；新增页同样走该按钮，无 rtn_* 时行为不变。
sim 端无需改动：GetOperatorGroupList 按 pageindex/pagesize 分页、
GetOperatorGroupData 按 groupid 取详情——本测试同时核对该契约仍成立。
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
LIST_JS = ROOT / 'daxin-frontend/webroot/Scripts/OperatorGroup/operatorgroup.list.js'
EDIT_JS = ROOT / 'daxin-frontend/webroot/Scripts/OperatorGroup/operatorgroup.edit.js'
MODULE_JS = ROOT / 'daxin-frontend/webroot/Scripts/module.js'
LIST_HTML = ROOT / 'daxin-frontend/webroot/Htmls/OperatorGroup/list.html'
EDIT_HTML = ROOT / 'daxin-frontend/webroot/Htmls/OperatorGroup/edit.html'


def _bundle_define(bundle, name):
    seg = bundle[bundle.index('define("%s"' % name):]
    return seg[:seg.index('define("', 10)]


class GrpdetailReturnStateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory(prefix='grpdetail-return-')
        self.addCleanup(self.tmp.cleanup)
        state = Path(self.tmp.name) / 'state.json'
        state.write_text('{}')
        self.state_patch = patch.object(sim, 'STATE_FILE', str(state))
        self.state_patch.start()
        self.addCleanup(self.state_patch.stop)

    def test_list_link_template_and_state_wiring(self):
        html = LIST_HTML.read_text(encoding='utf-8')
        self.assertIn('href="#!operator_group.edit?groupid={{item.GroupId}}', html)
        js = LIST_JS.read_text(encoding='utf-8')
        self.assertIn('stamp_return_state', js)
        self.assertIn('rtn_$2=', js)
        self.assertIn('a[href^="#!operator_group.edit"]', js)
        for needle in ('this.json.Param || {}', 'param.keyword',
                       'this.json.Data.PageIndex'):
            self.assertIn(needle, js)
        # 浏览器实际加载打包后的 module.js：同名修复必须在压缩版内同步存在
        bundle = MODULE_JS.read_text(encoding='utf-8')
        define = _bundle_define(bundle, 'OperatorGroup/operatorgroup.list')
        for needle in ('this.json.Param||{}', 'stamp_return_state', 'rtn_$2=',
                       'pageIndex:this.json.Data.PageIndex'):
            self.assertIn(needle, define)

    def test_edit_back_rebuilds_group_hash_with_fallback(self):
        html = EDIT_HTML.read_text(encoding='utf-8')
        self.assertIn('class="fn-back"', html)
        self.assertNotIn('onclick="history.back()"', html)
        js = EDIT_JS.read_text(encoding='utf-8')
        for needle in ('rtn_pageindex', 'rtn_pagesize', 'rtn_keyword',
                       '#!operator_group?pageindex=', 'G.util.setHash',
                       'history.back()'):
            self.assertIn(needle, js)
        bundle = MODULE_JS.read_text(encoding='utf-8')
        define = _bundle_define(bundle, 'OperatorGroup/operatorgroup.edit')
        for needle in ('rtn_pageindex', 'rtn_pagesize', 'rtn_keyword',
                       '#!operator_group?pageindex=', 'G.util.setHash',
                       'history.back()'):
            self.assertIn(needle, define)

    def test_restored_hash_query_contract_still_paginates(self):
        # 返回 hash `#!operator_group?pageindex=2&pagesize=30&keyword=..` 直译为
        # GetOperatorGroupList 查询参数；sim 该契约不变即可由前端独立完成往返。
        st = sim._state()
        st['company_operator_groups'] = [
            {'GroupId': 800000 + i, 'GroupName': 'grp-%02d' % i,
             'UpdatedTime': '2026-12-20 10:00:00'}
            for i in range(45)]
        sim._save_json(sim.STATE_FILE, st)
        data = sim.handle('/Operator/GetOperatorGroupList',
                          {'pageindex': ['2'], 'pagesize': ['30'],
                           'keyword': ['grp']}, {}, end='admin')['Data']
        self.assertEqual((data['PageIndex'], data['PageCount'],
                          data['RecordCount'], len(data['Data'])), (2, 2, 45, 15))
        # keyword 由 435 独立候选引入；本棒只核 pageindex/pagesize 透传不误删参数
        self.assertTrue(all('GroupId' in r for r in data['Data']))

    def test_group_detail_loads_by_groupid(self):
        st = sim._state()
        st['company_operator_groups'] = [
            {'GroupId': 800010, 'GroupName': 'grp-detail', 'Remark': 'r1',
             'UpdatedTime': '2026-12-20 10:00:00'}]
        sim._save_json(sim.STATE_FILE, st)
        data = sim.handle('/Operator/GetOperatorGroupData',
                          {'groupid': ['800010']}, {}, end='admin')['Data']
        self.assertEqual((data['GroupId'], data['GroupName'], data['Remark']),
                         (800010, 'grp-detail', 'r1'))


if __name__ == '__main__':
    unittest.main()
