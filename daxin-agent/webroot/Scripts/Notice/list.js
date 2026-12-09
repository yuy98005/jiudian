define([], function () {

    function Notice(d) {
        this.d = $(d);
        this.json = d.json;
        this.param = this.json.Param;
    }

    Notice.prototype.init = function () {
        var _this = this;

        this.d.on("click", ".fn-add", function () {
            _this.add_notice();
        });

        this.d.on("click", ".fn-copy", function () {
            _this.do_edit(this, "copy");
        });

        this.d.on("click", ".fn-edit", function () {
            _this.do_edit(this);
        });

        this.d.on("click", ".fn-remove", function () {
            _this.do_remove(this);
        });

        this.d.on("change", "#CompanyId", function () {
            _this.get_data();
        });

        this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function (pageindex, pagesize) {
                $.extend(_this.param, { pageindex: pageindex, pagesize: pagesize });
                _this.get_data();
            }
        });

        doc.bind("refresh.notice", function () {
            _this.get_data();
        });
    };

    Notice.prototype.get_data = function () {
        var _this = this;
        this.param.CompanyId = $("#CompanyId").val();
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Notice/GetNoticeList/",
            param: this.param,
            bd: $("#tbody"),
            jsonSuccess: function (x) {
                _this.pager.pagination({
                    data: {
                        pageIndex: x.Data.PageIndex,
                        pageCount: x.Data.PageCount,
                        recordCount: x.Data.RecordCount
                    }
                });
            }
        });
    };

    Notice.prototype.do_edit = function (t, is_copy) {
        var title = is_copy ? "拷贝新建公告" : "编辑公告";
        $.dialog({
            title: title,
            width: "650px",
            html: $("#tpl_notice_model").html(),
            json: "/Notice/GetNoticeData/",
            param: $.extend($(t).data(), { IsCopy: is_copy })
        });
    };

    Notice.prototype.do_remove = function (t) {
        var _this = this;
        $.confirm("确定删除该项吗？", function (index) {
            $.close(index);

            function _save(safe_password) {
                G.post({
                    url: "/Notice/DeleteNoticeData/",
                    data: $.extend($(t).data(), { InfoS: safe_password }), fn: _save,
                    success: function (x) {
                        if (x.Status == 7) {
                            Global.UseSafePassword = true;
                            G.util.usesafepassword(_save);
                        } else {
                            $.alert("删除成功", function (index) {
                                $.close(index);
                                _this.get_data();
                            });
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

    Notice.prototype.add_notice = function () {
        $.dialog({
            json: Global.Level === 0 ? "/Notice/GetCompanies/" : "",
            title: "新增公告",
            width: "650px",
            html: $("#tpl_notice_model").html()
        });
    };

    return Notice;
});
