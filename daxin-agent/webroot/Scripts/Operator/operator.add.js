define([], function () {

    function OperatorAdd(d) {
        this.d = $(d);
        this.json = d.json;
    }

    OperatorAdd.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d).each(function (i, item) {
            $(this).validate({
                submitHandler: function (form) {
                    _this.do_save(form);
                }
            });
        });

        this.item_group = $(".item-group", this.d);
        this.item_game = $(".item-game", this.d);
    };

    OperatorAdd.prototype.do_save = function (form) {
        var arr = this.item_group.filter(":checked");
        if (arr.length == 0) {
            $.alert("未选择任何管理员组");
        } else {
            var _this = this, data = $.unparam($(form).serialize());
            data.Remark = form.Remark.value;
            data.GroupId = $.makeArray(arr).map(function (item) {
                return item.value;
            });
            var arrGame = this.item_game.filter(":checked");
            data.GameId = $.makeArray(arrGame).map(function (item) {
                return item.value;
            });
            data.Info = callSecret(encodeURIComponent(data.Account) + "," + encodeURIComponent(data.LoginPwd));
            delete data.Account;
            delete data.LoginPwd;
            delete data.RePwd;

            var _save = function (safe_password) {
                G.post({
                    url: "/Operator/CreateOperator",
                    data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                    success: function (x) {
                        if (x.Status == 7) {
                            Global.UseSafePassword = true;
                            G.util.usesafepassword(_save);
                        } else {
                            $.alert("保存成功", function (index) {
                                $.close(index);
                                history.back();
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

    return OperatorAdd;
});
