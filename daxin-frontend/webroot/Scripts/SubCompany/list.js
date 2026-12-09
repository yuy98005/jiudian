define([], function () {

    function SubCompany(d) {
        this.d = $(d);
        this.json = d.json;
    }

    SubCompany.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.each(function () {
            $(this).validate({
                submitHandler: function () {
                    _this.form[0].pageindex.value = 1;
                    _this.get_data();
                }
            });
        });

        this.d.on("click", ".fn-add", function () {
            _this.select_subcompany();
        });

        this.d.on("click", ".fn-edit", function () {
            _this.do_edit(this);
        });

        this.d.on("click", ".fn-remove", function () {
            _this.do_remove(this);
        });

        this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function (pageindex, pagesize) {
                _this.form[0].pageindex.value = pageindex;
                _this.form[0].pagesize.value = pagesize;
                _this.get_data();
            }
        });

        doc.bind("refresh.subcompany", function () {
            _this.get_data();
        });
    };

    SubCompany.prototype.select_subcompany = function () {
        $.dialog({
            title: "选择一级代理",
            width: "600px",
            html: $("#tpl_subcompany").html(),
            json: "/SubCompany/GetNoSettingSubCompanies"
        });
    };

    SubCompany.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.eq(0).serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/SubCompany/GetSubCompanyList",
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
            }
        });
    };

    SubCompany.prototype.do_edit = function (t) {
        if (!$("#form2").valid()) { return; }
        var _this = this, parent = $(t).parents("tr"), data = {}, arr = [];
        $("input", parent).each(function () {
            data[this.name] = this.value;
        });
        $(".SafeCodeType", parent).each(function () {
            if (this.checked) {
                arr.push(this.value);
            }
        });
        data.SafeCodeType = "3";

        function _save(safe_password) {
            G.post({
                url: "/SubCompany/UpdateSubCompany",
                data: { data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("保存成功");
                    }
                }
            });
        }

        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    SubCompany.prototype.do_remove = function (t) {
        var _this = this, parent = $(t).parents("tr"), data = {};
        $("input", parent).each(function () {
            data[this.name] = this.value;
        });
        $.confirm("确定删除该项吗?", function (index) {
            $.close(index);

            function _save(safe_password) {
                G.post({
                    url: "/SubCompany/Delete",
                    data: { id: data.Id, InfoS: safe_password }, fn: _save,
                    success: function (x) {
                        if (x.Status == 7) {
                            Global.UseSafePassword = true;
                            G.util.usesafepassword(_save);
                        } else {
                            doc.triggerHandler("refresh");
                            $.alert("删除成功");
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

    return SubCompany;
});