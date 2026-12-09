define([], function () {
    function Other(d) {
        this.d = $(d);
    }

    Other.prototype.init = function () {
        var _this = this;
        this.d.on("click", ".btn-pwd", function () {
            _this.change_pwd(this);
        });
        this.d.on("click", "#btn_submit", function () {
            if (_this.form.valid()) {
                _this.edit_pwd(this);
            }
        });
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        var el = $('#CompanyReportQueryLimitDays,#MiddleReportQueryLimitDays');
        el.attr('range', "[1,45]");
        el.attr('stepNotValid', "15");
        el.selectExpand({
            start: 15,
            end: 45
        });
    };

    Other.prototype.change_pwd = function (t) {
        var type = t.name;
        $.dialog({
            title: "修改" + (type == 1 ? "账户管理安全密码" : "系统设定安全密码"),
            html: $("#tpl_pwd").html(),
            param: { Type: type }
        });
    };

    Other.prototype.edit_pwd = function (t) {
        var _this = this;
        var data = $.unparam($(_this.form).serialize());
        data.info = callSecret(encodeURIComponent(data.NewPassword) + "," + encodeURIComponent(data.OldPassword));
        $(t).prop('disabled', true);
        G.post({
            url: "/SettingExtra/SetSafePassword",
            data: { Type: data.Type, Info: data.info },
            success: function (x) {
                $.alert("修改成功!");
                $.close(_this.INDEX);
            },
            complete: function () {
                $(t).prop('disabled', false);
            }
        });
    };

    Other.prototype.do_save = function (form) {
        var _this = this;
        var data = $.unparam($(form).serialize());

        function _save(safe_password) {
            form.btn_submit.disabled = true;
            G.post({
                url: "/SettingExtra/UpdateExtraSetting",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("修改成功!");
                    }

                },
                complete: function () {
                    form.btn_submit.disabled = false;
                }
            });
        }

        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    return Other;
});