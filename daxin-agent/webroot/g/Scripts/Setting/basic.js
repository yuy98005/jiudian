define([], function () {
    function BasicSet(d) {
        this.d = $(d);
    }

    BasicSet.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });
    };

    BasicSet.prototype.do_save = function (form) {
        function _save(safe_password) {
            form.btn_submit.disabled = true;
            G.post({
                url: "/SettingBasic/UpdateBasicSetting",
                data: { Data: JSON.stringify({ PeriodCloseSeconds: form.PeriodCloseSeconds.value }), InfoS: safe_password }, fn: _save,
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

    return BasicSet;
});