define([], function () {
    function SetSafePassword(d) {
        this.d = $(d);
        this.param = d.json.Param;
        $("[autofocus]", d).focus();
    }

    SetSafePassword.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        this.d.on("click", ".btn-cancel", function () {
            G.post({
                url: "/Member/SkipSafeCode",
                success: function (r) {
                    $.close(_this.INDEX);
                    _this.param.fn();
                }
            });
        });
    };

    SetSafePassword.prototype.do_save = function (form) {
        var _this = this;
        G.post({
            url: "/Member/SetSafeCode",
            data: { InfoS: callSecret(encodeURIComponent(form.infos.value)) },
            success: function (r) {
                $.close(_this.INDEX);
                Global.UseSafePassword = true;
                G.util.usesafepassword(_this.param.fn);
            }
        });
    };

    return SetSafePassword;
});
