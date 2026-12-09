define([], function () {

    function OperatorList(d) {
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

    OperatorList.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function () {
                _this.form[0].pageindex.value = 1;
                _this.get_data();
            }
        });


        this.d.on("click", ".fn-disabled", function () {
            _this.do_disabled(this);
        });

        this.d.on("click", ".fn-unlock", function () {
            _this.do_unlock(this);
        });

        //重置IP
        this.d.on("click", ".fn-isbindingip", function () {
            doc.triggerHandler("reset_binding_ip", { MemberId: $(this).data("memberid"), LevelName: '管理员', Account: $(this).data("account"), Operator: true });
        });

        //解綁OTP
        this.d.on("click", ".btn_reset_binding_otp", function () {
            doc.triggerHandler("reset_binding_otp", { MemberId: $(this).data("memberid"), LevelName: '管理员', Account: $(this).data("account"), Operator: true });
        });

        this.d.on("click", ".fn-iscustomaccount", function () {
            doc.triggerHandler("iscustomaccount", $(this).data());
        });

        this.d.on("click", ".fn-iscandelete", function () {
            doc.triggerHandler("iscandelete", $(this).data());
        });

        this.d.on("click", ".fn-viewcompany", function () {
            var data = {};
            data.MemberId = $(this).data("memberid");
            $.dialog({
                title: "选择公司",
                html: "/Htmls/Operator/list-companydata.html",
                json: "/Operator/GetOperatorCompanyData/",
                param: data,
                maxWidth:600
            });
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

        UpdateSplitMark();
    };

     OperatorList.prototype.do_disabled = function (t) {
        var _this = this;
        var data = $(t).data();
        var action = data.state == 0 ? "/Operator/DisableOperator" : "/Operator/EnableOperator"; // 0禁用
        var fn;

        var _save = function (safe_password) {
            data.Infos = safe_password;
            G.post({
                url: action,
                data: data,
                fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("操作成功", function (index) {
                            $.close(index);
                            _this.get_data();
                        });
                    }
                }
            });
        };
        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    OperatorList.prototype.do_unlock = function (t) {
        var _this = this;
        var data = $(t).data();
        if (data.state != 0) { //解锁该账号
            var _save = function (safe_password) {
                data.Infos = safe_password;
                G.post({
                    url: "/Operator/UnlockOperator",
                    data: data,
                    success: function (x) {
                        if (x.Status == 7) {
                            Global.UseSafePassword = true;
                            G.util.usesafepassword(_save);
                        } else {
                            $.alert("操作成功", function (index) {
                                $.close(index);
                                _this.get_data();
                            });
                        }
                    }
                });
            };

            if (Global.UseSafePassword) {
                G.util.usesafepassword(_save);
            } else {
                _save();
            }
        }
    };

    OperatorList.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Operator/GetOperatorList",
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
            }
        });
    };

    return OperatorList;
});
