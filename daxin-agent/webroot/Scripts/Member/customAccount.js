define([], function () {

    function CustomAccount(d) {
        this.d = $(d);
    }

    CustomAccount.prototype = {
        init: function () {
            var _this = this;
            this.form = $("form", this.d);
            this.form.validate({
                submitHandler: function (form) {
                    _this.do_save(form);
                }
            });
        },
        beforeSend: function (form) {
            var data = {},
                custom_account = $('#custom_account').val(),
                old_password = $('#old_password').val(),
                new_pwd = $('#new_pwd').val();
            data.Info = callSecret(encodeURIComponent(custom_account) + "," + encodeURIComponent(new_pwd) + "," + encodeURIComponent(old_password));
            return data;
        },
        do_save: function (form) {
            var _this = this, data = this.beforeSend(form);
            G.post({
                url: "/Member/SetCustomAccount",
                data: data,
                success: function (x) {
                    if (x.Status == 1) {
                        if (_this.d.data().mustchange) {
                            location.href = SESSIONID + "/App/Index";
                        } else {
                            _this.form[0].reset();
                            $.alert("自定义帐号成功");
                        }

                    }
                }
            });
        }
    };

    return CustomAccount;
});