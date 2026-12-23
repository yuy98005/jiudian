"""RIZ-1287 行32 同族：管理员组列表业务拒绝后不残留自相矛盾页。

缺陷：`#!operator_group` 页内再查询遇业务拒绝（HTTP 200 / Status 2 /
「对不起，您没有操作权限。」）时，`G.get` 只弹窗后返回，表格不重绘；
查询框已经换成新条件，表格还是上一次成功结果——原序列表现为「空表 +
已清空关键词」，额外非空对照表现为「两行 + 新条件」。

修复只在前端层（不动拒绝权限、不动 sim 权限模型）：
- `operatorgroup.list.js`：`init` 记下产生当前表格的查询态 `last_query`；
  `get_data` 改走 `G.get` 并接 `bussiness` 钩子（`Loader` 只转发
  `business`，经 `loadModule` 拿不到拒绝回调），拒绝时弹原文并把表单回滚到
  `last_query`；成功时更新 `last_query` 后按原 `loadModule` 路径渲染。
- `module.js` 打包版同步同一段，浏览器实际加载的是打包文件。

新鲜进入拒绝仍弹窗且不进入模块（页面级，不由本模块负责），本测试不覆盖。
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shared'))
import daxin_test_isolation  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
LIST_JS = ROOT / 'daxin-frontend/webroot/Scripts/OperatorGroup/operatorgroup.list.js'
MODULE_JS = ROOT / 'daxin-frontend/webroot/Scripts/module.js'
APP_JS = ROOT / 'daxin-frontend/webroot/Scripts/app.js'


def _bundle_define(bundle, name):
    seg = bundle[bundle.index('define("%s"' % name):]
    return seg[:seg.index('define("', 10)]


class GroupListRejectResidueTest(unittest.TestCase):
    def test_reject_hook_uses_key_that_g_get_reads(self):
        # G.get 的拒绝分支只读 bussiness；Loader 转发的是 business。
        app = APP_JS.read_text(encoding='utf-8')
        self.assertIn('n.bussiness?n.bussiness(e.Data)', app)
        self.assertIn('business:t.business', app)
        js = LIST_JS.read_text(encoding='utf-8')
        self.assertIn('bussiness:', js)
        self.assertNotIn('business:', js)

    def test_query_state_rolls_back_to_the_query_that_rendered_the_table(self):
        js = LIST_JS.read_text(encoding='utf-8')
        for needle in ('this.last_query = $.unparam(this.form.serialize())',
                       'restore_query',
                       'this.form[0].keyword.value = last.keyword',
                       'this.form[0].pageindex.value = last.pageindex',
                       'this.form[0].pagesize.value = last.pagesize',
                       '_this.last_query = data'):
            self.assertIn(needle, js)
        # 拒绝路径不得重绘表格：没有 loadModule、也不得写 tbody
        start = js.index('bussiness: function (msg)')
        reject_body = js[start:js.index('success: function (x)', start)]
        self.assertIn('$.alert(msg)', reject_body)
        self.assertIn('restore_query()', reject_body)
        for forbidden in ('loadModule', '#tbody', 'pagination'):
            self.assertNotIn(forbidden, reject_body)

    def test_success_path_still_renders_and_paginates(self):
        js = LIST_JS.read_text(encoding='utf-8')
        success_body = js[js.index('success: function (x)'):]
        for needle in ('loadModule', 'renderSuccess', 'pager.pagination',
                       'UpdateSplitMark', 'stamp_return_state'):
            self.assertIn(needle, success_body)

    def test_bundled_module_matches_source_behaviour(self):
        bundle = MODULE_JS.read_text(encoding='utf-8')
        define = _bundle_define(bundle, 'OperatorGroup/operatorgroup.list')
        for needle in ('last_query=$.unparam(this.form.serialize())',
                       'restore_query',
                       'bussiness:function(t){$.alert(t),o.restore_query()}',
                       'o.last_query=t',
                       'G.get({url:"/Operator/GetOperatorGroupList"'):
            self.assertIn(needle, define)
        # 拒绝段内不得出现渲染
        reject = define[define.index('bussiness:function(t)'):define.index('success:function(a)')]
        for forbidden in ('loadModule', '#tbody', 'pagination'):
            self.assertNotIn(forbidden, reject)


if __name__ == '__main__':
    unittest.main()
