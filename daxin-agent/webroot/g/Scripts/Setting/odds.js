define([], function () {


    function SettingOdds(d) {
        this.d = $(d);
        this.Data = d.json.Data;
    }

    SettingOdds.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });
        this.d.on("change", ":text,.data-IsAllowOverOdds", function () {
            _this.update_origin(this);
        });

        this.d.on('click', '#fn-check-allgame', function () {
            var status = $(this).prop('checked');
            $('[name="SyncGameIds"]').prop('checked', status);
        });

        this.d.on("change", "[name=CompanyId]", function () {
            G.util.setHash("#!setting.odds|odds?link=odds&MemberId=" + this.value);
        });
    };

    SettingOdds.prototype.update_origin = function (t) {
        var arr = JSON.parse(t.getAttribute("index"));

        if ($(t).attr('data-MaxOdds') == "true") {
            this.Data.SettingOddsWaterRate[0][arr[0]].MaxOdds = t.value;
        } else if ($(t).attr('data-BackendMaxOdds') == "true") {
            this.Data.SettingOddsWaterRate[0][arr[0]].BackendMaxOdds = t.value;
        } else if ($(t).hasClass("data-IsAllowOverOdds")) {
            this.Data.IsAllowOverOdds = t.value == "1";
        } else {
            this.Data.SettingOddsWaterRate[arr[1]][arr[0]][t.name] = t.value;
        }
    };

    SettingOdds.prototype.do_save = function (form) {
        var data = {};

        var syncGameIds = (function () {
            var syncData = [];
            $.each($('input[name="SyncGameIds"]:checked'), function (i, item) {
                syncData.push(item.value);
            });
            return syncData;
        }());

        var settingOddsWaterRate = [];
        $.each(this.Data.SettingOddsWaterRate, function (i, item) {
            $.each(item, function (j, _item) {
                settingOddsWaterRate.push(_item);
            });
        });
        $.extend(data, { SettingOddsWaterRate: settingOddsWaterRate }, { SyncGameIds: syncGameIds });

        data.MemberId = this.Data.MemberId;
        data.IsAllowOverOdds = this.Data.IsAllowOverOdds;

        function _save(safe_password) {
            form.btn_submit.disabled = true;
            G.post({
                url: "/SettingOddsWater/UpdateSettingOdds",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("修改成功!");
                        G.util.reload();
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

    return SettingOdds;
});