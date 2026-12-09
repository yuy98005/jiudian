define([], function () {
    function OddsReduce(d) {
        this.d = $(d);
        this.id = d.id;
        this.json = d.json;
    }

    OddsReduce.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d).each(function () {
            $(this).validate({
                submitHandler: function (form) {
                    var fn = form.getAttribute("fn") || "do_save";
                    _this[fn](form);
                }
            });
        });

        this.d.on("click", ".fn-copy", function () {
            _this.do_copy(this);
        });

        this.d.on('click', '#fn-check-allgame', function () {
            var status = $(this).prop('checked');
            $('[name="SyncGameIds"]').prop('checked', status);
        });
    };


    OddsReduce.prototype.do_save = function (form) {
        var data = {
            Main: [],
            Details: [],
            IsEnabled: $("[name='IsEnabled']:checked", this.d).val()
        };

        $("[data-marketcategoryid]", this.d).each(function () {
            var obj = {};
            $("input", this).each(function () {
                obj[this.name] = this.value;
            });
            data.Main.push(obj);
        });

        $("[data-typeid]", this.d).each(function () {
            var obj = {};
            $("input", this).each(function () {
                obj[this.name] = this.value;
            });
            data.Details.push(obj);
        });

        var syncGameIds = (function () {
            var syncData = [];
            $.each($('input[name="SyncGameIds"]:checked'), function (i, item) {
                syncData.push(item.value);
            });
            return syncData;
        }());

        $.extend(data, { SyncGameIds: syncGameIds });

        function _save(safe_password) {
            form.btn_submit.disabled = true;
            G.post({
                url: "/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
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

    OddsReduce.prototype.do_copy = function (t) {
        var _this = this;
        var arr = t.name.split(",");
        var obj = {};
        $(t).parents("tr").find(":text").each(function () {
            obj[this.name] = this.value;
        });
        $("[data-typeid]", this.d).removeClass("changed");
        $.each(arr, function (i, item) {
            $("[data-typeid=" + item + "]", _this.d).addClass("changed").each(function () {
                $(":text", this).each(function () {
                    this.value = obj[this.name];
                });
            });
        });

    };

    return OddsReduce;
});