define([], function () {

    function SubMembers(d) {
        this.d = $(d);
    }

    SubMembers.prototype.init = function () {
        var _this = this;

        this.d.on('click', '.fn-log', function (t) {
            var memberid = $(this).data("memberid");

            $.dialog({
                title: "日志",
                width: "600px",
                html: "/Htmls/Account/submembers-log.html",
                json: "/Operator/GetLoginLog",
                param: { MemberId: memberid }
            });
        });

        //解綁OTP
        this.d.on('click', '.fn-reset_binding_otp', function (t) {
            var str = "确定解绑OTP " + $(this).data("levelname") + "管理员" + "：" + $(this).data("account") + " 吗？";
            var memberId = $(this).data("memberid");

            function _save(safe_password) {
                G.post({
                    url: "/Operator/ResetMemberBindingOtp",
                    data: { MemberId: memberId, InfoS: safe_password }, fn: _save,
                    success: function (x) {
                        if (x.Status == 7) {
                            Global.UseSafePassword = true;
                            G.util.usesafepassword(_save);
                        } else {
                            $.alert("操作成功",
                                function(index) {
                                    $.close(index);
                                    $("#td_" + memberId).html("-");
                                });
                        }
                    }
                });
            }

            $.confirm(str, function (index) {
                if (Global.UseSafePassword) {
                    G.util.usesafepassword(_save);
                } else {
                    _save();
                }
                $.close(index);
            });
        });
    };

    return SubMembers;
});