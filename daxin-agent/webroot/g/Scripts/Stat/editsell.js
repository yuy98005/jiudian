define([], function () {
    function EditSell(d) {
        this.d = $(d);
    }

    EditSell.prototype.init = function () {
        var _this = this;

        $("[name=BetMoney]", this.d).focus();

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        this.d.on("click", ".fn-close", function () {
            $.close(_this.INDEX);
        });
    };

    EditSell.prototype.do_save = function (form) {
        var _this = this;
        var data = $.unparam($(form).serialize());
        form.btn_confirm_edit_sell.disabled = true;
        G.post({
            url: "/Stat/UpdateCompanyOuterBet",
            data: { BetData: JSON.stringify(data) },
            success: function () {
                $.alert("修改成功!");
                G.util.reload();
                $.close(_this.INDEX);
            },
            complete: function () {
                form.btn_confirm_edit_sell.disabled = false;
            }
        });
    };

    return EditSell;
});
