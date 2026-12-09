define([], function () {

    function Header(d) {
        this.d = $(d);
    }

    Header.prototype.init = function () {
        var _this = this;
        this.bd_betlist = $("#bd_betlist");
        this.bd_betitemlist = $("#bd_betitemlist").on("click", ".fn-close", function () {
            _this.bd_betitemlist.addClass("hide");
        });
        this.tpl_betitemlist = $("#tpl_betitemlist").html();
        $("#btn_refresh").click(function () {
            _this.getMemberInfo();
        });
        doc.bind("setbetlist", function (e, data) {
            _this.setBetList(data);
        });
        doc.bind("getMemberInfo", function () {
            _this.getMemberInfo();
        });
        doc.bind("change_hash", function (e, data) {
            G.util.setHash(data);
        });
        doc.bind("reload_game", function () {
            G.util.reload();
        });
        $("#nav").on("click", "a", function () {
            G.util.emit("restore");
        });
        this.getMemberInfo();
    };

    Header.prototype.getMemberInfo = function () {
        var _this = this;
        G.get({
            url: "/Member/MemberInfo",
            success: function (x) {
                $(["Credit", "Balance", "BetMoney"]).each(function (i, item) {
                    $("#" + item).html(Math.round(x.Data[item]));
                    _this.bd_betlist.html(template("tpl_betlist", x));
                });

                if (x.Data.IsPaused > 0) {
                    var target = $("#Credit");

                    if (!target[0]) {
                        target = $("#Balance");
                    }

                    if (target[0]) {
                        target.html(target.html() + " <span style=\"color:red;\">(停押)</span>");
                    }
                }
            }
        });
    };

    Header.prototype.setBetList = function (data) {
        var Data = {}, betmoney = 0, n = 0, arr_oddschange = [];
        $.each(data.BetItems, function (i, item) {
            if (item.Status == 1) {

                if (item.SubBetItem != null) {
                    betmoney = (item.SubBetItem.length * item.BetMoney);
                } else {
                    betmoney += item.BetMoney;
                }
                n += 1; //下注數量 (連碼只會等於1，其餘累加注單數量)

            } else if (item.Status == 3) {
                arr_oddschange.push(item);
            }
        });
        if (arr_oddschange.length) {
            doc.triggerHandler("reopen", [arr_oddschange]);
        }
        data.TotalCount = n;
        data.TotalBetMoney = betmoney;
        data.Period = data.PeriodNo;

        this.bd_betitemlist.html(G.util.compile(this.tpl_betitemlist, { Data: data }));
        this.bd_betitemlist.removeClass("hide");
    };

    return Header;

});