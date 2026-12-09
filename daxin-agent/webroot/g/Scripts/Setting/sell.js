define([], function () {
    function Sell(d) {
        this.d = $(d);
        this.Data = d.json.Data;
    }

    Sell.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });
        this.inputs = $(":text,:radio", this.d).on("change", function () {
            _this.update_origin(this);
        });
        this.d.on("click", ".fn-all-auto", function () {
            $("input[type=radio][value=0]").prop("checked", true).change();
        });
        this.d.on("click", ".fn-all-manual", function () {
            $("input[type=radio][value=1]").prop("checked", true).change();
        });
    };

    Sell.prototype.update_origin = function (t) {
        var name = t.type == "radio" ? t.name.replace(/\d+/, "") : t.name;
        var index = t.getAttribute("index");
        this.Data.SettingSellData[index][name] = t.value;
    };

    Sell.prototype.do_save = function (form) {
        var _this = this;
        function _save(safe_password) {
            form.btn_submit.disabled = true;
            G.post({
                url: "/SettingSell/UpdateSettingSell",
                data: { Data: JSON.stringify(_this.Data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else if (x.Status == 1) {
                        $.alert('补货设定修改成功!<br/><p class="red">' + x.Data + '</p>');
                    }
                    else {
                        $.alert('补货设定修改失败!' + x.Data);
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

    return Sell;
});