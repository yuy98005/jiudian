define([], function () {

    function Info(d) {
        this.d = $(d);
    }

    Info.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        $(".fn-ip-bind-unbind", this.d).click(function () {
            $.dialog({
                title: "绑订/解绑",
                width: 550,
                top: 150,
                html: $('#tpl_ip_bind_unbind').html(),
                json: "/Member/GetMemberBindingIp/"
            });
        });

        //綁定OTP
        $(".fn-otp-bind", this.d).click(function () {
            G.util.emit("binding_otp");
        });

        //.fn-delete-bind-ip
        $(".fn-delete-bind-ip", this.d).click(function () {
            var ip = $(this).data('ip');

            if (!ip) {
                // clear input value
                $('input[name="' + $(this).data('input') + '"]', _this.d).val('');
            }
            else {
                // delete binding ip
                G.util.emit("delete_binding_ip", { BindingIp: ip });
                $.close(_this.INDEX);
                G.util.reload();
            }
        });
    };

    Info.prototype.do_save = function (form) {
        var _this = this;
        if (this.d[0].id === 'ip_bind_unbind') { // save bind ip
            var data = this.form.serializeArray();

            var ips = data.map(function (d) {
                return d.value;
            });

            if (ips.reduce(function (a, c) {
                return a + c.length;
            }, 0) === 0) {
                $.alert("請填寫IP");
            }
            else {
                G.util.emit("binding_ip", { BindingIps: ips.filter(function (el) { return el.trim().length > 0; }).toString() });
                $.close(_this.INDEX);
                G.util.reload();
            }
        }
        else { // save info
            var arr = $.makeArray(form.quickselect);
            arr = $.grep(arr, function (item) {
                return item.checked;
            });
            arr = $.map(arr, function (item) {
                return item.value;
            });
            form.btn_submit.disabled = true;
            G.post({
                url: "/Member/UpdateMemberQuickSelect",
                data: {
                    QuickSelectIds: arr.join(",")
                },
                success: function () {
                    $.alert("保存成功!");
                },
                complete: function () {
                    form.btn_submit.disabled = false;
                }
            });
        }
    };

    return Info;
});