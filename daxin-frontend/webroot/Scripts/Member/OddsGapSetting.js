define([], function () {

    function OddsGapSetting(d) {
        this.d = $(d);
        this.json = d.json;
        this.param = d.json.Param;
    }

    OddsGapSetting.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        //切換遊戲
        this.d.on("change", ".fn-change-game", function () {
            var GameId = $(this).val();
            _this.get_data(GameId);
        });

        this.d.on("click", ".group-hd", function () {
            $(this).nextUntil("tr.group-hd").toggleClass("hide");
        });
    };

    OddsGapSetting.prototype.get_data = function (GameId) {
        var _this = this;
        loadModule({
            html: $("#tpl_odds_gap_setting_list").html(),
            json: "/Member/GetOddsGapSetting/",
            param: { MemberId: _this.param.memberid, GameId: GameId },
            bd: $("#tbody", _this.d)
        });
    };

    OddsGapSetting.prototype.do_save = function (form) {
        var _this = this;
        var data = {},
            OddsGapSetting = [],
            item = $(".gap1");

        data.MemberId = this.param.memberid; //账户ID
        data.GameId = $('.fn-change-game').val(); //遊戲ID

        $.each(item, function (i, d) {
            OddsGapSetting.push({
                MarketTypeId: $(d).attr('markettypeid'),
                Gap1: $(d).val(),
                Gap2: $("#" + $(d).attr("id").replace("gap1", "gap2")).val()
            });
        });

        data.OddsGapSetting = OddsGapSetting;

        function _save(safe_password) {
            form.btn_submit.disabled = true;

            G.post({
                url: "/Member/UpdateOddsGapSetting/",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("保存成功");
                    }
                },
                complete: function () {
                    form.btn_submit.disabled = false;

                    _this.get_data(data.GameId);
                }
            });
        }
        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    return OddsGapSetting;
});