define([], function () {

    function AddBindOTP(d) {
        this.d = $(d);
    }

    AddBindOTP.prototype = {
        init: function () {
            var _this = this;
            this.form = $("form", this.d);
            this.form.validate({
                submitHandler: function (form) {
                    _this.do_save(form);
                }
            });

            $("#GaOtpCode").focus();

            this.d.on("click", "#giveup", function () {
                $.close(_this.INDEX);
            });
        },
        do_save: function (form) {
            var _this = this;
            var data = $.unparam(this.form.serialize());
            G.post({
                url: SESSIONID + "/Member/BindGaOtpCode",
                data: data,
                success: function (x) {
                    $.close(_this.INDEX);
                    $.alert("保存成功");
                    G.util.emit("reload_game");
                }
            });
        }
    };

    return AddBindOTP;
});