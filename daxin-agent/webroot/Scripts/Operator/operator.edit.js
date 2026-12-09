define([], function () {

    function OperatorEdit(d) {
        this.d = $(d);
        this.json = d.json;
    }

    OperatorEdit.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d).each(function (i, item) {
            $(this).validate({
                submitHandler: function () {
                    _this[item.getAttribute("fn")](item);
                }
            });
        });

        this.item_group = $(".item-group", this.d);
        this.item_game = $(".item-game", this.d);
    };

    OperatorEdit.prototype.edit_info = function (form) {
        var _this = this, data = $.unparam($(form).serialize());
        data.Remark = form.Remark.value;
        var _save = function (safe_password) {
            G.post({
                url: "/Operator/UpdateOperator",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("保存成功");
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

    OperatorEdit.prototype.edit_pwd = function (form) {
        var _this = this, data = $.unparam($(form).serialize());
        data.Info = callSecret(encodeURIComponent(data.MemberId) + "," + encodeURIComponent(data.LoginPwd));
        delete data.MemberId;
        delete data.LoginPwd;
        delete data.RePwd;

        function _save(safe_password) {
            G.post({
                url: "/Operator/UpdateOperatorPassword",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("保存成功");
                        form.reset();
                    }
                }
            });
        }
        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    OperatorEdit.prototype.edit_group = function (form) {
        var arr = this.item_group.filter(":checked");
        if (arr.length == 0) {
            $.alert("未选择任何管理员组");
        } else {
            var _this = this, data = $.unparam($(form).serialize());
            data.GroupId = $.makeArray(arr).map(function (item) {
                return item.value;
            });

            var arrGame = this.item_game.filter(":checked");
            data.GameId = $.makeArray(arrGame).map(function (item) {
                return item.value;
            });

            var _save = function (safe_password) {
                G.post({
                    url: "/Operator/UpdateOperatorGroupMapping",
                    data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                    success: function (x) {
                        if (x.Status == 7) {
                            Global.UseSafePassword = true;
                            G.util.usesafepassword(_save);
                        } else {
                            $.alert("保存成功");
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

    return OperatorEdit;
});
