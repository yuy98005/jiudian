define(["jquery-calendar"], function () {
  // 报表使用的 ReportType 定义
  var RTReport = 0;
  var RTLedger = 1;
  var RTLedgerLarger = 2;
  var RTMyHold = 3;
  var RTContribution = 7;
  var RTBackendReport = 8;
  var RTMonthlyReport = 9;
  var RTCrossHoldReport = 10;
  var RTDiscount = 11;

  // 报表使用的 ChildType 定义
  var CTReportDefault = 0;
  var CTReportBanker = 1;
  var CTReportDirectMember = 2;
  var CTReportSell = 3;
  var CTReportMember = 4;
  var CTReportMemberSummary = 5;
  var CTReportMemberDetail = 6;
  var CTLedgerAccountDefault = 10;
  var CTLedgerAccountMain = 11;
  var CTLedgerAccountSub = 12;
  var CTLedgerLargerDefault = 13;
  var CTLedgerLargerMain = 14;
  var CTLedgerLargerDetail = 15;
  var CTContributionDataSummary = 34;

  function Report(d) {
    this.d = $(d);
    this.id = d.id;
    this.json = d.json;
    this.param = this.json.Param;
    this.pagesize = null;
  }

  Report.prototype.init = function () {
    var _this = this;
    this.gameIds_hf = "";
    this.gameIds_six = "";
    this.parent_periodNo = "" || this.param.periodNo; //一開始查報表是否有帶入periodNo
    this.datepicker = $(".datepicker", this.d)
      .calendar({
        done: function (x) {
          $("#periodNo").html('<option value="0">全部</option>');
          _this.get_period();
        },
      })
      .val(this.now());
    this.form = $("form", this.d);
    this.form.validate({
      submitHandler: function (form) {
        _this.do_save(form);
      },
    });

    if (this.id == "report") {
      this.get_game_checklist();
    }

    this.game_list = $("#game_list").on("click", ".item", function () {
      if (this.getAttribute("id") == "0") {
        return;
      }
      $(this).addClass("active").siblings().removeClass("active");
      if (_this.parent_periodNo == "0") {
        //一開始有帶期數，點選彩種做搜尋就不清除期數參數
        _this.param.periodNo = "0";
      }
      _this.get_data({
        pageindex: 1,
        pagesize: _this.pagesize,
        gameId: this.id,
        periodNo: _this.param.periodNo,
      });
    });

    //重新排序
    this.d.on("click", ".fn-reorder", function () {
      _this.param.SortKey = $("input[name='SortKey']:checked").val();
      _this.param.SortSequence = $("input[name='SortSequence']:checked").val();
      if (_this.param.reportType == RTCrossHoldReport) {
        //跨盤報表
        G.util.setCookie(
          "reportSort_CrossHoldReport",
          _this.param.SortKey + "," + _this.param.SortSequence,
        );
      } else {
        G.util.setCookie(
          "reportSort",
          _this.param.SortKey + "," + _this.param.SortSequence,
        );
      }
      G.util.setHash("#!profit_report.list?" + $.param(_this.param));
    });

    this.d.on("click", ".fn-view-report", function () {
      _this.viewreport(this);
    });

    this.d.on("click", ".fn-view-myhold", function () {
      _this.viewmyhold(this);
    });

    this.d.on("click", ".fn-view-ledger", function () {
      _this.view_ledger(this);
    });

    this.d.on("click", ".fn-view-contribution", function () {
      _this.view_contribution(this);
    });

    this.d.on("change", ".checkbox_game", function () {
      _this.is_select_all();
    });
    this.d.on("change", ".checkbox_backend", function () {
      _this.is_backend_select_all();
    });

    this.d.on("click", ".fn-date", function () {
      var element = this;
      _this.datepicker.each(function (i) {
        this.value = _this.get_date(element.name)[i];
      });
      _this.get_period();
    });

    // 包牌明細
    this.d.on("click", ".openPackageDetail", function () {
      var serialno = $(this).parent().attr("serialno");
      var packagecount = $(this).parent().attr("packagecount");
      var gameid = $(this).parent().attr("gameid");
      var periodno = $(this).parent().attr("periodno");
      var isprint = $(this).parent().attr("isprint");
      var memberId = $("input[name=MemberId]").val();
      var obj = {
        GameId: gameid,
        PeriodNo: periodno,
        SerialNo: serialno,
        PackageCount: packagecount,
        PageIndex: 1,
        IsPrint: isprint,
        MemberId: memberId,
      };
      _this.popUpOpenPackageDetail(obj);
    });

    this.d.on("click", ".fn-view-serial", function () {
      var param = JSON.parse(JSON.stringify(_this.param));
      $.dialog({
        title: "玩法明细",
        width: "650px",
        html: $("#tpl_serial").html(),
        json: "/Report/GetReportBetDetailSerial",
        param: $.extend(param, $.unparam(this.name)),
      });
    });

    this.d.on("click", ".fn-view-serial-marksix", function () {
      var param = JSON.parse(JSON.stringify(_this.param));
      var parent_json = _this.json;
      var index = $(this).data("index");
      $.dialog({
        title: "玩法明细",
        width: "1400px",
        html: $("#tpl_serial_marksix").html(),
        json: "/Report/GetReportBetDetailSerial",
        param: $.extend(param, $.unparam(this.name)),
        jsonSuccess: function (x) {
          x.Data.LevelHigh = parent_json.Data.LevelHigh;
          x.Data.LevelLow = parent_json.Data.LevelLow;
          x.Data.HandicapId = parent_json.Data.DataList[index].HandicapId; //盤口
          x.Data.MemberWaterRate =
            parent_json.Data.DataList[index].MemberWaterRate; //會員退水
          x.Data.SettleStatus = parent_json.Data.DataList[index].SettleStatus; //是否結算
          x.Data.IsCancel = parent_json.Data.DataList[index].IsCancel; //是否註銷

          $.each(x.Data.ChildDatas, function (i, d) {
            d.Parent = [];
            if (x.Data.BetNo == 2122 || x.Data.BetNo == 2132) {
              d.FinalOddsIdx = 1;
            }

            for (var i = 9; i > 0; i--) {
              var str = "";

              if (d["Lv" + i + "Id"] == 0) {
                str = "-";
              } else {
                str =
                  d.FinalOddsIdx == 2
                    ? d["Lv" + i + "Odds2"]
                    : d["Lv" + i + "Odds1"];
                if (
                  d.Odds2 > 0 &&
                  (x.Data.BetNo == 2122 || x.Data.BetNo == 2132)
                ) {
                  str += "<br/>" + d["Lv" + i + "Odds2"];
                }
              }
              d.Parent.push(str);
            }

            var CompanyOddsStr =
              d.FinalOddsIdx == 2 ? d.CompanyOdds2 : d.CompanyOdds1;
            var BackendMaxOddsStr =
              d.FinalOddsIdx == 2 ? d.BackendMaxOdds2 : d.BackendMaxOdds1;
            d.Parent.push(
              CompanyOddsStr +
                (d.Odds2 > 0 && (x.Data.BetNo == 2122 || x.Data.BetNo == 2132)
                  ? "<br/>" + d.CompanyOdds2
                  : ""),
            );
            d.Parent.push(
              BackendMaxOddsStr +
                (d.Odds2 > 0 && (x.Data.BetNo == 2122 || x.Data.BetNo == 2132)
                  ? "<br/>" + d.BackendMaxOdds2
                  : ""),
            );
          });
          return x;
        },
      });
    });

    this.d.on("click", ".fn-toggle-hide", function () {
      _this.d.toggleClass(this.name);
    });

    this.d.on("click", ".fn-path-back", function () {
      var link = $("a", this.parentNode);
      if (link.last().length) {
        _this.param.gameId = "";
        if (_this.parent_periodNo == "0") {
          //一開始有帶期數，返回時就不清除期數參數
          _this.param.periodNo = "0";
        }
        delete _this.param.reportResult; //移除下注結果參數
        delete _this.param.betway; //移除補貨狀態參數
        link.last().click();
      } else {
        G.util.setHash("#!" + this.name);
      }
    });

    this.d.on("change", ".fn-changeResultType", function () {
      var obj = {};
      var reportResult = $("#reportresult", this.d).val();
      if (reportResult) {
        obj.reportResult = reportResult;
      }

      var betway = $("#betway", this.d).val();
      if (betway) {
        obj.betway = betway;
      }
      obj.pageindex = 1;
      obj.pagesize = _this.pagesize;

      _this.get_data(obj);
    });

    this.pager = $("#pager").pagination({
      //明細
      data: {
        pageCount: this.json.Data.PageCount,
        recordCount: this.json.Data.RecordCount,
        pageSize: this.json.Data.PageSize,
      },
      done: function (pageindex, pagesize) {
        _this.pagesize = pagesize;
        _this.get_data({ pageindex: pageindex, pagesize: pagesize });
      },
    });

    this.summary_pager = $("#summary_pager").pagination({
      //總帳分頁
      data: {
        pageCount: this.json.Data.PageCount,
        recordCount: this.json.Data.RecordCount,
        pageSize: this.json.Data.PageSize,
        pageIndex: this.json.Data.PageIndex,
      },
      done: function (pageindex, pagesize) {
        _this.pagesize = pagesize;
        _this.get_summary_data({ pageindex: pageindex, pagesize: pagesize });
      },
    });

    this.ledger_summary_pager = $("#ledger_summary_pager").pagination({
      //分類帳分頁
      data: {
        pageCount: this.json.Data.PageCount,
        recordCount: this.json.Data.RecordCount,
        pageSize: this.json.Data.PageSize,
        pageIndex: this.json.Data.PageIndex,
      },
      done: function (pageindex, pagesize) {
        _this.pagesize = pagesize;
        _this.get_ledger_summary_data({
          pageindex: pageindex,
          pagesize: pagesize,
        });
      },
    });

    this.myhold_pager = $("#myhold_pager").pagination({
      //佔成分頁
      data: {
        pageCount: this.json.Data.PageCount,
        recordCount: this.json.Data.RecordCount,
        pageSize: this.json.Data.PageSize,
        pageIndex: this.json.Data.PageIndex,
      },
      done: function (pageindex, pagesize) {
        _this.pagesize = pagesize;
        _this.get_myhold_summary_data({
          pageindex: pageindex,
          pagesize: pagesize,
        });
      },
    });

    this.larger_pager = $("#larger_pager").pagination({
      //大項分類帳分頁
      data: {
        pageCount: this.json.Data.PageCount,
        recordCount: this.json.Data.RecordCount,
        pageSize: this.json.Data.PageSize,
        pageIndex: this.json.Data.PageIndex,
      },
      done: function (pageindex, pagesize) {
        _this.pagesize = pagesize;
        _this.get_larger_summary_data({
          pageindex: pageindex,
          pagesize: pagesize,
        });
      },
    });

    this.member_summary_pager = $("#member_summary_pager").pagination({
      //會員依日期分頁
      data: {
        pageCount: this.json.Data.PageCount,
        recordCount: this.json.Data.RecordCount,
        pageSize: this.json.Data.PageSize,
        pageIndex: this.json.Data.PageIndex,
      },
      done: function (pageindex, pagesize) {
        _this.pagesize = pagesize;
        _this.get_member_summary_data({
          pageindex: pageindex,
          pagesize: pagesize,
        });
      },
    });

    this.contribution_pager = $("#contribution_pager").pagination({
      //貢獻度分頁
      data: {
        pageCount: this.json.Data.PageCount,
        recordCount: this.json.Data.RecordCount,
        pageSize: this.json.Data.PageSize,
        pageIndex: this.json.Data.PageIndex,
      },
      done: function (pageindex, pagesize) {
        _this.pagesize = pagesize;
        _this.get_contribution_data({
          pageindex: pageindex,
          pagesize: pagesize,
        });
      },
    });
    //this.get_period();

    this.d.on("click", ".btn_select_all", function () {
      //全部选择
      _this.game_select_hf(true);
      _this.game_select_six(true);
      _this.game_select_seven(true);
      _this.game_select_competition(true);
      _this.game_bingo(true);
      _this.get_period();
      $(".btn_select_none").removeClass("btn");
      $(".btn_select_all").addClass("btn");
      $(".checkbox_all").prop("checked", true); //打勾
      $(".checkbox_all_none").prop("checked", false); //取消打勾
    });

    this.d.on("click", ".btn_select_none", function () {
      //全部不选择
      _this.game_select_hf(false);
      _this.game_select_six(false);
      _this.game_select_seven(false);
      _this.game_select_competition(false);
      _this.game_bingo(false);
      _this.get_period();
      $(".btn_select_none").addClass("btn");
      $(".btn_select_all").removeClass("btn");
      $(".checkbox_all").removeAttr("checked");
      $(".checkbox_all_none").prop("checked", true); //打勾
    });
    this.d.on("click", ".btn_select_backend_all", function () {
      //总控全部选择
      //_this.game_select_hf(true);
      //_this.get_period();
      $(".checkbox_backend").prop("checked", true); //打勾
      $(".btn_select_backend_none").removeClass("btn");
      $(".btn_select_backend_all").addClass("btn");
    });
    this.d.on("click", ".btn_select_backend_none", function () {
      //全部不选择
      //_this.game_select_hf(false);
      //_this.get_period();
      $(".checkbox_backend").removeAttr("checked");
      $(".btn_select_backend_none").addClass("btn");
      $(".btn_select_backend_all").removeClass("btn");
    });

    this.d.on("click", "[balancegroup_all=1]", function () {
      //高频彩全部选择
      if (this.checked) {
        _this.game_select_hf(true);
        _this.get_period();
        $("[balancegroup_all_none=1]").prop("checked", false); //取消打勾
        $(".btn_select_none").removeClass("btn");
      }
    });

    this.d.on("click", "[balancegroup_all_none=1]", function () {
      //高频彩全部不选择
      if (this.checked) {
        _this.game_select_hf(false);
        _this.get_period();
        $("[balancegroup_all=1]").prop("checked", false); //打勾
        $(".btn_select_all").removeClass("btn");
        $(".reportType7").addClass("hide");
      }
    });

    this.d.on("click", "[balancegroup_all=3]", function () {
      //六合彩全部选择
      if (this.checked) {
        _this.game_select_six(true);
        _this.get_period();
        $("[balancegroup_all_none=3]").prop("checked", false); //取消打勾
        $(".btn_select_none").removeClass("btn");
      }
    });

    this.d.on("click", "[balancegroup_all_none=3]", function () {
      //六合彩全部不选择
      if (this.checked) {
        _this.game_select_six(false);
        _this.get_period();
        $("[balancegroup_all=3]").prop("checked", false); //打勾
        $(".btn_select_all").removeClass("btn");
      }
    });

    this.d.on("click", "[balancegroup_all=4]", function () {
      //七星彩全部选择
      if (this.checked) {
        _this.game_select_seven(true);
        _this.get_period();
        $("[balancegroup_all_none=4]").prop("checked", false); //取消打勾
        $(".btn_select_none").removeClass("btn");
      }
    });

    this.d.on("click", "[balancegroup_all_none=4]", function () {
      //七星彩全部不选择
      if (this.checked) {
        _this.game_select_seven(false);
        _this.get_period();
        $("[balancegroup_all=4]").prop("checked", false); //打勾
        $(".btn_select_all").removeClass("btn");
      }
    });

    this.d.on("click", "[balancegroup_all=7]", function () {
      //對戰全部选择
      if (this.checked) {
        _this.game_select_competition(true);
        _this.get_period();
        $("[balancegroup_all_none=7]").prop("checked", false); //取消打勾
        $(".btn_select_none").removeClass("btn");
      }
    });

    this.d.on("click", "[balancegroup_all_none=7]", function () {
      //對戰彩全部不选择
      if (this.checked) {
        _this.game_select_competition(false);
        _this.get_period();
        $("[balancegroup_all=7]").prop("checked", false); //打勾
        $(".btn_select_all").removeClass("btn");
      }
    });

    this.d.on("click", "[balancegroup_all=8]", function () {
      //賓果彩全部选择
      if (this.checked) {
        _this.game_bingo(true);
        _this.get_period();
        $("[balancegroup_all_none=8]").prop("checked", false); //取消打勾
        $(".btn_select_none").removeClass("btn");
      }
    });

    this.d.on("click", "[balancegroup_all_none=8]", function () {
      //賓果彩全部不选择
      if (this.checked) {
        _this.game_bingo(false);
        _this.get_period();
        $("[balancegroup_all=8]").prop("checked", false); //打勾
        $(".btn_select_all").removeClass("btn");
      }
    });

    //列表背景變色
    this.d.on("click", ".hover tr", function () {
      $(this).toggleClass("checked");
    });

    this.d.on("change", ".fn-reportType", function () {
      var value = $(this).val();
      var is_RTBackendReport = value == RTBackendReport; //是否為總控總報表
      var is_RTMonthlyReport = value == RTMonthlyReport; //是否為月報表
      var is_RTCrossHoldReport = value == RTCrossHoldReport; //是否為跨盘占成报表
      var is_RTDiscount = value == RTDiscount; //是否為股份货量比

      //總控總報表、月報表或股份货量比，一律只顯示已結算
      if (is_RTBackendReport || is_RTMonthlyReport || is_RTDiscount) {
        $(".lb_settleStatus0").hide();
        $("input[name=settleStatus][value=1]").prop("checked", true);
      } else {
        $(".lb_settleStatus0").show();
      }

      //月報表，賽事時間格式切換
      $("input[name=moneyType][value=0]").prop("checked", true);
      $("[id^='moneyType']")[is_RTMonthlyReport ? "addClass" : "removeClass"](
        "hide",
      );
      $(".tr_monthly_game_time")[
        is_RTMonthlyReport ? "removeClass" : "addClass"
      ]("hide");
      $(".tr_game_time,.tr_periodNo,tr_settleStatus")[
        !is_RTMonthlyReport ? "removeClass" : "addClass"
      ]("hide");

      //跨盘占成报表，取消非六合彩種選取
      if (is_RTCrossHoldReport) {
        $(".checkbox_game[gamegroup='3']").prop("checked", true);
        $(".checkbox_game:not([gamegroup='3'])").prop("checked", false);
        _this.is_select_all();
      }
    });
  };

  Report.prototype.get_period = function () {
    var n_hf = $("[gameGroup=1]:checked").length;
    var n_six = $("[gameGroup=3]:checked").length;
    var n_seven = $("[gameGroup=4]:checked").length;
    var n_competition = $("[gameGroup=7]:checked").length;
    var n_bingo = $("[gameGroup=8]:checked").length;
    var n = n_hf + n_six + n_seven + n_competition + n_bingo;
    var gameIdsStr = $.makeArray(
      $(".checkbox_game:checked").map(function () {
        return this.value;
      }),
    ).toString();
    var backendIdsStr = $.makeArray(
      $(".checkbox_backend:checked").map(function () {
        return this.value;
      }),
    );

    if ($("#periodNo").length && n == 1) {
      loadModule({
        html: $("#tpl_period").html(),
        json: "/ProfitReport/GetPeriodData",
        bd: $("#periodNo"),
        param: {
          Data: JSON.stringify({
            startDate: this.form[0].startDate.value,
            endDate: this.form[0].endDate.value,
            gameId: gameIdsStr,
            backendIds: backendIdsStr,
          }),
        },
        jsonSuccess: function (x) {
          $(".tr_periodNo .name").html(
            gameIdsStr >= 2600 && gameIdsStr < 2700 ? "赛事" : "期数",
          );
        },
      });
    } else {
      $("#periodNo").html('<option value="0">全部</option>');
    }
  };

  Report.prototype.viewreport = function (t) {
    var _param = JSON.parse(t.getAttribute("param"));
    var data = $.extend({}, this.param, _param);
    data.pageindex = 1;
    data.pagesize = data.pagesize || 100;
    delete data.gameId;

    var isDiscount = this.param.reportType == RTDiscount; // 是否為股份货量比报表

    if (
      _param.childtype == CTReportDefault ||
      _param.childtype == CTReportBanker ||
      _param.childtype == CTReportDirectMember ||
      _param.childtype == CTReportMember
    ) {
      // 报表一级一级往下走 || 点击了直属会员
      G.util.setHash(
        "#!profit_report." +
          (isDiscount ? "discount" : "list") +
          "?" +
          $.param(data),
      );
    } else if (isDiscount && _param.childtype == CTReportSell) {
      // 股份货量比：补货，跳转到注单明细折扣清单
      G.util.setHash(
        "#!profit_report.discount_detail?" +
          $.param(data) +
          "&RecordCount=" +
          t.getAttribute("recordcount"),
      );
    } else if (
      _param.childtype == CTReportSell &&
      _param.TradingBackendId == 0
    ) {
      // 点击对象为 补货，此时点击应跳转到注单明细
      G.util.setHash(
        "#!profit_report.detail?" +
          $.param(data) +
          "&RecordCount=" +
          t.getAttribute("recordcount"),
      );
    } else if (
      _param.childtype == CTReportSell &&
      _param.TradingBackendId > 0
    ) {
      data.parentid = data.TradingBackendId;
      // 点击对象为 补货，此时点击应跳转到注单明细
      G.util.setHash(
        "#!profit_report.selldetail?" +
          $.param(data) +
          "&RecordCount=" +
          t.getAttribute("recordcount"),
      );
    } else if (_param.childtype == CTReportMemberSummary) {
      // 点击对象为报表的最后一级的 会员按日期的汇总，此时点击应跳转到看注单明细
      data.startDate = _param.reportday;
      data.endDate = _param.reportday;
      G.util.setHash(
        "#!profit_report." +
          (isDiscount ? "discount_detail" : "detail") +
          "?" +
          $.param(data),
      );
    } else if (_param.childtype == CTReportMemberDetail) {
      // 点击对象为报表的最后一级 会员，此时点击应跳转到会员按日期的汇总表
      G.util.setHash(
        "#!profit_report." +
          (isDiscount ? "discount_member_summary" : "member_summary") +
          "?" +
          $.param(data),
      );
    }
  };

  Report.prototype.view_ledger = function (t) {
    var _param = JSON.parse(t.getAttribute("param"));
    var data = $.extend({}, this.param, _param);
    data.pageindex = 1;
    data.pagesize = data.pagesize || 100;
    if (_param.betno > 0) {
      // 显示注单详情
      G.util.setHash("#!profit_report.detail?" + $.param(data));
    } else if (_param.ledgerlargerid > 0) {
      // 以报表格式显示大项分类明细
      G.util.setHash("#!profit_report.larger|ledger?" + $.param(data));
    } else if (_param.marketcategoryid > 0) {
      // 继续在分类账中显示子项分类
      G.util.setHash("#!profit_report.ledger?" + $.param(data));
    }
  };

  Report.prototype.view_contribution = function (t) {
    var _param = JSON.parse(t.getAttribute("param"));
    var data = $.extend({}, this.param, _param);

    G.util.setHash("#!profit_report.contribution?" + $.param(data));
  };

  Report.prototype.viewmyhold = function (t) {
    var _param = JSON.parse(t.getAttribute("param"));
    var data = $.extend({}, this.param, _param);
    data.pageindex = 1;
    data.pagesize = data.pagesize || 100;
    if (
      _param.childtype == CTReportDefault ||
      _param.childtype == CTReportBanker ||
      _param.childtype == CTReportDirectMember ||
      _param.childtype == CTReportMember
    ) {
      // 我的占成报表一级一级往下走
      //alert(111);
      G.util.setHash("#!profit_report.myhold|list?" + $.param(data));
    } else if (_param.childtype == CTReportSell) {
      //alert(222);
      G.util.setHash("#!profit_report.detail?" + $.param(data));
    } else if (_param.childtype == CTReportMemberSummary) {
      data.startDate = _param.reportday;
      data.endDate = _param.reportday;
      G.util.setHash("#!profit_report.detail?" + $.param(data));
    } else if (
      _param.childtype == CTReportMemberDetail ||
      _param.childtype == CTReportMember
    ) {
      G.util.setHash("#!profit_report.member_summary?" + $.param(data));
    }
  };

  Report.prototype.now = function (d) {
    var date = d || new Date();
    if (d == undefined && date.getHours() < 6) {
      date = new Date(date.getTime() - 24 * 3600 * 1000);
    }
    var year = date.getFullYear();
    var month = date.getMonth() + 1;
    month = month < 10 ? "0" + month : month;
    var day = date.getDate();
    day = day < 10 ? "0" + day : day;
    return year + "-" + month + "-" + day;
  };

  Report.prototype.get_date = function (type) {
    //今天，昨天，本周，上周，本月，上月
    var date1,
      date2,
      seconds = 24 * 3600 * 1000;
    var d = new Date();
    if (d.getHours() < 6) {
      //凌晨6点前，则显示昨天的
      d = new Date(d.getTime() - seconds);
    }

    var year = d.getFullYear();
    var month = d.getMonth();
    var week = d.getDay() || 7;

    if (type == 1) {
      date1 = this.now();
      return [date1, date1];
    } else if (type == 2) {
      date1 = this.now(new Date(d.getTime() - seconds));
      return [date1, date1];
    } else if (type == 3) {
      date1 = this.now(new Date(d.getTime() - seconds * (week - 1)));
      date2 = this.now(new Date(d.getTime() + seconds * (7 - week)));
      return [date1, date2];
    } else if (type == 4) {
      date1 = this.now(new Date(d.getTime() - seconds * (week - 1 + 7)));
      date2 = this.now(new Date(d.getTime() - seconds * week));
      return [date1, date2];
    } else if (type == 5) {
      date1 = this.now(new Date(year, month, 1));
      date2 = this.now(new Date(year, month + 1, 0));
      return [date1, date2];
    } else if (type == 6) {
      date1 = this.now(new Date(year, month - 1, 1));
      date2 = this.now(new Date(year, month, 0));
      return [date1, date2];
    }
  };

  Report.prototype.do_save = function () {
    var _this = this;
    this.gameIds = $.makeArray(
      $(".checkbox_game:checked").map(function () {
        return this.value;
      }),
    ).toString();
    this.backendIds = $.makeArray(
      $(".checkbox_backend:checked").map(function () {
        return this.value;
      }),
    ).toString();

    var data = $(this.form).find(":visible").serialize();

    var reportType = +$("[name='reportType']:checked", this.d).val();

    switch (reportType) {
      case RTMonthlyReport:
        var Last3Months = $.makeArray(
          $(".Last3Months:checked").map(function () {
            return this.value;
          }),
        ).toString();
        if (!Last3Months) {
          $.alert("请选择赛事时间!!");
          return false;
        }
        data += "&Last3Months=" + Last3Months;
        break;
      default:
        data +=
          "&start=" +
          this.form[0].startDate.value +
          "&end=" +
          this.form[0].endDate.value;
        break;
    }

    data += "&gameIds=" + this.gameIds + "&backendIds=" + this.backendIds + "&EnabledProfitReportStatus=" + _this.json.Data.EnabledProfitReportStatus;

    if (
      reportType == RTReport ||
      reportType == RTBackendReport ||
      reportType == RTMonthlyReport ||
      reportType == RTCrossHoldReport
    ) {
      // 总账报表 or 總控總報表 or 月報表 or 跨盘占成报表
      if (_this.json.Level == 0) {
        //總控列表排序功能
        var reportSort;
        if (reportType == RTCrossHoldReport) {
          //跨盤報表
          reportSort = G.util.getCookie("reportSort_CrossHoldReport");
        } else {
          reportSort = G.util.getCookie("reportSort");
        }
        if (reportSort) {
          SortArr = reportSort.split(",");
          data += "&SortKey=" + SortArr[0] + "&SortSequence=" + SortArr[1];
        }
      }
      G.util.setHash("#!profit_report.list?" + data);
    } else if (reportType == RTMyHold) {
      // 我的占成
      G.util.setHash("#!profit_report.myhold|list?" + data);
    } else if (reportType == RTContribution) {
      // 貢獻度報表
      G.util.setHash("#!profit_report.contribution?" + data);
    } else if (reportType == RTDiscount) {
      G.util.setHash("#!profit_report.discount?" + data);
    } else {
      // 分类账、大项分类
      G.util.setHash("#!profit_report.ledger?" + data);
    }
  };

  Report.prototype.get_data = function (data) {
    var _this = this;
    var gameId = $("#game_list").find(".item.active").attr("id");
    if (!data.gameId && gameId) {
      data.gameId = gameId;
    }
    var json = "/ProfitReport/GetReportBetDetail";
    if (_this.param.reportType == RTDiscount) {
      json = "/ProfitReport/GetReportDiscountBetDetail";
    } else if (
      _this.param.childtype == CTReportSell &&
      _this.param.TradingBackendId > 0
    ) {
      json = "/ProfitReport/GetTradingBackendReportSellDetail";
    }

    loadModule({
      html: $("#tpl_list").html(),
      json: json,
      param: $.extend(this.param, data),
      bd: $("#tbody"),
      jsonSuccess: function (x) {
        _this.json.Data = x.Data;
        _this.pager.pagination({
          data: {
            pageIndex: x.Data.PageIndex,
            pageCount: x.Data.PageCount,
            recordCount: x.Data.RecordCount,
          },
        });

        $("#period_th").html(
          x.Data.CurrentGameId >= 2600 && x.Data.CurrentGameId < 2700
            ? "赛事"
            : "期数",
        );
      },
    });
  };

  Report.prototype.get_summary_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    G.util.setHash("#!profit_report.list?" + $.param(data));
  };

  Report.prototype.get_ledger_summary_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    G.util.setHash("#!profit_report.ledger?" + $.param(data));
  };

  Report.prototype.get_myhold_summary_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    G.util.setHash("#!profit_report.myhold|list?" + $.param(data));
  };

  Report.prototype.get_member_summary_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    var module =
      _this.param.reportType == RTDiscount
        ? "discount_member_summary"
        : "member_summary";
    G.util.setHash("#!profit_report." + module + "?" + $.param(data));
  };

  Report.prototype.get_larger_summary_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    G.util.setHash("#!profit_report.larger|ledger?" + $.param(data));
  };

  Report.prototype.get_contribution_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    G.util.setHash("#!profit_report.contribution?" + $.param(data));
  };

  Report.prototype.get_game_checklist = function () {
    var _this = this;
    //重整資料結構（沿用框架路由層第一次 GetInit 已取得的 this.json，避免重複呼叫 API）
    var tempData = {};
    var gameGroupName = {
      1: "高频彩游戏",
      3: "六合彩游戏",
      4: "七星彩游戏",
      7: "对战彩游戏",
      8: "宾果彩游戏",
    };
    $.each(this.json.Data.Games, function (index, item) {
      var obj = item;
      if (item.GameId >= 2500 && item.GameId < 2600) {
        obj.gameGroup = 4;
      } else if (item.BalanceGroup == 2) {
        //香港六，英國六分類在同一個gameGroup
        obj.gameGroup = 3;
      } else {
        obj.gameGroup = item.BalanceGroup;
      }
      if (!tempData[item.gameGroup]) {
        tempData[item.gameGroup] = [];
        tempData[item.gameGroup].push(item);
      } else {
        tempData[item.gameGroup].push(item);
      }
    });
    loadModule({
      html: $("#tpl_gamechecklist").html(),
      json: { Data: { Group: tempData, gameGroupName: gameGroupName } },
      bd: $("#gamechecklist"),
      renderSuccess: function (x) {
        _this.gameIds = "";
        var hf_checkbox_arr = $("[gameGroup=1]");
        $.each(hf_checkbox_arr, function (index, item) {
          hf_checkbox_arr[index].checked = true;
        });

        var six_checkbox_arr = $("[gameGroup=3]");
        $.each(six_checkbox_arr, function (index, item) {
          six_checkbox_arr[index].checked = true;
        });

        var seven_checkbox_arr = $("[gameGroup=4]");
        $.each(seven_checkbox_arr, function (index, item) {
          seven_checkbox_arr[index].checked = true;
        });

        var competition_checkbox_arr = $("[gameGroup=7]");
        $.each(competition_checkbox_arr, function (index, item) {
          competition_checkbox_arr[index].checked = true;
        });

        var bingo_checkbox_arr = $("[gameGroup=8]");
        $.each(bingo_checkbox_arr, function (index, item) {
          bingo_checkbox_arr[index].checked = true;
        });

        if (
          six_checkbox_arr.length == 0 &&
          seven_checkbox_arr.length == 0 &&
          competition_checkbox_arr.length == 0 &&
          (hf_checkbox_arr.length > 0 || bingo_checkbox_arr.length > 0)
        ) {
          $(".reportType2").removeClass("hide");
        } else {
          $(".reportType2").addClass("hide");
        }

        if (
          hf_checkbox_arr.length == 0 &&
          bingo_checkbox_arr.length == 0 &&
          seven_checkbox_arr.length == 0 &&
          competition_checkbox_arr.length == 0 &&
          six_checkbox_arr.length > 0
        ) {
          $(".reportType6").removeClass("hide");
        } else {
          $(".reportType6").addClass("hide");
        }

        if (
          hf_checkbox_arr.length == 0 &&
          bingo_checkbox_arr.length == 0 &&
          six_checkbox_arr.length == 0 &&
          competition_checkbox_arr.length == 0 &&
          seven_checkbox_arr.length > 0
        ) {
          $(".reportType7").removeClass("hide");
        } else {
          $(".reportType7").addClass("hide");
        }

        if (
          seven_checkbox_arr.length == 0 &&
          (six_checkbox_arr.length > 0 ||
            hf_checkbox_arr.length > 0 ||
            bingo_checkbox_arr.length > 0 ||
            competition_checkbox_arr.length > 0)
        ) {
          $(".reportType3").removeClass("hide");
        } else {
          $(".reportType3").addClass("hide");
        }
        _this.is_select_all(); //呼叫勾選項目顯示邏輯
        _this.get_period();
      },
    });
  };

  Report.prototype.game_select_hf = function (val) {
    //val:true 全選，val:false 全不選
    var _this = this;
    var hf_checkbox_arr = $("[gameGroup=1]");
    var marksixCheckCount = $("[gameGroup=3]:checked");
    var sevenstarCheckCount = $("[gameGroup=4]:checked");
    var competitionCheckCount = $("[gameGroup=7]:checked");
    var bingoCheckCount = $("[gameGroup=8]:checked");
    var hfCheckCount = 0;
    $.each(hf_checkbox_arr, function (index, item) {
      if (val == true) {
        hfCheckCount++;
      }
      hf_checkbox_arr[index].checked = val;
    });

    if (
      sevenstarCheckCount.length > 0 &&
      marksixCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType7").removeClass("hide");
    } else if (
      marksixCheckCount.length > 0 &&
      sevenstarCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType6").removeClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    } else if (
      (hfCheckCount > 0 || bingoCheckCount > 0) &&
      marksixCheckCount.length < 1 &&
      sevenstarCheckCount.length < 1 &&
      competitionCheckCount < 1
    ) {
      $(".reportType2").removeClass("hide");
      $(".reportType6").addClass("hide");
    } else {
      $(".reportType6").addClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    }

    if (sevenstarCheckCount.length > 0) {
      $(".reportType3").addClass("hide");
    } else {
      $(".reportType3").removeClass("hide");
    }
    _this.is_select_all(); //呼叫勾選項目顯示邏輯
  };

  Report.prototype.game_select_six = function (val) {
    //val:true 全選，val:false 全不選
    var _this = this;
    var six_checkbox_arr = $("[gameGroup=3]");
    var hfCheckCount = $("[gameGroup=1]:checked");
    var sevenstarCheckCount = $("[gameGroup=4]:checked");
    var competitionCheckCount = $("[gameGroup=7]:checked");
    var bingoCheckCount = $("[gameGroup=8]:checked");
    var marksixCheckCount = 0;
    $.each(six_checkbox_arr, function (index, item) {
      if (val == true) {
        marksixCheckCount++;
      }
      six_checkbox_arr[index].checked = val;
    });

    if (
      sevenstarCheckCount.length > 0 &&
      marksixCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType7").removeClass("hide");
    } else if (
      marksixCheckCount.length > 0 &&
      sevenstarCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType6").removeClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    } else if (
      (hfCheckCount > 0 || bingoCheckCount > 0) &&
      marksixCheckCount.length < 1 &&
      sevenstarCheckCount.length < 1 &&
      competitionCheckCount < 1
    ) {
      $(".reportType2").removeClass("hide");
      $(".reportType6").addClass("hide");
    } else {
      $(".reportType6").addClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    }

    if (sevenstarCheckCount.length > 0) {
      $(".reportType3").addClass("hide");
    } else {
      $(".reportType3").removeClass("hide");
    }

    _this.is_select_all(); //呼叫勾選項目顯示邏輯
  };

  Report.prototype.game_select_seven = function (val) {
    //val:true 全選，val:false 全不選
    var _this = this;
    var seven_checkbox_arr = $("[gameGroup=4]");
    var hfCheckCount = $("[gameGroup=1]:checked");
    var marksixCheckCount = $("[gameGroup=3]:checked");
    var competitionCheckCount = $("[gameGroup=7]:checked");
    var bingoCheckCount = $("[gameGroup=8]:checked");
    var sevenstarCheckCount = 0;
    $.each(seven_checkbox_arr, function (index, item) {
      if (val == true) {
        sevenstarCheckCount++;
      }
      seven_checkbox_arr[index].checked = val;
    });

    if (
      sevenstarCheckCount.length > 0 &&
      marksixCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType7").removeClass("hide");
    } else if (
      marksixCheckCount.length > 0 &&
      sevenstarCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType6").removeClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    } else if (
      (hfCheckCount > 0 || bingoCheckCount > 0) &&
      marksixCheckCount.length < 1 &&
      sevenstarCheckCount.length < 1 &&
      competitionCheckCount < 1
    ) {
      $(".reportType2").removeClass("hide");
      $(".reportType6").addClass("hide");
    } else {
      $(".reportType6").addClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    }

    if (sevenstarCheckCount > 0) {
      $(".reportType3").addClass("hide");
    } else {
      $(".reportType3").removeClass("hide");
    }
    _this.is_select_all(); //呼叫勾選項目顯示邏輯
  };

  Report.prototype.game_select_competition = function (val) {
    //val:true 全選，val:false 全不選
    var _this = this;
    var competition_checkbox_arr = $("[gameGroup=7]");
    var hfCheckCount = $("[gameGroup=1]:checked");
    var marksixCheckCount = $("[gameGroup=3]:checked");
    var sevenstarCheckCount = $("[gameGroup=4]:checked");
    var bingoCheckCount = $("[gameGroup=8]:checked");
    var competitionCheckCount = 0;
    $.each(competition_checkbox_arr, function (index, item) {
      if (val == true) {
        competitionCheckCount++;
      }
      competition_checkbox_arr[index].checked = val;
    });

    if (
      sevenstarCheckCount.length > 0 &&
      marksixCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType7").removeClass("hide");
    } else if (
      marksixCheckCount.length > 0 &&
      sevenstarCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType6").removeClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    } else if (
      (hfCheckCount > 0 || bingoCheckCount > 0) &&
      marksixCheckCount.length < 1 &&
      sevenstarCheckCount.length < 1 &&
      competitionCheckCount < 1
    ) {
      $(".reportType2").removeClass("hide");
      $(".reportType6").addClass("hide");
    } else {
      $(".reportType6").addClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    }

    if (sevenstarCheckCount.length > 0) {
      $(".reportType3").addClass("hide");
    } else {
      $(".reportType3").removeClass("hide");
    }

    _this.is_select_all(); //呼叫勾選項目顯示邏輯
  };

  Report.prototype.game_bingo = function (val) {
    //val:true 全選，val:false 全不選
    var _this = this;
    var bingo_checkbox_arr = $("[gameGroup=8]");
    var hfCheckCount = $("[gameGroup=1]:checked");
    var marksixCheckCount = $("[gameGroup=3]:checked");
    var sevenstarCheckCount = $("[gameGroup=4]:checked");
    var competitionCheckCount = $("[gameGroup=7]:checked");
    var bingoCheckCount = 0;
    $.each(bingo_checkbox_arr, function (index, item) {
      if (val == true) {
        bingoCheckCount++;
      }
      bingo_checkbox_arr[index].checked = val;
    });

    if (
      sevenstarCheckCount.length > 0 &&
      marksixCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType7").removeClass("hide");
    } else if (
      marksixCheckCount.length > 0 &&
      sevenstarCheckCount.length < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType6").removeClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    } else if (
      (hfCheckCount > 0 || bingoCheckCount > 0) &&
      marksixCheckCount.length < 1 &&
      sevenstarCheckCount.length < 1 &&
      competitionCheckCount < 1
    ) {
      $(".reportType2").removeClass("hide");
      $(".reportType6").addClass("hide");
    } else {
      $(".reportType6").addClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    }
    if (sevenstarCheckCount.length > 0) {
      $(".reportType3").addClass("hide");
    } else {
      $(".reportType3").removeClass("hide");
    }
    _this.is_select_all(); //呼叫勾選項目顯示邏輯
  };

  Report.prototype.is_select_all = function () {
    //高頻彩/六合彩 勾選項目
    var hf_checkbox_arr = $("[gameGroup=1]");
    var six_checkbox_arr = $("[gameGroup=3]");
    var seven_checkbox_arr = $("[gameGroup=4]");
    var competition_checkbox_arr = $("[gameGroup=7]");
    var bingo_checkbox_arr = $("[gameGroup=8]");
    var all_checkbox_length =
      hf_checkbox_arr.length +
      six_checkbox_arr.length +
      seven_checkbox_arr.length +
      competition_checkbox_arr.length +
      bingo_checkbox_arr.length;
    var hfCheckCount = $("[gameGroup=1]:checked").length;
    var marksixCheckCount = $("[gameGroup=3]:checked").length;
    var sevenstarCheckCount = $("[gameGroup=4]:checked").length;
    var competitionCheckCount = $("[gameGroup=7]:checked").length;
    var bingoCheckCount = $("[gameGroup=8]:checked").length;
    var allCheckCount =
      hfCheckCount +
      marksixCheckCount +
      sevenstarCheckCount +
      competitionCheckCount +
      bingoCheckCount;
    var reportTypeVal = +$("[name='reportType']:checked", this.d).val();
    if (hfCheckCount != hf_checkbox_arr.length) {
      $("[balancegroup_all=1]").removeAttr("checked");
      $(".btn_select_all").removeClass("btn");
      if (hfCheckCount != 0) {
        $(".btn_select_none").removeClass("btn");
        $("[balancegroup_all_none=1]").prop("checked", false);
      }
      if (hfCheckCount == 0) {
        $("[balancegroup_all_none=1]").prop("checked", true); //打勾
      }
    } else {
      $("[balancegroup_all=1]").prop("checked", true); //打勾
    }

    if (marksixCheckCount != six_checkbox_arr.length) {
      $("[balancegroup_all=3]").removeAttr("checked");
      $(".btn_select_all").removeClass("btn");
      if (marksixCheckCount != 0) {
        $(".btn_select_none").removeClass("btn");
        $("[balancegroup_all_none=3]").prop("checked", false);
      }
      if (marksixCheckCount == 0) {
        $("[balancegroup_all_none=3]").prop("checked", true); //打勾
      }
    } else {
      $("[balancegroup_all=3]").prop("checked", true); //打勾
      if (marksixCheckCount != 0) {
        $(".btn_select_none").removeClass("btn");
        $("[balancegroup_all_none=3]").prop("checked", false);
      }
    }

    if (sevenstarCheckCount != seven_checkbox_arr.length) {
      $("[balancegroup_all=4]").removeAttr("checked");
      $(".btn_select_all").removeClass("btn");
      if (sevenstarCheckCount != 0) {
        $(".btn_select_none").removeClass("btn");
        $("[balancegroup_all_none=4]").prop("checked", false);
      }
      if (sevenstarCheckCount == 0) {
        $("[balancegroup_all_none=4]").prop("checked", true); //打勾
      }
    } else {
      $("[balancegroup_all=4]").prop("checked", true); //打勾
      if (sevenstarCheckCount != 0) {
        $(".btn_select_none").removeClass("btn");
        $("[balancegroup_all_none=4]").prop("checked", false);
      }
    }

    if (competitionCheckCount != competition_checkbox_arr.length) {
      $("[balancegroup_all=7]").removeAttr("checked");
      $(".btn_select_all").removeClass("btn");
      if (competitionCheckCount != 0) {
        $(".btn_select_none").removeClass("btn");
        $("[balancegroup_all_none=7]").prop("checked", false);
      }
      if (competitionCheckCount == 0) {
        $("[balancegroup_all_none=7]").prop("checked", true); //打勾
      }
    } else {
      $("[balancegroup_all=7]").prop("checked", true); //打勾
      if (competitionCheckCount != 0) {
        $(".btn_select_none").removeClass("btn");
        $("[balancegroup_all_none=7]").prop("checked", false);
      }
    }

    if (bingoCheckCount != bingo_checkbox_arr.length) {
      $("[balancegroup_all=8]").removeAttr("checked");
      $(".btn_select_all").removeClass("btn");
      if (bingoCheckCount != 0) {
        $(".btn_select_none").removeClass("btn");
        $("[balancegroup_all_none=8]").prop("checked", false);
      }
      if (bingoCheckCount == 0) {
        $("[balancegroup_all_none=8]").prop("checked", true); //打勾
      }
    } else {
      $("[balancegroup_all=8]").prop("checked", true); //打勾
    }

    if (
      sevenstarCheckCount > 0 &&
      marksixCheckCount < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType7").removeClass("hide");
    } else if (
      marksixCheckCount > 0 &&
      sevenstarCheckCount < 1 &&
      hfCheckCount < 1 &&
      competitionCheckCount < 1 &&
      bingoCheckCount < 1
    ) {
      $(".reportType6").removeClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    } else if (
      (hfCheckCount > 0 || bingoCheckCount > 0) &&
      marksixCheckCount < 1 &&
      sevenstarCheckCount < 1 &&
      competitionCheckCount < 1
    ) {
      $(".reportType2").removeClass("hide");
      $(".reportType6").addClass("hide");
    } else {
      $(".reportType6").addClass("hide");
      $(".reportType2").addClass("hide");
      $(".reportType7").addClass("hide");
    }

    if (sevenstarCheckCount > 0) {
      $(".reportType3").addClass("hide");
    } else {
      $(".reportType3").removeClass("hide");
    }

    var reportType10_show =
      marksixCheckCount > 0 &&
      sevenstarCheckCount == 0 &&
      hfCheckCount == 0 &&
      bingoCheckCount == 0 &&
      competitionCheckCount == 0 &&
      bingoCheckCount == 0;
    if (!reportType10_show && reportTypeVal == RTCrossHoldReport) {
      $("input[name=reportType][value=0]").prop("checked", true);
    }

    if (all_checkbox_length === allCheckCount) {
      $(".btn_select_all").addClass("btn");
    }
    if (allCheckCount === 0) {
      $(".btn_select_none").addClass("btn");
    }
    this.get_period();
  };

  Report.prototype.is_backend_select_all = function () {
    //总控 勾選項目
    var backend_checkbox_arr = $(".checkbox_backend");
    var allChecked = true; // 假设所有复选框都被选中
    var allUnchecked = true; // 假设所有复选框都未被选中

    $.each(backend_checkbox_arr, function (index, item) {
      if (item.checked) {
        allUnchecked = false; // 如果有一个被选中，allUnchecked设置为false
      } else {
        allChecked = false; // 如果有一个没被选中，allChecked设置为false
      }
    });

    if (allChecked) {
      $(".btn_select_backend_none").removeClass("btn");
      $(".btn_select_backend_all").addClass("btn");
    } else {
      $(".btn_select_backend_all").removeClass("btn");
      $(".btn_select_backend_none").addClass("btn");
    }

    if (allUnchecked) {
      $(".btn_select_backend_all").removeClass("btn");
      $(".btn_select_backend_none").addClass("btn");
    } else {
      $(".btn_select_backend_none").removeClass("btn");
      $(".btn_select_backend_all").addClass("btn");
    }

    if (!allChecked && !allUnchecked) {
      $(".btn_select_backend_none").removeClass("btn");
      $(".btn_select_backend_all").removeClass("btn");
    }
  };

  Report.prototype.destroy = function () {
    $(".date_selector").css("display", "none");
  };

  // 包牌明細
  Report.prototype.popUpOpenPackageDetail = function (obj) {
    var _this = this;
    var url =
      "#" +
      encodeURIComponent(
        "!betpackagelist?show=1&popup=1&print=1&" + $.param(obj),
      );
    var windowName = "下注明细";
    var features = {
      width: 1440,
      innerWidth: 1440,
      height: 600,
      scrollbars: "yes",
    };
    // Reset for cross browsers
    var resetWindowOpen =
      "top=nInt,left=nInt,width=nInt,height=nInt,location=yes,menubar=no,resizable=yes,status=no,toolbar=no,";
    var windowFeatures =
      resetWindowOpen +
      $.map(features, function (val, key) {
        return key + "=" + val;
      }).join(",");
    window.sellWindow = null;
    window.sellWindow = window.open(url, windowName, windowFeatures);
    window.sellWindow.moveTo(0, 0);
  };

  return Report;
});
