define(["jquery-ui"], function () {

    function HoldMoneyDiscount(d) {
        this.d = $(d);
        this.json = d.json;
        this.param = d.json.Param;
    }

    HoldMoneyDiscount.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        this.tpl_list = $("#tpl_list", this.d).html();
        this.tbody = $("#tbody", this.d);

        this.d.on("input", ".positive", function (e) {
            var v = this.value;
            v = v.replace(/\D/g, '');
            v = v.replace(/^0+(?=\d)/, '');
            this.value = v;
        });

        this.d.on("focusin", ".MarketTypeId", function (e) {
            var pre_set = $("#pre_set", this.d).prop("checked");
            var pre_money = $("#pre_money", this.d).val();
            if (pre_set && pre_money) {
                this.value = pre_money;
            }
        });

        this.d.on("change", ".fn-change-game", function () {
            _this.get_data();
        })

        this.get_data();
    };

    HoldMoneyDiscount.prototype.get_data = function () {
        var _this = this;
        var param = {
            MemberId: $("#MemberId").val(),
            GameId: $("#GameId").val() || _this.get_default_game_id(),
        }
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Member/GetHoldMoneyDiscount",
            param: param,
            bd: $("#tbody"),
            jsonSuccess: function (x) {
                _this.render_games(x.Data.Games);
            }
        });
    };

    HoldMoneyDiscount.prototype.get_default_game_id = function () {
        var win = $("#ifr_main", window.top.document)[0].contentWindow;
        return win.Global.GameId;
    };

    HoldMoneyDiscount.prototype.render_games = function (games) {
        var $select = $("#GameId", this.d);
        var current = $select.val() || this.get_default_game_id();
        var html = "";
        $.each(games, function (i, item) {
            html += '<option value="' + item.GameId + '"' + (current && current == item.GameId ? " selected" : "") + '>' + item.GameName + '</option>';
        });
        $select.html(html);
    };

    HoldMoneyDiscount.prototype.do_save = function () {
        var _this = this;
        var MarketTypeIdData = [];
        $.each($(".MarketTypeId"), function (i, d) {
            MarketTypeIdData.push({
                MarketTypeId: $(this).data("market-type-id"),
                DiscountRate: parseInt($(this).val())
            });
        })
        var data = {
            MemberId: $("#MemberId").val(),
            GameId: $("#GameId").val(),
            Data: MarketTypeIdData
        }

        function _save(safe_password) {
            $(":submit", _this.form).prop("disabled", true);
            G.post({
                url: "/Member/UpdateHoldMoneyDiscount",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("保存成功!", function (index) {
                            $.close(index);
                            $.close(_this.INDEX);
                        });
                    }
                },
                complete: function () {
                    $(":submit", _this.form).prop("disabled", false);
                }
            });
        }

        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    return HoldMoneyDiscount;
});
