define([], function () {

    function Password(d) {
        this.d = $(d);

        var allowExtend = G.util.getQueryString("m") == 3;
        if (allowExtend) {
            $("#btn_extend").removeClass("hide").css('display', 'inline-block');
        }
    }

    Password.prototype = {
        init: function () {
            var _this = this;
            this.form = $("form", this.d);
            this.form.validate({
                submitHandler: function (form) {
                    _this.do_save(form);
                }
            });

            this.d.on("click", "#btn_extend", function () {
                $("#btn_extend").prop('disabled', true);
                G.get({
                    url: "/Member/ExtendPassword",
                    success: function (x) {
                        $('#btn_extend').prop("disabled", false);
                        if (x.Status == 1) {
                            location.href = SESSIONID + "/App/Index";
                        } else {
                            $(":password").val("");
                            alert(x.Data);
                        }
                    },
                    complete: function () {
                        $("#btn_extend").prop('disabled', false);
                    }
                });
            });
        },
        beforeSend: function (form) {
            var data = {},
                old_password = $('#old_password').val(),
                new_pwd = $('#new_pwd').val();
            data.Info = callSecret(encodeURIComponent(old_password) + "," + encodeURIComponent(new_pwd));
            return data;
        },
        do_save: function (form) {
            var _this = this, data = this.beforeSend(form);
            G.post({
                url: "/Member/ChangePassword",
                data: data,
                success: function (x) {
                    if (x.Status == 1) {
                        if (_this.d.data().mustchange) {
                            location.href = SESSIONID + "/App/Index";
                        } else {
                            _this.form[0].reset();
                            $.alert("密码修改成功");
                        }
                    }
                }
            });
        }
    };

    return Password;
});