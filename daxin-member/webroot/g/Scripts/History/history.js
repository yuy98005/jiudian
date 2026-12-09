define([], function () {

    function History(d) {
        this.d = $(d);
        this.id = d.id;
        this.json = d.json;
        this.data = d.json.Data;
        this.param = this.json.Param;
        this.bet_status = d.json.Param.SettleStatus;
    }

    History.prototype.init = function () {
        var _this = this;
        this.dataListTbody = $("#dataListTbody");
        this.printForm = $("#printForm", this.d);
        this.printForm.validate({
            submitHandler: function () {
                _this.searchDetail();
            }
        });
        this.d.on("click", ".settle-status", function () {
            $(this).addClass("on").siblings().removeClass("on");
            _this.param = $.extend(_this.param, { SettleStatus: this.name });
            _this.do_change_settle();
        });

        this.d.on("click", "#game_list .item", function () {
            _this.change_game(this);
        });

        this.d.on("click", ".fn-view-serial", function () {
            $.dialog({
                title: "玩法明细",
                width: "650px",
                html: $("#tpl_serial").html(),
                json: "/App/GetBetChildList",
                param: this.name
            });
        });

        this.WinLoseStatus = $("#WinLoseStatus").on("change", function () {
            _this.get_pagedata_detail({ WinLoseStatus: this.value, pageindex: 1 });
        });

        this.page_betdetail = $("#page_betdetail").pagination({
            data: {
                recordCount: this.json.Data.RecordCount
            },
            done: function (pageindex, pagesize) {
                _this.get_pagedata_detail({ pageindex: pageindex, pagesize: pagesize });
            }
        });

        this.page_period = $("#page_period").pagination({
            data: {
                recordCount: this.json.Data.RecordCount
            },
            done: function (pageindex, pagesize) {
                _this.get_pagedata_period({ pageindex: pageindex, pagesize: pagesize });
            }
        });
        this.d.on('change', '#selectAll', function () {
            $("input:checkbox", _this.dataListTbody).prop("checked", this.checked);
        });
    };

    //切换输赢
    History.prototype.get_pagedata_detail = function (data) {
        var _this = this;
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Member/GetBetDateDetail",
            param: $.extend(this.json.Param, data),
            bd: $("#tbody"),
            jsonSuccess: function (x) {
                _this.page_betdetail.pagination({
                    data: {
                        pageIndex: x.Data.PageIndex,
                        recordCount: x.Data.RecordCount
                    }
                });
                _this.data = x.Data;
                x = G.format.historydetail(x);
                x.Data.gameid = this.param.gameid;
            },
            renderSuccess: function () {
                _this.dataListTbody = $("#dataListTbody");
            }
        });
    };

    History.prototype.get_pagedata_period = function (data) {
        var _this = this;
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Member/GetBetPeriodSummary",
            param: $.extend(this.json.Param, data),
            bd: $("#tbody"),
            jsonSuccess: function (x) {
                _this.page_period.pagination({
                    data: {
                        pageIndex: x.Data.PageIndex,
                        recordCount: x.Data.RecordCount
                    }
                });
            },
            renderSuccess: function () {
                _this.dataListTbody = $("#dataListTbody");
            }
        });
    };

    History.prototype.do_change_settle = function () {
        loadModule({
            html: $("#tpl_list").html(),
            jsondata: this.json,
            param: this.param,
            bd: $("#tbody")
        });
    };
    History.prototype.change_game = function (t) {
        $(t).addClass("active").siblings().removeClass("active");
        if (this.id == "history") {
            loadModule({
                html: $("#tpl_list").html(),
                json: "/App/GetHistory",
                param: { gameid: t.id },
                bd: $("#wrap_data"),
                jsonSuccess: function (x) {
                    return G.format.history(x);
                }
            });
        } else if (this.id == "history_date") {
            this.param = $.extend(this.param, { gameid: t.id });
            loadModule({
                html: $("#tpl_list").html(),
                json: "/Member/GetBetDateSummary",
                param: this.param,
                bd: $("#tbody"),
                jsonSuccess: function (x) {
                    return G.format.history_date(x);
                }
            });
        } else if (this.id == "history_detail") {
            this.param = $.extend(this.param, { gameid: t.id });
            this.get_pagedata_detail({ pageindex: 1 });
        } else if (this.id == "history_period") {
            this.param = $.extend(this.param, { gameid: t.id });
            this.get_pagedata_period({ pageindex: 1 });
        }
    };

    return History;
});
