// 报表使用的 ReportType 定义
RTSellReport = 4;
RTSellLedger = 5;

// 报表使用的 ChildType 定义
CTSellReportDefault = 20;
CTSellReportOuter = 21;
CTSellReportInner = 22;
CTSellReportOuterDateSummary = 23;
CTSellReportInnerMember = 24;
CTSellReportInnerDateSummary = 25;
CTSellLedgerDefault = 30;
CTSellLedgerMain = 31;
CTSellLedgerSub = 32;
CTSellLedgerDateSummary = 33;

define(["jquery-calendar"], function () {

    function Report(d) {
        this.d = $(d);
        this.json = d.json;
        this.param = this.json.Param;
        this.pagesize = null;
    }

    Report.prototype.init = function () {
        var _this = this;
        $(".datepicker", this.d).calendar({
            done: function (x) {
                $("#periodNo").html('<option value="0">全部</option>');
                _this.get_period();
            }
        }).val(this.now());
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        this.d.on("click", ".fn-view-report", function () {
            _this.viewreport(this);
        });

        this.d.on("click", ".fn-view-report-date", function () {
            _this.viewreportdate(this);
        });


        this.d.on("click", ".fn-view-ledger", function () {
            _this.view_ledger(this);
        });

        //列表背景變色
        this.d.on("click", ".hover tr", function () {
            $(this).toggleClass("checked");
        });

        this.reportresult = $("#reportresult").change(function () {
            _this.get_data({ reportResult: this.value });
        });

        this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function (pageindex) {
                _this.get_data({ pageindex: pageindex });
            }
        });

        this.get_period();
    };

    Report.prototype.get_period = function () {
        if ($("#periodNo").length) {
            loadModule({
                html: $("#tpl_period").html(),
                json: "/Report/GetPeriodData",
                bd: $("#periodNo"),
                param: {
                    Data: JSON.stringify({
                        startDate: this.form[0].startDate.value,
                        endDate: this.form[0].endDate.value
                    })
                }
            });
        }
    };

    Report.prototype.viewreport = function (t) {
        var _param = JSON.parse(t.getAttribute("param"));
        var data = $.extend({}, this.param, _param);

        //alert(data.sellcompanyid);
        //alert(data.sellaccountid);
        //alert(data.sellreporttypeid);
        //return;

        //if (data.betcount == 0) {
        //    alert("无补货注单");
        //    return;
        //}
        if (data.childtype == CTSellReportOuter || data.childtype == CTSellReportInnerMember) {
            // 意思分别是：
            // 点击 手动补货（也就是外调），这时需要跳转到外调的按日期的汇总
            // 点击 内调的某个会员，这时需要跳转到该会员的按日期的汇总
            G.util.setHash("#!report_sell.date|list?" + $.param(data));
        }
        else if (data.childtype == CTSellReportInner) {
            // 点击 总控间补货（也就是内调），这时需要继续显示内调的按会员的汇总
            G.util.setHash("#!report_sell.list?" + $.param(data));
        }
    };

    Report.prototype.viewreportdate = function (t) {
        var _param = JSON.parse(t.getAttribute("param"));
        var data = $.extend({}, this.param, _param);
        //alert(888);
        data.startDate = _param.reportday;
        data.endDate = _param.reportday;
        G.util.setHash("#!report_sell.detail?" + $.param(data));
    };

    Report.prototype.view_ledger = function (t) {
        var _param = JSON.parse(t.getAttribute("param"));
        var data = $.extend({}, this.param, _param);
        if (_param.childtype == CTSellLedgerSub) {
            // 显示注单按日期分类
            G.util.setHash("#!report_sell.date|list?" + $.param(data));
        } else {
            // 继续在分类账中显示子项分类
            G.util.setHash("#!report_sell.ledger?" + $.param(data));
        }
    };

    Report.prototype.now = function () {
        var date = new Date();
        var year = date.getFullYear();
        var month = date.getMonth() + 1;
        month = month < 10 ? '0' + month : month;
        var day = date.getDate();
        day = day < 10 ? '0' + day : day;
        return year + "-" + month + "-" + day;
    };

    Report.prototype.do_save = function () {
        var reportType = $("[name='reportType']:checked", this.d).val();
        if (reportType == RTSellReport) {
            // 补货：总账报表
            G.util.setHash("#!report_sell.list?" + this.form.serialize());
        }
        else {
            // 补货：分类账
            G.util.setHash("#!report_sell.ledger?" + this.form.serialize());
        }
    };

    Report.prototype.get_data = function (data) {
        var _this = this;
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Report/GetSellReportDetail",
            param: $.extend(this.param, data),
            bd: $("#tbody"),
            jsonSuccess: function (x) {
                _this.pager.pagination({
                    data: {
                        pageIndex: x.Data.PageIndex,
                        pageCount: x.Data.PageCount,
                        recordCount: x.Data.RecordCount
                    }
                });
            }
        });
    };

    return Report;
});