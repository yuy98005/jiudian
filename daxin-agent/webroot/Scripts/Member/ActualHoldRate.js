define([], function () {

    function ActualHoldRate(d) {
        this.d = $(d);
        this.json = d.json;
        this.param = d.json.Param;
    }

    ActualHoldRate.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });
        
        //只允許輸入數字
        this.d.on("keydown", ":text", function (e) {
            var keyCode = e.keyCode;
            if (!e.shiftKey && (keyCode > 47 && keyCode < 58 || keyCode > 95 && keyCode < 106 || keyCode == 46 || keyCode == 8 || keyCode == 9 || keyCode == 13 || keyCode == 37 || keyCode == 39) || keyCode == 229 || keyCode == 231) {
                if (e.target.value == "" && (keyCode == 48 || keyCode == 96)) {
                    return false;
                } else {
                    return true;
                }
            } else {
                return false;
            }
        });

    };

    ActualHoldRate.prototype.do_save = function (form) {
        var _this = this;
        var data = {},
            ActualHoldRateSetting = [],
            item = $(".ActualHoldRate");

        data.MemberId = this.param.memberid; //账户ID

        $.each(item, function (i, d) {
            ActualHoldRateSetting.push({
                BalanceGroup: $(d).attr('BalanceGroup'),
                CompetitionId: $(d).attr('CompetitionId'),
                ActualHoldRate: $(d).val()
            });
        });

        data.ActualHoldRateSetting = ActualHoldRateSetting;

        function _save(safe_password) {
            form.btn_submit.disabled = true;
            G.post({
                url: "/Member/UpdateActualHoldRate/",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.close(_this.INDEX);
                        $.alert("保存成功");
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

    return ActualHoldRate;
});
