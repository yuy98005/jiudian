define([], function () {
    function Stat(d) {
        this.d = $(d);
        this.oddsDelta = G.oddsDelta || 0.005;
        this.data = d.json.Data;
        this.param = d.json.Param;
        this.PeriodId = this.data.CurrentPeriodNo;
        this.status = this.data.CurrentPeriod.IsOpened;
        this.is_allow_sell = this.data.IsAllowSell;
    }

    Stat.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.doSave(form);
            }
        });
        this.betno = {};
        this.tbody = $("#bd_stat_body");
        this.tpl_list = $("#tpl_list").html();
        this.bd_package_handicap_info = $("#bd_package_handicap_info");
        this.tpl_package_handicap_info = $("#tpl_package_handicap_info").html();
        this.bd_company_list = $("#bd_company_list");
        this.tpl_company_list = $("#tpl_company_list").html();
        this.bd_doubledragondata = $("#bd_doubledragondata");
        this.tpl_doubledragondata = $("#tpl_doubledragondata").html();

        this.bd_fantandata = $("#bd_fantandata");
        this.tpl_fantandata = $("#tpl_fantandata").html();

        this.bd_zonehedata = $("#bd_zonehedata");
        this.tpl_zonehedata = $("#tpl_zonehedata").html();

        this.odds_step = $("#odds_step").on("change", function () {
            _this.oddsDelta = this.value * 1;
            G.oddsDelta = _this.oddsDelta;
        }).val(G.oddsDelta || this.oddsDelta);
        this.odds_step_val = G.odds_step * 1;
        this.subCompanyId = $("#subCompanyId").val();
        this.summoney = $(".summoney", this.d);
        this.bd_periodinfo = $("#bd_periodinfo");
        this.tpl_periodinfo = $("#tpl_periodinfo").html();
        this.form = $('form', this.d);
        this.handicap = $('[name=handicapId]', this.form);
        this.d.on('click', '.subnav .item', function () {
            var href = $(this).data('href');
            if (_this.subCompanyId) {
                G.util.setHash(href + "&subCompanyId=" + _this.subCompanyId);
            } else {
                G.util.setHash(href);
            }
        });
        this.form.on('change', 'select,:radio', function () {
            if (this.id === 'sel_timespan') {
                _this.timespan = Number(this.value);
                doc.triggerHandler('updateTimespan', [_this.timespan]);
                return;
            } else if (this.id === 'subCompanyId') {
                _this.subCompanyId = this.value;
                G.util.global_prop({ key: "subcompanyid", val: this.value });
                _this.doRefreshPage({
                    subCompanyId: _this.subCompanyId
                });
                return false;
            } else if (this.name === 'marketTypeIds') {
                return;
            }
            _this.refresh();
        });
        this.d.on("change", ":radio[name=marketTypeIds]", function () {
            _this.param.marketTypeIds = this.value;
            doc.triggerHandler("loop");
        });
        this.d.on("click", ".fn-itemodds", function () {
            _this.doChangeOdds(this);
        });
        this.d.on("click", ".fn-refresh", function () {
            doc.triggerHandler("loop");
        });
        this.d.on("click", ".fn-view", function () {
            _this.doViewDetail(this);
        });
        doc.on("refresh.liability", function () {
            _this.refresh();
        });
        this.d.on("click", ".fn-sell", function () {
            _this.doSellBet(this);
        });
        this.d.on("click", ".fn-company-sell", function () {
            if (_this.subCompanyId !== '0' && typeof (_this.subCompanyId) !== 'undefined') {
                return false;
            }
            _this.doCompanySellBet(this);
        });
        this.d.on('click', '.fn-sell-detail', function () {
            var data = _this.d[0].json.Data;
            G.util.setHash("#!stat.detail?" +
                "&TodayProfit=" + data.TodayProfit +
                "&DrawPeriodId=" + data.LastDrawPeriodNo +
                "&PeriodNo=" + data.CurrentPeriodNo +
                "&MarketTypeIds=" + _this.param.marketTypeIds
            );
        });

        $("tr[class=betnos]", this.d).each(function (i) {
            var $this = $(this);
            _this.betno[this.id] = $this.attr('oddsValue');
        });
    };

    Stat.prototype.doSellBet = function (t) {
        // if (!this.status) { return; }
        if (!this.is_allow_sell) { return; }
        var tr = t.parentNode.parentNode, data = {
            betNo: tr.id || tr.getAttribute("_id"),
            handicapId: this.handicap.val(),
            link: this.param.link,
            betChildIds: tr.getAttribute('betchildids'),
            caller: 2,
            periodNo: this.PeriodId,
            handicapIds: this.data.HandicapIds
        };
        $.dialog({
            title: "后台补货",
            width: 500,
            module: "monitor",
            html: "sellbet",
            json: "sellbet",
            param: data
        });
    };

    Stat.prototype.doCompanySellBet = function (t) {
        // TODO: check if has any limitation
        // if (!this.status) { return; }
        if (!this.is_allow_sell) { return; }
        var tr = t.parentNode.parentNode,
            data = {
                betNo: tr.id || tr.getAttribute("_id"),
                handicapId: this.handicap.val(),
                subCompanyId: this.subCompanyId,
                link: this.param.link,
                betChildIds: tr.getAttribute('betchildids'),
                caller: 2,
                SellMoney: t.innerHTML
            };
        $.dialog({
            title: "后台补货",
            module: "monitor",
            html: "companysellbet",
            json: "companysellbet",
            param: data
        });
    };

    Stat.prototype.doViewDetail = function (t) {
        var data = {
            betNo: t.parentNode.parentNode.id,
            pagesize: 20,
            action: "stat.detail",
            subCompanyId: this.subCompanyId,
            betChildIds: t.parentNode.parentNode.getAttribute('betchildids')
        };
        $.dialog({
            title: "注单列表",
            width: 1080,
            module: "monitor",
            html: "detail",
            json: "detail",
            param: data
        });
    };

    Stat.prototype.doChangeOdds = function (t) {
        if (!this.status) { return; }
        var _this = this,
            betno = t.parentNode.getAttribute("betno"),
            oddsDelta = t.name == 1 ? this.oddsDelta : this.oddsDelta * -1,
            data = {
                oddsDelta: oddsDelta,
                subCompanyId: this.subCompanyId,
                periodNo: this.PeriodId
            };
        if (betno != undefined) {
            data.betNos = JSON.stringify([betno]);
        } else {
            data.betNos = JSON.stringify(this.BETNOS);
        }

        G.post({
            url: "/Monitor/UpdateOdds",
            data: data,
            success: function () {
                _this.refresh();
            }
        });
    };

    Stat.prototype.refresh = function () {
        var _this = this, data = this.form.serialize() + "&refresh=1";
        G.get({
            scope: this,
            url: "/Stat/GetBetData",
            data: data,
            success: function (x) {
                if (!_this.PeriodId || !_this.d) return;
                if (_this.PeriodId != x.Data.CurrentPeriodNo) {
                    if (_this.PeriodId == 0 || x.Data.CurrentPeriodNo == 0) {
                        G.util.reload();
                    } else {
                        _this.render(x);
                        document.getElementById("PeriodId").innerHTML = x.Data.CurrentPeriodNo;
                        _this.PeriodId = x.Data.CurrentPeriodNo;
                    }
                } else {
                    _this.render(x);
                }
                _this.d[0].json = G.format.stat(x);
                document.getElementById("TodayProfit").innerHTML = G.util.format_profit_color(x.Data.TodayProfit);
            }
        });
    };

    Stat.prototype.render = function (x) {
        //x.Data.OddsData[1].Odds = Math.random().toFixed(2);
        var _this = this, is_reload = false;
        x.Data.Status = x.Data.CurrentPeriod.IsOpened;
        if (this.data.CurrentPeriodNo != x.Data.CurrentPeriodNo && x.Data.CurrentPeriod.PeriodStatus == 1 || this.data.LastDrawPeriodNo != x.Data.LastDrawPeriodNo) {
            this.doRefreshPage();
            this.data.CurrentPeriodNo = x.Data.CurrentPeriodNo;
            this.data.LastDrawPeriodNo = x.Data.LastDrawPeriodNo;
            is_reload = true;
        } else {
            doc.triggerHandler("updateOpenTime", [x.Data]);
        }

        if (!is_reload) {
            this.updatePeriodInfo(x);
            is_reload = false;
        }
        this.setStatus(x.Data.CurrentPeriod.IsOpened);
        this.updateSumMoney(x);

        loadModule({
            html: this.tpl_list,
            jsondata: x,
            param: this.param,
            bd: this.tbody
        });
        this.markChangedOdds(x);

    };

    Stat.prototype.updatePeriodInfo = function (data) {
        data.defaultTimespan = this.timespan;
        loadModule({
            html: "/Htmls/Stat/periodinfo.html",
            bd: this.bd_periodinfo,
            jsondata: data,
            param: this.param
        });
    };

    Stat.prototype.setStatus = function (Status) {
        if (this.status == Status) { return; }
        this.status = Status;
        this.d[Status ? 'removeClass' : 'addClass']("handicap-closed");
    };

    Stat.prototype.updateSumMoney = function (x) {
        var SumMoney = x.Data.SumMoney;
        this.summoney.each(function (i) {
            this.innerHTML = G.util.format_thousands(G.util.evenRound(SumMoney[i]));
        });
    };

    Stat.prototype.markChangedOdds = function (x) {
        if (!this.data) {
            G.util.reload();
            return;
        }
        var _this = this, n = 0;

        if (this.PeriodId != x.Data.CurrentPeriodNo) {
            this.betno = {};
        }

        $.each(x.Data.Datas, function (i, item) {
            if (_this.betno[item.BetNo]) {
                if (_this.betno[item.BetNo] != item.Odds) {
                    $("#" + item.BetNo).addClass("flag-oddschange");
                    n++;
                }
            }
            _this.betno[item.BetNo] = item.Odds;
        });
        if (n && this.status) {
            this.d.addClass("oddschange").delay(5000).queue(function () {
                _this.d.removeClass("oddschange").dequeue();
            });
        }
    };
    Stat.prototype.doRefreshPage = function (param) {
        var _this = this;
        var params = $.extend(this.param, param || {});
        G.get({
            url: "/Stat/GetBetData",
            data: params,
            success: function (x) {
                _this.doUpdateDoubleDragonData(x);
                _this.doUpdatePackageHandicapInfo(x);
                _this.doUpdateCompanyList(x);
                _this.render(x);
            }
        });
    };

    Stat.prototype.doUpdateDoubleDragonData = function (data) {
        loadModule({
            html: this.tpl_doubledragondata,
            bd: this.bd_doubledragondata,
            jsondata: data,
            param: this.param
        });
    };

    Stat.prototype.doUpdateFantanData = function (data) {
        loadModule({
            html: this.tpl_fantandata,
            bd: this.bd_fantandata,
            jsondata: data,
            param: this.param
        });
    };

    Stat.prototype.doUpdatePackageHandicapInfo = function (data) {
        loadModule({
            html: this.tpl_package_handicap_info,
            bd: this.bd_package_handicap_info,
            jsondata: data,
            param: this.param
        });
    };

    Stat.prototype.doUpdateCompanyList = function (data) {
        if (this.tpl_company_list) {
            loadModule({
                html: this.tpl_company_list,
                bd: this.bd_company_list,
                jsondata: data,
                param: this.param
            });
        }
    };

    return Stat;
});