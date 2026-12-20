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
        if (param.pagesize) {
            this.form[0].pagesize.value = param.pagesize;
        }
        this.form.validate({
            submitHandler: function () {
                _this.form[0].pageindex.value = 1;
                _this.get_data();
            }
        });


        this.d.on("click", ".fn-remove", function () {
            _this.do_remove(this);
        });

        this.pager = $("#pager").pagination({
            data: {
                pageIndex: this.json.Data.PageIndex,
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

    OperatorGroupList.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Operator/GetOperatorGroupList",
            param: data,
            bd: $("#tbody"),
            jsonSuccess: function (x) {
                _this.pager.pagination({
                    data: {
                        pageIndex: x.Data.PageIndex,
                        pageCount: x.Data.PageCount,
                        recordCount: x.Data.RecordCount
                    }
                });
            },
            renderSuccess: function (x) {
                UpdateSplitMark();
                _this.stamp_return_state();
            }
        });
    };

    return OperatorGroupList;
});