define(["jquery-calendar"], function () {
  // 报表使用的 ReportType 定义
  var RTReport = 0;
  var RTLedger = 1;
  var RTLedgerLarger = 2;
  var RTMyHold = 3;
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

  // 只向本标签下一次匹配的报表渲染交接父页，不写入请求或浏览器存储。
  var pendingLedger;

  // 返回查询页时带回的筛选键；顺序固定，便于对照 hash。
  var BACK_FILTER_KEYS = [
    "start",
    "end",
    "startDate",
    "endDate",
    "gameIds",
    "periodNo",
    "reportType",
    "settleStatus",
  ];

  // 只回放白名单内的筛选键，避免把下钻上下文（parentid/childtype/betno 等）带回查询页。
  function filterQuery(param) {
    var parts = [];
    $.each(BACK_FILTER_KEYS, function (i, key) {
      var value = param && param[key];
      if (value === undefined || value === null || value === "") {
        return;
      }
      parts.push(encodeURIComponent(key) + "=" + encodeURIComponent(value));
    });
    return parts.length ? "?" + parts.join("&") : "";
  }

  function openLedgerPage(route, data, parent) {
    var query = $.param(data);
    pendingLedger = parent && {
      id: route == "detail" ? "report_detail" : "report",
      query: query,
      parent: parent,
    };
    G.util.setHash("#!report." + route + "?" + query);
  }

  function ledgerPage(report) {
    var data = report.json.Data;
    var param = $.extend({}, report.param);
    param.pageindex = data.PageIndex || param.pageindex || 1;
    param.pagesize = data.PageSize || param.pagesize || 100;
    return { param: param, parent: report.ledgerParent };
  }

  function Report(d) {
    this.d = $(d);
    this.id = d.id;
    this.json = d.json;
    this.param = this.json.Param;
    this.pagesize = null;
    if (
      pendingLedger &&
      pendingLedger.id === this.id &&
      pendingLedger.query === $.param(this.param)
    ) {
      this.ledgerParent = pendingLedger.parent;
    }
    pendingLedger = null;
  }

  Report.prototype.init = function () {
    var _this = this;
    this.gameIds_hf = "";
    this.gameIds_six = "";
    this.parent_periodNo = "" || this.param.periodNo; //一開始查報表是否有帶入periodNo
    // 期号加载抑制改为嵌套计数：内层退出不得覆盖外层状态。
    this.period_load_depth = 0;
    this.suppress_period_load = false;
    // 首次返回的期号恢复资格；want 固定，seq 记录它绑定到哪一次加载。
    this.period_restore_request = this.param && this.param.periodNo
      ? { want: String(this.param.periodNo), seq: 0, done: false, cancelled: false }
      : null;
    // 期号请求序号：只有最新一次的响应可以写入 #periodNo 与「期数/赛事」标签。
    this.period_request_seq = 0;
    this.datepicker = $(".datepicker", this.d)
      .calendar({
        done: function (x) {
          // 用户改日期：撤销本次返回带来的期号恢复资格。
          _this.revoke_period_restore();
          $("#periodNo").html('<option value="0">全部</option>');
          _this.get_period();
        },
      })
      .val(this.now());
    this.form = $("form", this.d);
    this.form.validate({
      submitHandler: function (form) {
        _this.datepicker.each(function () {
          _this.enforceDateLimit(this);
        });
        _this.do_save(form);
      },
    });
    // form 已就绪后回填日期与类别，避免被模板默认「今天」覆盖。
    this.restore_filter();
    this.bindDateLimit();

    // 返回查询页（存在查询表单）时同样要渲染游戏清单，否则勾选无从回填、期号也无从取。
    // 列表/明细/分类账页没有表单，保持原行为，不多发 GetCompanyGames。
    if (this.param.gameIds == null || this.form.length) {
      this.get_game_checklist();
    }

    this.game_list = $("#game_list").on("click", ".item", function () {
      if (this.id === "0" && $(this).hasClass("active")) {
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
      G.util.setHash("#!report.list?" + $.param(_this.param));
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

    this.d.on("change", ".checkbox_game", function () {
      // 用户改游戏：撤销本次返回带来的期号恢复资格。
      _this.revoke_period_restore();
      _this.is_select_all();
    });

    this.d.on("click", ".fn-date", function () {
      var element = this;
      _this.revoke_period_restore();
      _this.datepicker.each(function (i) {
        this.value = _this.get_date(element.name)[i];
      });
      _this.clampShortcutDates();
      _this.get_period();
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

    // 投注项模板内联 history.back()，仅在有明确父页时改走逐级返回。
    if (this.ledgerParent) {
      this.d
        .find('input[name="report"][onclick]')
        .removeAttr("onclick")
        .addClass("fn-path-back");
    }
    this.d.on("click", ".fn-path-back", function () {
      _this.path_back(this);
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

    this.d.on("click", ".btn_select_all", function () {
      _this.revoke_period_restore();
      //全部选择
      var is_RTDiscount =
        _this.d.find(".fn-reportType:checked").val() == RTDiscount; //是否為股份货量比
      if (is_RTDiscount) {
        _this.game_select_hf(false);
        _this.game_select_seven(false);
        _this.game_select_competition(false);
        _this.game_bingo(true); //賓果彩群組已反灰限縮至僅剩賓果六合彩可選
      } else {
        _this.game_select_hf(true);
        _this.game_select_seven(true);
        _this.game_select_competition(true);
        _this.game_bingo(true);
      }
      _this.game_select_six(true);
      _this.get_period();
      $(".btn_select_none").removeClass("btn");
      $(".btn_select_all").addClass("btn");
      if (is_RTDiscount) {
        $(".checkbox_all").removeAttr("checked"); //取消打勾
        $(".checkbox_all_none").prop("checked", true); //打勾
        $("[balancegroup_all=3]").prop("checked", true); //六合彩打勾
        $("[balancegroup_all_none=3]").prop("checked", false); //六合彩取消打勾
        $("[balancegroup_all=8]").prop("checked", true); //賓果彩打勾
        $("[balancegroup_all_none=8]").prop("checked", false); //賓果彩取消打勾
      } else {
        $(".checkbox_all").prop("checked", true); //打勾
        $(".checkbox_all_none").prop("checked", false); //取消打勾
      }
    });

    this.d.on("click", ".btn_select_none", function () {
      _this.revoke_period_restore();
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
      if (!_this.suppress_period_load) {
        _this.revoke_period_restore();
      }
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

      //股份货量比，只允許英國天天彩/香港六合彩(gamegroup=3)及賓果六合彩(GameId=2402)
      var discountOtherGames =
        ".checkbox_game:not([gamegroup='3']):not(#game_lottery_type2402)";
      if (is_RTDiscount) {
        $(discountOtherGames).prop("disabled", true);
        $(discountOtherGames).prop("checked", false);
        $("#game_lottery_type2402").prop("disabled", false);
        $(
          "[balancegroup_all_none=1],[balancegroup_all_none=4],[balancegroup_all_none=7]",
        ).prop("checked", true);
        $(
          "[balancegroup_all=1],[balancegroup_all=4],[balancegroup_all=7]",
        ).prop("checked", false);
        $(
          "[balancegroup_all_none=1],[balancegroup_all=1],[balancegroup_all_none=4],[balancegroup_all=4],[balancegroup_all_none=7],[balancegroup_all=7]",
        ).prop("disabled", true);
        _this.is_select_all();
      } else {
        $(".checkbox_game:not([gamegroup='3'])").prop("disabled", false);
        $(
          "[balancegroup_all_none=1],[balancegroup_all=1],[balancegroup_all_none=4],[balancegroup_all=4],[balancegroup_all_none=7],[balancegroup_all=7]",
        ).prop("disabled", false);
      }
    });
  };


  // 从返回的 hash 回填查询条件；缺参数时保留模板默认（今天/总账/已结算）。
  Report.prototype.restore_filter = function () {
    var param = this.param || {};
    var start = param.startDate || param.start;
    var end = param.endDate || param.end;
    if (start || end) {
      $("input[name=startDate]", this.d).val(start || end);
      $("input[name=endDate]", this.d).val(end || start);
      var form = this.form && this.form[0];
      if (form && form.startDate) {
        form.startDate.value = start || end;
        form.endDate.value = end || start;
      }
    }
    if (param.reportType !== undefined && param.reportType !== null && param.reportType !== "") {
      $("[name='reportType'][value='" + param.reportType + "']", this.d).prop("checked", true);
    }
    if (param.settleStatus !== undefined && param.settleStatus !== null && param.settleStatus !== "") {
      $("[name='settleStatus'][value='" + param.settleStatus + "']", this.d).prop("checked", true);
    }
  };



  // 抑制期内不发起期号加载。计数式嵌套：内层退出只减计数，
  // 只有最外层退出才真正放行，异常路径由 try/finally 保证成对。
  Report.prototype.enter_period_suppress = function () {
    this.period_load_depth = (this.period_load_depth || 0) + 1;
    this.suppress_period_load = true;
  };

  Report.prototype.exit_period_suppress = function () {
    var depth = (this.period_load_depth || 0) - 1;
    this.period_load_depth = depth > 0 ? depth : 0;
    this.suppress_period_load = this.period_load_depth > 0;
  };

  // 用户一旦改日期或游戏，本次返回带来的期号恢复资格立即作废。
  Report.prototype.revoke_period_restore = function () {
    if (this.period_restore_request) {
      this.period_restore_request.cancelled = true;
    }
  };

  // 类别回填后复用既有处理器同步区块显隐（月报表/总控/股份货量比），不复制规则。
  Report.prototype.restore_report_type = function () {
    var param = this.param || {};
    if (param.reportType === undefined || param.reportType === null || param.reportType === "") {
      return;
    }
    var radio = $("[name='reportType'][value='" + param.reportType + "']", this.d);
    if (radio.length) {
      // 恢复类别只同步区块显隐。用计数式 enter/exit：若外层已抑制，
      // 内层退出只减计数，不会把外层状态覆盖成放行。
      this.enter_period_suppress();
      try {
        radio.prop("checked", true).trigger("change");
      } finally {
        this.exit_period_suppress();
      }
    }
  };

  // 游戏勾选按 gameIds 还原；未带 gameIds 时保留 renderSuccess 的全选默认。
  Report.prototype.restore_games = function () {
    var gameIds = String((this.param || {}).gameIds || "");
    if (!gameIds) {
      return;
    }
    var wanted = {};
    $.each(gameIds.split(","), function (i, id) {
      if (id) {
        wanted[id] = true;
      }
    });
    $(".checkbox_game:not(:disabled)", this.d).each(function () {
      this.checked = !!wanted[this.value];
    });
  };

  // 返回时带回当前筛选，避免查询页被重置成默认「今天」。
  Report.prototype.back_query = function () {
    return filterQuery(this.param);
  };

  // 返回按钮：有上级链接仍按链接下钻，只有落到查询页时才带回筛选参数。
  Report.prototype.path_back = function (button) {
    var parent = this.ledgerParent;
    if (parent) {
      openLedgerPage("ledger", parent.param, parent.parent);
      return;
    }
    // 分类账的上页是投注项列表，明细中的账户路径不代表分类层级。
    if (
      this.param.reportType == RTLedger &&
      this.param.childtype == CTLedgerAccountSub &&
      this.param.marketcategoryid > 0 &&
      this.param.betno > 0
    ) {
      history.back();
      return;
    }
    var link = $("a", button.parentNode);
    var hasFallback = button.hasAttribute("param");
    if (link.length || hasFallback) {
      this.param.gameId = "";
      if (this.parent_periodNo == "0") {
        //一開始有帶期數，返回時就不清除期數參數
        this.param.periodNo = "0";
      }
      delete this.param.reportResult; //移除下注結果參數
      delete this.param.betway; //移除補貨狀態參數
      if (link.length) {
        link.last().click();
      } else if (this.param.reportType == RTMyHold) {
        this.viewmyhold(button);
      } else {
        this.viewreport(button);
      }
    } else {
      G.util.setHash("#!" + button.name + this.back_query());
    }
  };

  Report.prototype.get_period = function () {
    var _this = this;
    if (this.suppress_period_load) {
      return;
    }
    // 每次加载都自增序号；比本次更早的响应一律作废，避免旧响应覆盖新列表。
    this.period_request_seq = (this.period_request_seq || 0) + 1;
    var requestSeq = this.period_request_seq;
    // 恢复链经嵌套抑制后只发一次加载，资格由该次请求独占；
    // 若该请求未落地又来一次加载（失败或异常路径），后者接管并作废旧资格，
    // 避免失败请求把资格无限留给后续无关加载。
    var restoreToken = this.period_restore_request;
    if (restoreToken && !restoreToken.done && !restoreToken.cancelled) {
      if (restoreToken.issued) {
        restoreToken.cancelled = true;
        restoreToken = null;
      } else {
        restoreToken.issued = true;
        restoreToken.seq = requestSeq;
      }
    } else {
      restoreToken = null;
    }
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

    if ($("#periodNo").length && n == 1) {
      // 记下本次新建的 Loader 实例：被取消时它不会走 render 里的 destroy，
      // 需要在这里主动释放，否则 G[loadid] 会一直持有 bd 与响应闭包。
      var periodLoader = null;
      var keysBefore = {};
      $.each(G, function (k) {
        keysBefore[k] = true;
      });
      loadModule({
        html: $("#tpl_period").html(),
        json: "/Report/GetPeriodData",
        bd: $("#periodNo"),
        param: {
          Data: JSON.stringify({
            startDate: this.form[0].startDate.value,
            endDate: this.form[0].endDate.value,
            gameId: gameIdsStr,
          }),
        },
        jsonSuccess: function (x) {
          // 过时响应：写入选项与标签之前就丢弃。Loader.flashHTML 见到 isCanceled
          // 会直接返回，既不写 #periodNo，也不会调用 renderSuccess。
          if (requestSeq !== _this.period_request_seq) {
            x.isCanceled = true;
            // 该实例不会再进 render，故不会安排 destroy；这里显式释放。
            if (periodLoader && typeof periodLoader.destroy === "function") {
              periodLoader.destroy();
            }
            return x;
          }
          $(".tr_periodNo .name").html(
            gameIdsStr >= 2600 && gameIdsStr < 2700 ? "赛事" : "期数",
          );
        },
        // 只有发起恢复的那一次请求、且资格未被用户操作或后续加载作废时，才回填一次。
        renderSuccess: function () {
          if (!restoreToken || restoreToken.done || restoreToken.cancelled) {
            return;
          }
          // 只有最新那次加载（seq 仍匹配）才可回填，避免早发请求抢走资格。
          if (restoreToken.seq !== _this.period_request_seq) {
            return;
          }
          restoreToken.done = true;
          var want = restoreToken.want;
          if (!want || want == "0") {
            return;
          }
          var $period = $("#periodNo");
          var $option = $period.find("option[value='" + want + "']");
          if ($option.length) {
            $period.val(want);
          }
        },
      });
      // loadModule 同步创建 Loader 并挂到 G[loadid]，此处取差集即为本次实例。
      $.each(G, function (k, v) {
        if (!keysBefore[k] && v && typeof v.destroy === "function") {
          periodLoader = v;
        }
      });
    } else {
      // 本次不发期号请求（多款游戏或无期号容器）：返回带来的恢复资格作废，
      // 不留给后续单游戏加载；同时作废所有在途响应，迟到者不得覆盖此处的「全部」。
      if (restoreToken) {
        restoreToken.cancelled = true;
      }
      $("#periodNo").html('<option value="0">全部</option>');
    }
  };

  Report.prototype.viewreport = function (t) {
    var _param = JSON.parse(t.getAttribute("param"));
    var data = $.extend({}, this.param, _param);
    // 总账根节点不再限定下钻时的成交分支。
    if (data.reportType == RTReport && _param.childtype == CTReportDefault) {
      delete data.branchid;
      delete data.branchlevel;
      delete data.includeMissingSnapshot;
    }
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
        "#!report." + (isDiscount ? "discount" : "list") + "?" + $.param(data),
      );
    } else if (isDiscount && _param.childtype == CTReportSell) {
      // 股份货量比：补货，跳转到注单明细折扣清单
      G.util.setHash(
        "#!report.discount_detail?" +
          $.param(data) +
          "&RecordCount=" +
          t.getAttribute("recordcount"),
      );
    } else if (_param.childtype == CTReportSell) {
      // 点击对象为 补货，此时点击应跳转到注单明细
      G.util.setHash(
        "#!report.detail?" +
          $.param(data) +
          "&RecordCount=" +
          t.getAttribute("recordcount"),
      );
    } else if (_param.childtype == CTReportMemberSummary) {
      // 点击对象为报表的最后一级的 会员按日期的汇总，此时点击应跳转到看注单明细
      data.startDate = _param.reportday;
      data.endDate = _param.reportday;
      G.util.setHash(
        "#!report." +
          (isDiscount ? "discount_detail" : "detail") +
          "?" +
          $.param(data),
      );
    } else if (_param.childtype == CTReportMemberDetail) {
      // 点击对象为报表的最后一级 会员，此时点击应跳转到会员按日期的汇总表
      G.util.setHash(
        "#!report." +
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
      var gameid = parseInt(_param.gameIds);
      if (gameid && gameid >= 2500 && gameid < 2600) {
        //七星相關彩種 分類帳不進入注單明細頁面
        return false;
      }
      // 显示注单详情
      var fromItems =
        this.param.reportType == RTLedger &&
        this.param.childtype == CTLedgerAccountDefault &&
        this.param.marketcategoryid == data.marketcategoryid &&
        data.marketcategoryid > 0 &&
        this.param.betno == 0 &&
        data.childtype == CTLedgerAccountSub;
      openLedgerPage("detail", data, fromItems && ledgerPage(this));
    } else if (_param.ledgerlargerid > 0) {
      // 以报表格式显示大项分类明细
      G.util.setHash("#!report.larger|ledger?" + $.param(data));
    } else if (_param.marketcategoryid > 0) {
      // 继续在分类账中显示子项分类
      var fromRoot =
        this.param.reportType == RTLedger &&
        !(this.param.marketcategoryid > 0 || this.param.betno > 0) &&
        data.childtype == CTLedgerAccountDefault;
      openLedgerPage("ledger", data, fromRoot && ledgerPage(this));
    }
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
      G.util.setHash("#!report.myhold|list?" + $.param(data));
    } else if (_param.childtype == CTReportSell) {
      //alert(222);
      G.util.setHash("#!report.detail?" + $.param(data));
    } else if (_param.childtype == CTReportMemberSummary) {
      data.startDate = _param.reportday;
      data.endDate = _param.reportday;
      G.util.setHash("#!report.detail?" + $.param(data));
    } else if (
      _param.childtype == CTReportMemberDetail ||
      _param.childtype == CTReportMember
    ) {
      G.util.setHash("#!report.member_summary?" + $.param(data));
    }
  };

  Report.prototype.limitDays = function () {
    var days = parseInt(
      this.json && this.json.Data && this.json.Data.LimitDays,
      10,
    );
    return days >= 1 ? days : 0;
  };

  Report.prototype.shiftDay = function (day, delta) {
    var parts = String(day || "")
      .replace(/\//g, "-")
      .split("-");
    if (parts.length != 3) {
      return "";
    }
    var date = new Date(+parts[0], +parts[1] - 1, +parts[2] + delta);
    return this.now(date);
  };

  Report.prototype.limitWindow = function () {
    var days = this.limitDays();
    var max = this.now();
    if (!days || !max) {
      return null;
    }
    return {
      days: days,
      min: this.shiftDay(max, 1 - days),
      max: max,
    };
  };

  Report.prototype.normalizeDay = function (value) {
    var text = String(value || "")
      .replace(/\//g, "-")
      .replace(/\s.*$/, "");
    var parts = text.split("-");
    if (parts.length != 3) {
      return "";
    }
    var year = +parts[0];
    var month = +parts[1];
    var day = +parts[2];
    if (!year || !month || !day) {
      return "";
    }
    var date = new Date(year, month - 1, day);
    if (date.getFullYear() != year || date.getMonth() != month - 1 || date.getDate() != day) {
      return "";
    }
    return this.now(date);
  };

  Report.prototype.inLimitWindow = function (value) {
    var win = this.limitWindow();
    var day = this.normalizeDay(value);
    if (!win || !day) {
      return !win;
    }
    return day >= win.min && day <= win.max;
  };

  Report.prototype.bindDateLimit = function () {
    var _this = this;
    var win = this.limitWindow();
    if (!win || !this.datepicker.length) {
      return;
    }
    this.dateLimitLast = {};
    this.refreshDateWindow();
    this.datepicker
      .on("focus.reportDateLimit", function () {
        _this.refreshDateWindow();
      })
      // A one-digit day can still be the first half of a valid two-digit day.
      .on("change.reportDateLimit blur.reportDateLimit", function () {
        _this.enforceDateLimit(this);
      })
      .on("input.reportDateLimit", function () {
        if (/^\d{4}-\d{2}-\d{2}$/.test(this.value)) {
          _this.enforceDateLimit(this);
        }
      })
      .on("click.reportDateLimit", function () {
        setTimeout(function () {
          _this.decorateCalendar();
        }, 0);
      });
    if (this._dateLimitCapture) {
      document.removeEventListener("click", this._dateLimitCapture, true);
    }
    this._dateLimitCapture = function (event) {
      var target = event.target;
      if (!target || !target.closest) {
        return;
      }
      var box = target.closest(".date_selector");
      if (!box) {
        return;
      }
      var cell = target.closest("td[date]");
      if (cell && !_this.inLimitWindow(cell.getAttribute("date"))) {
        event.preventDefault();
        event.stopPropagation();
        event.stopImmediatePropagation();
        return;
      }
      setTimeout(function () {
        _this.decorateCalendar();
      }, 0);
    };
    document.addEventListener("click", this._dateLimitCapture, true);
  };

  // A form left open at 06:00 can hold a now-expired last valid date.
  Report.prototype.refreshDateWindow = function () {
    var win = this.limitWindow();
    if (!win || this.dateLimitMax === win.max) {
      return;
    }
    this.dateLimitMax = win.max;
    var report = this;
    this.datepicker.attr("min", win.min).attr("max", win.max).each(function () {
      var last = report.dateLimitLast[this.name] || this.value;
      var fallback = report.clampDayToWindow(last);
      report.dateLimitLast[this.name] = report.inLimitWindow(fallback) ? fallback : win.max;
      if (!report.inLimitWindow(this.value)) {
        this.value = report.dateLimitLast[this.name];
      }
    });
  };

  Report.prototype.enforceDateLimit = function (input) {
    if (!input || !this.dateLimitLast) {
      return;
    }
    this.refreshDateWindow();
    var name = input.name;
    var last = (this.dateLimitLast && this.dateLimitLast[name]) || this.now();
    if (this.inLimitWindow(input.value)) {
      this.dateLimitLast[name] = this.normalizeDay(input.value) || input.value;
      return;
    }
    input.value = last;
  };

  Report.prototype.clampDayToWindow = function (value) {
    var win = this.limitWindow();
    var day = this.normalizeDay(value);
    if (!win || !day) {
      return day || value;
    }
    if (this.inLimitWindow(day)) {
      return day;
    }
    if (day < win.min) {
      return win.min;
    }
    return win.max;
  };

  Report.prototype.clampShortcutDates = function () {
    var win = this.limitWindow();
    var inputs = [];
    this.datepicker.each(function () {
      inputs.push(this);
    });
    if (!win || inputs.length < 2) {
      return;
    }
    var rawStart = inputs[0].value;
    var rawEnd = inputs[1].value;
    var start = this.clampDayToWindow(rawStart);
    var end = this.clampDayToWindow(rawEnd);
    if (start && end && start > end) {
      var rawStartDay = this.normalizeDay(rawStart);
      var rawEndDay = this.normalizeDay(rawEnd);
      if (rawEndDay && rawEndDay < win.min) {
        start = win.min;
        end = win.min;
      } else if (rawStartDay && rawStartDay > win.max) {
        start = win.max;
        end = win.max;
      } else {
        start = win.min;
        end = win.max;
      }
    }
    inputs[0].value = start;
    inputs[1].value = end;
    this.enforceDateLimit(inputs[0]);
    this.enforceDateLimit(inputs[1]);
  };

  Report.prototype.decorateCalendar = function () {
    var win = this.limitWindow();
    if (!win) {
      return;
    }
    $(".date_selector:visible td[date]:not(.unselected_month)").each(function () {
      var day = this.getAttribute("date");
      if (day < win.min || day > win.max) {
        $(this)
          .removeClass("selectable_day hover selected")
          .addClass("unselectable_day");
      } else if ($(this).hasClass("unselectable_day")) {
        $(this).removeClass("unselectable_day").addClass("selectable_day");
      }
    });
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

    data += "&gameIds=" + this.gameIds;

    data +=
      "&IsTradingBackendFieldsVisible=" +
          this.json.Data.IsTradingBackendFieldsVisible;

    data +=
      "&IsEnabledOddsRecudeFieldsVisible=" +
          this.json.Data.IsEnabledOddsRecudeFieldsVisible;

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
      G.util.setHash("#!report.list?" + data);
    } else if (reportType == RTMyHold) {
      // 我的占成
      G.util.setHash("#!report.myhold|list?" + data);
    } else if (reportType == RTDiscount) {
      G.util.setHash("#!report.discount?" + data);
    } else {
      // 分类账、大项分类
      G.util.setHash("#!report.ledger?" + data);
    }
  };

  Report.prototype.get_data = function (data) {
    var _this = this;
    var gameId = $("#game_list").find(".item.active").attr("id");
    if (!data.gameId && gameId) {
      data.gameId = gameId;
    }

    var json = "/Report/GetReportBetDetail";
    if (_this.param.reportType == RTDiscount) {
      json = "/Report/GetReportDiscountBetDetail";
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
    G.util.setHash("#!report.list?" + $.param(data));
  };

  Report.prototype.get_ledger_summary_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    openLedgerPage("ledger", data, this.ledgerParent);
  };

  Report.prototype.get_myhold_summary_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    G.util.setHash("#!report.myhold|list?" + $.param(data));
  };

  Report.prototype.get_member_summary_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    var module =
      _this.param.reportType == RTDiscount
        ? "discount_member_summary"
        : "member_summary";
    G.util.setHash("#!report." + module + "?" + $.param(data));
  };

  Report.prototype.get_larger_summary_data = function (pagerdata) {
    var _this = this;
    var data = $.extend({}, _this.param, pagerdata);
    G.util.setHash("#!report.larger|ledger?" + $.param(data));
  };

  Report.prototype.get_game_checklist = function () {
    var _this = this;
    loadModule({
      html: $("#tpl_gamechecklist").html(),
      json: "/Report/GetCompanyGames",
      bd: $("#gamechecklist"),
      jsonSuccess: function (x) {
        //重整資料結構
        var tempData = {};
        var gameGroupName = {
          1: "高频彩游戏",
          3: "六合彩游戏",
          4: "七星彩游戏",
          7: "对战彩游戏",
          8: "宾果彩游戏",
        };

        $.each(x.Data, function (index, item) {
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
        x.Data = {};
        x.Data.Group = tempData;
        x.Data.gameGroupName = gameGroupName;
        return x;
      },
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
        // 恢复阶段（含 restore_report_type 内层抑制）整体不发起期号加载；
        // 计数式嵌套保证内层退出不覆盖外层，期号只在此处统一发一次。
        _this.enter_period_suppress();
        try {
          _this.restore_report_type();
          _this.restore_games();
          _this.is_select_all(); //呼叫勾選項目顯示邏輯
        } finally {
          _this.exit_period_suppress();
        }
        _this.get_period();
      },
    });
  };

  Report.prototype.game_select_hf = function (val) {
    //val:true 全選，val:false 全不選
    var _this = this;
    var hf_checkbox_arr = $("[gameGroup=1]:not(:disabled)");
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
    var seven_checkbox_arr = $("[gameGroup=4]:not(:disabled)");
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
    var competition_checkbox_arr = $("[gameGroup=7]:not(:disabled)");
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
    var bingo_checkbox_arr = $("[gameGroup=8]:not(:disabled)");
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
    var hf_checkbox_arr = $("[gameGroup=1]:not(:disabled)");
    var six_checkbox_arr = $("[gameGroup=3]:not(:disabled)");
    var seven_checkbox_arr = $("[gameGroup=4]:not(:disabled)");
    var competition_checkbox_arr = $("[gameGroup=7]:not(:disabled)");
    var bingo_checkbox_arr = $("[gameGroup=8]:not(:disabled)");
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
    if (hfCheckCount != hf_checkbox_arr.length || hf_checkbox_arr.length == 0) {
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

    if (
      marksixCheckCount != six_checkbox_arr.length ||
      six_checkbox_arr.length == 0
    ) {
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

    if (
      sevenstarCheckCount != seven_checkbox_arr.length ||
      seven_checkbox_arr.length == 0
    ) {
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

    if (
      competitionCheckCount != competition_checkbox_arr.length ||
      competition_checkbox_arr.length == 0
    ) {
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

    if (
      bingoCheckCount != bingo_checkbox_arr.length ||
      bingo_checkbox_arr.length == 0
    ) {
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
      if (bingoCheckCount != 0) {
        $(".btn_select_none").removeClass("btn");
        $("[balancegroup_all_none=8]").prop("checked", false);
      }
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

  Report.prototype.destroy = function () {
    if (this._dateLimitCapture) {
      document.removeEventListener("click", this._dateLimitCapture, true);
      this._dateLimitCapture = null;
    }
    this.datepicker && this.datepicker.off(".reportDateLimit");
    $(".date_selector").css("display", "none");
  };

  return Report;
});
