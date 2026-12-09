define([], function () {

    function BindOtp(d) {
        this.d = $(d);
    }

    BindOtp.prototype = {
        init: function () {
            var _this = this;
            this.form = $("form", this.d);
            this.form.validate({
                submitHandler: function (form) {
                    _this.do_save(form);
                }
            });

            this.d.on("click", "#giveup", function (e) {
                _this.giveup(e);
            });

            //取得google验证 QRcode (帳號未綁定google验证)
            if (IsBound == 0) {
                this.getQrCode();
            }
        },
        getQrCode: function () { //取得google验证 QRcode
            $("#google2faKey").val('');
            G.get({
                url: "/Member/GetGaQrCode",
                success: function (d) {
                    if (d.Status === 1) {
                        $('#google2fa-qrcode').attr("src", d.Data.QrCodeUrl);
                        $("#google2faKey").val(d.Data.ManualEntryKey);
                    }
                }
            });
        },
        giveup: function (e) {
            var _this = this;
            var btnArr = { btn: ['继续绑定', '暂不绑订'] };

            $.confirm("您明白及同意，取消双重身分验证，会使您暴露在账户及密码被盗的危险中", btnArr, function (index) {
                $.close(index);
            }, function () {
                $.confirm("如需重新设置，请至(安全设置)页面进行绑定", btnArr, function (index) {
                    $.close(index);
                }, function (index) {
                    $.close(index);
                    G.post({
                        url: "/Member/SkipOtp",
                        success: function (x) {
                            location.href = SESSIONID + "/App/Index";
                        }
                    });
                });
            });
        },
        do_save: function (form) {
            var data = $.unparam(this.form.serialize());
            G.post({
                url: "/Member/DoGaOtpLogin",
                data: data,
                success: function (x) {
                    location.href = SESSIONID + "/App/Index";
                }
            });
        }
    };

    return BindOtp;
});