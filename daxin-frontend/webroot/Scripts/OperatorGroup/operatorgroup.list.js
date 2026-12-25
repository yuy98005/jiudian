define([], function () {

    function OperatorGroupList(d) {
        this.d = $(d);
        this.json = d.json;
    }

    function UpdateSplitMark() {
        $(".listop").each(function () {
            var aLinks = $(this).find("a");
            aLinks.each(function (index) {
                if (index !== aLinks.length - 1) {
                    $(this).after(" |");
                }
            });
        });
    }

    OperatorGroupList.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        // 详情返回带回的查询态（Param 来自 hash 参数）：表单与分页控件同步到原页。
        var param = this.json.Param || {};
        if (param.keyword) {
            this.form[0].keyword.value = param.keyword;
        }
        this.form[0].pageindex.value = this.json.Data.PageIndex || 1;
        if (this.json.Data.PageSize || param.pagesize) {
            this.form[0].pagesize.value = this.json.Data.PageSize || param.pagesize;
        }
        this.form.validate({
            submitHandler: function () {
                _this.form[0].pageindex.value = 1;
                _this.get_data();
            }
        });

        // 产生当前表格的查询态。业务拒绝（Status 2）时 G.get 只弹「没有操作权限」
        // 就结束，表格不重绘；没有这份快照，查询框已换成新条件而表格仍是旧结果。
        this.last_query = $.unparam(this.form.serialize());
        this.last_page = this.json.Data;


        this.d.on("click", ".fn-remove", function () {
            _this.do_remove(this);
        });

        this.pager = $("#pager").pagination({
            data: {
                pageIndex: this.json.Data.PageIndex,
                pageSize: this.last_query.pagesize,
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function (pageindex, pagesize) {
                _this.form[0].pageindex.value = pageindex;
                _this.form[0].pagesize.value = pagesize;
                _this.get_data();
            }
        });

        UpdateSplitMark();
        _this.stamp_return_state();
    };

    // 列表→组详情往返页态：详情链接携带当前查询态，返回时按 rtn_* 还原。
    OperatorGroupList.prototype.stamp_return_state = function () {
        var rtn = this.form.serialize().replace(/(^|&)([^=&]+)=/g, "$1rtn_$2=");
        this.d.find('a[href^="#!operator_group.edit"]').each(function () {
            this.setAttribute("href", this.getAttribute("href") + "&" + rtn);
        });
    };

    OperatorGroupList.prototype.do_remove = function (t) {
        var _this = this;
        $.confirm("确定删除该项吗?", function (index) {
            function _save(safe_password) {
                G.post({
                    url: "/Operator/DeleteOperatorGroup",
                    data: { GroupId: t.name, InfoS: safe_password }, fn: _save,
                    success: function (x) {
                        if (x.Status == 7) {
                            Global.UseSafePassword = true;
                            G.util.usesafepassword(_save);
                        } else {
                            $.alert("删除成功");
                            _this.get_data();
                        }
                    }
                });
            }
            if (Global.UseSafePassword) {
                G.util.usesafepassword(_save);
            } else {
                _save();
            }

        });
    };

    // 业务拒绝（Status 2）时列表不重绘：把查询态回滚到产生当前表格的那次查询，
    // 避免「查询框是新条件、表格是旧结果」的自相矛盾页；表格本身保持拒绝前内容。
    OperatorGroupList.prototype.restore_query = function () {
        var last = this.last_query, page = this.last_page;
        this.form[0].keyword.value = last.keyword || "";
        this.form[0].pageindex.value = last.pageindex || 1;
        this.form[0].pagesize.value = last.pagesize || "";
        this.pager.pagination({
            syncPageSize: true,
            data: {
                pageIndex: page.PageIndex,
                pageSize: last.pagesize || 30,
                pageCount: page.PageCount,
                recordCount: page.RecordCount
            }
        });
    };

    OperatorGroupList.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        // 直接走 G.get：拒绝分支的钩子键是 bussiness，Loader 只转发 business，
        // 经 loadModule 拿不到拒绝回调。成功后再按原路径渲染。
        G.get({
            url: "/Operator/GetOperatorGroupList",
            data: data,
            bussiness: function (msg) {
                $.alert(msg);
                _this.restore_query();
            },
            success: function (x) {
                loadModule({
                    html: $("#tpl_list").html(),
                    jsondata: x,
                    param: data,
                    bd: $("#tbody"),
                    renderSuccess: function () {
                        // 表格写入后再提交对应查询，避免详情链接带上另一条在途查询。
                        data.pageindex = x.Data.PageIndex || data.pageindex;
                        data.pagesize = x.Data.PageSize || data.pagesize;
                        _this.last_query = data;
                        _this.last_page = x.Data;
                        _this.restore_query();
                        UpdateSplitMark();
                        _this.stamp_return_state();
                    }
                });
            }
        });
    };

    return OperatorGroupList;
});