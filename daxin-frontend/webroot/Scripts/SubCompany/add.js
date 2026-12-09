define([], function () {

    function AddSubCompany(d) {
        this.d = $(d);
        this.param = d.json.Param;
    }

    AddSubCompany.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function () {
                _this.do_save();
            }
        });

        this.SafeCodeType = $(".SafeCodeType", this.d);
    };

    AddSubCompany.prototype.do_save = function (form) {
        var _this = this;
        var Data = $.unparam(this.form.serialize());
        var arr = [];
        this.SafeCodeType.each(function () {
            if (this.checked) {
                arr.push(this.value);
            }
        });
        Data.SafeCodeType = "3";

        function _save(safe_password) {
            G.post({
                url: "/SubCompany/CreateSubCompany",
                data: { Data: JSON.stringify(Data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.close(_this.INDEX);
                        $.alert("添加成功", function (index) {
                            $.close(index);
                            doc.triggerHandler("refresh");
                        });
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

    AddSubCompany.prototype.add_subcompany = function (t) {
        $.dialog({
            title: "新增一级代理设置",
            html: $("#tpl_add_subcompany").html(),
            param: $.unparam(t.getAttribute("param"))
        });
        $.close(this.INDEX);
    };

    return AddSubCompany;
});