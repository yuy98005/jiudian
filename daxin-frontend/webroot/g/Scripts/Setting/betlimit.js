define([], function () {
    function BetLimit(d) {
        this.d = $(d);
    }

    BetLimit.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });
        this.d.on("change", "[name=CompanyId],[name=Competitions]", function () {
            var MemberId = $("[name=CompanyId]").val(),
                CompetitionId = $("[name=CompetitionId]").val();
            G.util.setHash("#!setting.betlimit?link=betlimit&MemberId=" + MemberId + "&CompetitionId=" + CompetitionId);
        });

        this.d.on('click', '#fn-check-allgame', function () {
            var status = $(this).prop('checked');
            $('[name="SyncGameIds"]').prop('checked', status);
        });
    };

    BetLimit.prototype.do_save = function (form) {
        var _this = this, arr = [];
        var data = {};

        data.CompanyId = $("[name=CompanyId]").val();
        data.CompetitionId = $("[name=CompetitionId]").val();

        var syncGameIds = (function () {
            var syncData = [];
            $.each($('input[name="SyncGameIds"]:checked'), function (i, item) {
                syncData.push(item.value);
            });
            return syncData;
        }());

        $("tbody tr", this.d).each(function () {
            var obj = {};
            $("input", this).each(function () {
                obj[this.name] = this.value;
            });
            if (obj.MarketTypeId != undefined) {
                arr.push(obj);
            }
        });

        $.extend(data, { Setting: arr }, { SyncGameIds: syncGameIds });

        function _save(safe_password) {
            form.btn_submit.disabled = true;
            G.post({
                url: "/SettingBetLimit/UpdateSetting",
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

    return BetLimit;
});