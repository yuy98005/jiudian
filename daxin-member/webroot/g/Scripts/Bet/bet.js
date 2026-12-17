define(["Bet/order"], function () {
    G.multi_set = G.multi_set || G.util.global_prop("multi_set");
    G.multi_value = G.multi_value || G.util.global_prop("multi_value");
    G.quickMoneyStatus = G.quickMoneyStatus || G.util.global_prop("quickMoneyStatus");
    G.quickMoneyList = G.quickMoneyList || G.util.global_prop("quickMoneyList");
    G.pre_set = G.pre_set || G.util.global_prop("pre_set");
    G.pre_money = G.pre_money || G.util.global_prop("pre_money");
    

    function Bet(d) {
        this.d = $(d);
        this.id = d.id;
        this.bettype = 1;
        this.playtype = undefined;
        this.config = {
            0: [2, 10, "任选 二"],
            1: [2, 10, "选二 连组"],
            2: [3, 10, "任选 三"],
            3: [3, 10, "选三 前组"],
            4: [4, 10, "任选 四"],
            5: [5, 10, "任选 五"]
        };
        this.json = d.json;
        this.data = d.json.Data;
        this.param = d.json.Param || {};
        this.param.handicapId = parseInt(this.data.HandicapId || this.param.handicapId || 1, 10);
        this.status = this.data.Status;
        this.historyIndex = 0;
        this.codehotIndex = 0;
        //G.quickMoneyStatus = G.util.getCookie('quickMoneyStatus');
        //G.quickMoneyList = JSON.parse(G.util.getCookie('quickMoneyList') == "" ? null : G.util.getCookie('quickMoneyList'));
    }

    Bet.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d).each(function () {
            this.btnSubmit = $("input:submit", this);
            $(this).validate({
                rules: {
                    betmoney: {
                        required: function () {
                            return !G.pre_money;
                        }
                    }
                },
                submitHandler: function (form) {
                    if (!_this.betmoney.val()) {
                        _this.betmoney.val(G.pre_money);
                    }
                    fn = form.getAttribute("fn") || "doSave";
                    _this[fn](form);
                }
            });
        });
        this.preSetting();
        this.premoney = $("#pre_money").blur(function () {
            if (/^[1-9][0-9]*$/.test(this.value)) {
                G.pre_money = this.value;
            }
        });
        this.betmoney = $("#betmoney");
        this.btn_orderconfirm = $("#btn_orderconfirm").on("click", function () {
            if (G.pre_set) {
                if (_this.betmoney.val() == "") {
                    _this.betmoney.val(G.pre_money);
                }
            }
        });
        this.bd_bet = $("#bd_bet");
        this.bd_periodinfo = $("#bd_periodinfo");
        this.bd_periodinfo.on("change", "#handicapId", function () {
            _this.doChangeHandicap(this);
        });
        this.tpl_periodinfo = $("#tpl_periodinfo").html();
        this.bd_topMenuInfo = $("#bd_topMenuInfo");
        this.tpl_topMenuInfo = $("#tpl_topMenuInfo").html();
        this.quickselect = $("#quickselect").on("click", ".fn-quickselect", function () {
            _this.doQuickSelect(this);
        });
        this.bd_dragon_list = $("#bd_dragon_list");

        // if is quick select mode, dont store the history data.
        // 紀錄視窗開啟的來源
        // 若為快選, 則不儲存下單紀錄(防止當前玩法的重複上次下單功能被快選蓋掉)
        G.isQuickSelectMode = false;

        this.tpl_dragon_list = $("#tpl_dragon_list").html();
        this.tpl_SSCRecentData = $("#tpl_SSCRecentData").html();

        this.tpl_historyresult = $("#tpl_historyresult").html();
        this.bd_historyresult = $("#bd_historyresult");

        this.bd_historymodel = $("#bd_historymodel");
        this.tpl_historymodel = $("#tpl_historymodel").html();
        this.tpl_fantandata = $("#tpl_fantandata").html();
        this.bd_fantandata = $("#bd_fantandata");
        this.tpl_fanlu = $("#tpl_fanlu").html();
        this.bd_fanlu = $("#bd_fanlu");


        this.selectCount = $("#selectCount");
        this.d.on("click", ".fn-bettype", function () {
            _this.doChangeBetType(this);
        });
        this.tabItems = $(".tab-item", this.d).each(function (i) {
            $(this).on("click", function () {
                _this.doChangePlayType(this, i);
            });
        });

        this.d.on("click", ".tab-compare .tab-item", function () {
            if (!_this.status) { return false; }
            var index = $(this).find('.item').attr('compare-index') * 1,
                OddsData = _this.data.OddsData[index],
                items = $('.item[group="compare"][position="first"]');
            $.each(items, function (i, d) {
                $(d).attr('id', OddsData[i].BetNo);
                $(d).find('.odds .status1').html(OddsData[i].Odds);
            });
            _this.doReset(false);
        });

        this.d.on("click", ".tab-codehot td", function () {
            _this.codehotIndex = $(this).index();
            _this.doChangeCodeHot(this);
        });
        this.d.on("click", ".item", function () {
            _this.doSelectNumber(this);
        }).on('keydown', '.item', function (e) {
            if (e.keyCode === 13) {
                _this.form.submit();
                return false;
            }
        });

        this.btn_repeat_last_submit = this.d.on("click", ".fn-repeat-bet", function () {
            _this.doRepeatLastSubmit();
        });

        this.d.on("click", ".fn-cancel", function () {
            _this.doReset(true);
        });
        this.d.on("click", ".fn-reset", function () {
            _this.doReset(true);
        });
        this.d.on("keydown", ":text", function (e) {
            return _this.doFilterKeyCode(e, this);
        });
        this.d.on("focusin", ".item-betmoney", function (e) {
            if (G.pre_set && G.pre_money) {
                this.value = G.pre_money;
            } else if (G.quickMoneyStatus == 1) {
                _this.addQuickSelectedMenu(e, this);
            }
        });

        this.d.on("click", ".tab-historymodel", function () {
            _this.historyIndex = $(this).index();
            _this.changeHistoryModel(this);
        });

        //包三dropdown onchange時，各下拉選單可選的球號必須排除其他選單所選的球號
        this.d.on('change', '.bau3 select', function () {
            var bau3_arr = [];
            $('.bau3 select').each(function (i, d) {
                bau3_arr.push($(d).val());
            });
            var removeItem = [];
            removeItem[0] = [bau3_arr[1], bau3_arr[2]];
            removeItem[1] = [bau3_arr[0], bau3_arr[2]];
            removeItem[2] = [bau3_arr[0], bau3_arr[1]];
            $('.bau3 select').each(function (ind, d) {
                $('#bau3_' + ind).empty();
                for (var i = 0; i < 28; i++) {
                    if (i != removeItem[ind][0] && i != removeItem[ind][1]) {
                        $('#bau3_' + ind).append('<option value="' + i + '">' + i + '</option>');
                    }
                }
                $('#bau3_' + ind).val(bau3_arr[ind]);
            });
        });

        this.items = $(".item", this.d).filter(function () {
            return _this.id == "lianma" || _this.id == "guoguan" ? true : this.name != "empty";
        }).each(function () {
            var othis = $(this);
            this.element = othis;
            this.odds = othis.find(".odds");
            this.betmoney = othis.find("input");
        }).on("click", ".name, .odds, .bau3", function (e) {
            if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') {
                return false;
            } else if (e.target.tagName === 'BUTTON') {
                return true;
            }
            _this.doQuickBet(this);
        });

        this.group_tab = $("#betgroup_tab a").each(function (i) {
            var othis = $(this);
            othis.on("click", function () {
                othis.addClass("on").siblings().removeClass("on");
                _this.group_tab_item.addClass("hide").eq(i).removeClass("hide");
            });
        });
        this.group_tab_item = $(".betgroup-tab-items", this.d);
        doc.on("cancelorder." + this.id, function (e, id) {
            _this.doCancelOrder(id);
        });
        doc.on("reset." + this.id, function () {
            _this.doReset(true);
        });
        doc.on("reopen." + this.id, function (e, data) {
            _this.doReOpen(data);
        });
        doc.on("updatestatus." + this.id, function () {
            _this.setStatus(false);
        });
        doc.on("refresh." + this.id, function () {
            _this.refresh();
        });
        doc.on("getLatestNotice." + this.id, function () {
            _this.getLatestNotice();
        });


        this.tpl_notice = $("#tpl_notice").html();
        this.bd_latest_notice = $('#bd_latest_notice');
        this.tpl_latest_notice = $('#tpl_latest_notice').html();
        doc.on("click." + this.id, ".fn-more-notice", function () {
            _this.showNotice();
        });

        doc.on("click", ".fan_click", function () {
            var targetName = this.getAttribute('target');
            $('.' + targetName).click();
        });
        doc.on('click.' + this.id, function (e) {
            $('#quickmoney-list').remove();
        });
        this.d.on("click", ".item-betmoney", function (e) {
            e.stopPropagation();
            e.preventDefault();
        });

        this.d.on("click", ".db", function () {
            var item = $(this).parent().parent().find(".item-betmoney");
            item.val($(this).attr("rel"));
            if (item.attr("id") == 'pre_money') {
                $("#pre_money").keyup();
            }
        });

        this.d.on("click", ".quickSelectedMoney", function () {
            _this.doQuickSelectedMoney();
        });

        //doc.triggerHandler("getMemberInfo");
        doc.triggerHandler("notGetTopMenuInfo");
        //this.updateTopMenu();

        // get top variable. set in company\header.js getLastNotice()
        if (window.top.latestNotice) {
            _this.bd_latest_notice.html(window.top.latestNotice);
        }

        doc.bind("update_notice." + this.id, function (e, str_notice) {
            _this.bd_latest_notice.html(str_notice);
        });
    };

    Bet.prototype.doQuickSelectedMoney = function (e, t) {
        $.dialog({
            title: "快选金额",
            width: "200px",
            html: "/Htmls/Bet/quick-set.html",
            param: [{
            }]
        });
    };
    Bet.prototype.stopQuickMoneyStatus = function (e, t) {
        G.quickMoneyStatus = 0;
        G.util.global_prop({ key: "quickMoneyStatus", val: 0, is_cookie: true });
        $.alert('停用后，如需启用需至快选金额设定视窗点选启用！');
    };



    Bet.prototype.doQuickBet = function (t) {
        var item;
        if (this.bettype == 1 || !this.status || t.parentNode.name == "empty") { return; }
        item = t.parentNode;
        var obj = {};
        obj.BetNo = item.id;
        obj.Odds = item.odds[0].firstChild.innerHTML;
        obj.HandicapId = this.param.handicapId;
        obj.Quick = true;

        if (item.id == '1190000') { //PC蛋蛋 特碼包三 ，多傳入三個所選號碼
            var bau3_selected = [];
            $('.bau3 select').each(function (i, d) {
                bau3_selected.push($(d).val());
            });
            obj.BetOptions = bau3_selected.join(',');
        }


        G.isQuickSelectMode = false;

        $.dialog({
            title: "下注明细(请确认注单)",
            width: "400px",
            html: "/Htmls/Bet/order.html",
            param: [obj]
        });
    };

    Bet.prototype.doQuickSelect = function (t) {
        if (!this.status) {
            $.alert("该期已封盘!");
            return false;
        }
        var _this = this;
        G.get({
            url: "/Member/GetQuickSelectBetOddsData",
            data: { quickSelectId: t.name },
            success: function (x) {
                var obj = {};
                if (!x.Data || !x.Data.BetNoOddsData || x.Data.BetNoOddsData.length === 0) {
                    if (t.name.substr(1, 2) === "30") {
                        $.alert("无此长龙!");
                    } else {
                        $.alert("无对应投注项!");
                    }
                    return;
                }
                var oddsData = x.Data.BetNoOddsData;
                $.each(oddsData, function (i, item) {
                    obj[item.BetNo] = true;
                });
                if (_this.bettype == 1) {
                    _this.items.each(function (i, item) {
                        if (obj[this.id]) {
                            this.element.addClass("selected");
                        }
                    });
                    _this.getBetCount();
                }

                G.isQuickSelectMode = true;

                $.dialog({
                    title: "下注明细(请确认注单)",
                    width: "400px",
                    cancel: function () {
                        _this.doReset(true);
                    },
                    html: "/Htmls/Bet/order.html",
                    param: oddsData
                });
            }
        });
    };

    Bet.prototype.doChangeHandicap = function (select) {
        var handicapId = parseInt(select.value, 10);
        if (!handicapId || handicapId === this.param.handicapId) { return; }
        this.param.handicapId = handicapId;
        this.doReset(true);
        this.refresh();
    };

    Bet.prototype.refresh = function () {
        doc.triggerHandler("notGetTopMenuInfo");
        var _this = this, t1 = $.now();
        this.param.refresh = 1;
        this.param.handicapId = parseInt(this.param.handicapId || this.data.HandicapId || 1, 10);
        G.get({
            scope: this,
            url: "/Bet/GetBetData",
            data: this.param,
            success: function (x) {
                doc.triggerHandler("getSystemSpeed", [t1]);
                if (_this.param.fantan == 1) {
                    x.Data.bet_PageName = 'fantan';
                }
                _this.render(x);
            },
            business: function (data) {
                $.alert(data, function () {
                    parent.doc.triggerHandler("logout");
                });
            }
        });
    };

    Bet.prototype.render = function (x) {
        var _this = this, n = 0, oddsdata = x.Data.OddsDatas;
        if (x.Data.HandicapId) {
            this.param.handicapId = parseInt(x.Data.HandicapId, 10);
            this.data.HandicapId = this.param.handicapId;
            $("#handicapId", this.bd_periodinfo).val(String(this.param.handicapId));
        }
        if (x.Data.ActualCloseTime <= 0 || x.Data.EnabledStatus != 1 || x.Data.IsPaused > 0) {
            x.Data.Status = false;
        }
        else {
            x.Data.Status = true;
        }
        this.setStatus(x.Data.Status);

        doc.triggerHandler("getMemberInfo");

        $('#PeriodId').html(x.Data.PeriodNo);

        this.data.PeriodId = x.Data.PeriodNo;

        this.data.PrevPeriodNo = x.Data.PrevPeriodNo;

        x.Data.HistoryModel = G.format.historymodel(x.Data.HistoryStats, _this.param);

        doc.triggerHandler("updateOpenTime", [x.Data]);

        _this.doUpdateDoubleDragonData(x);

        _this.doUpdateHistoryResult(x);

        var newOddsData = {};

        $.each(x.Data.OddsDatas, function (i, item) {
            newOddsData[item.BetNo] = {
                Odds: item.Odds,
                IsPaused: item.IsPaused
            };
        });

        $.each(this.data.Odds, function (i, item) {
            var newOddsDataObj = newOddsData[item.BetNo];
            if (newOddsDataObj) {
                if (item.Odds != newOddsDataObj.Odds) {
                    var el = document.getElementById(item.BetNo);
                    if (el) {
                        el.odds.addClass("flag-oddschange")[0].firstChild.innerHTML = newOddsDataObj.Odds;
                    }
                    n++;
                }
                if (item.IsPaused != newOddsDataObj.IsPaused) {
                    $("#" + item.BetNo).removeClass("selected")[newOddsDataObj.IsPaused == "0" ? "removeClass" : "addClass"]("status-stop")[0].betmoney.prop("disabled", (newOddsDataObj.IsPaused == "0" ? false : true));
                }
            }
        });
        if (n && this.status) {
            this.d.addClass("oddschange").delay(3000).queue(function () {
                _this.d.removeClass("oddschange").dequeue();
                $(".flag-oddschange", _this.d).removeClass("flag-oddschange");
            });
        }

        this.data.Odds = oddsdata;
        this.data.OddsData = G.format.oddsdata(x.Data.OddsDatas, G.marketTypeId[this.param.Link], this.param);
    };
  
    Bet.prototype.doUpdateDoubleDragonData = function (data) {
        loadModule({
            html: this.tpl_dragon_list,
            jsondata: data,
            bd: this.bd_dragon_list
        });

        data.HistoryIndex = this.historyIndex;
        data.CodehotIndex = this.codehotIndex;
        loadModule({
            html: this.tpl_historymodel,
            bd: this.bd_historymodel,
            jsondata: data,
            param: this.param
        });
    };

    Bet.prototype.doUpdateFantanData = function (data) {
        //番路圖
        loadModule({
            html: this.tpl_fanlu,
            bd: this.bd_fanlu,
            jsondata: data,
            param: this.param
        });
        //走勢圖
        loadModule({
            html: this.tpl_fantandata,
            bd: this.bd_fantandata,
            jsondata: data,
            param: this.param
        });
    };

    Bet.prototype.doUpdateHistoryResult = function (data) {
        var _this = this;
        this.param.historyResultIndex = G.historyResultIndex;
        loadModule({
            html: this.tpl_historyresult,
            bd: this.bd_historyresult,
            jsondata: data,
            param: this.param,
            renderSuccess: function () {
                $("#dialog_historyresult").html(_this.bd_historyresult.html());
            }
        });
    };

    Bet.prototype.setStatus = function (Status) {
        if (this.status == Status) { return; }
        this.status = Status;
        if (!Status) {
            this.d.addClass("handicap-closed");
            this.items.each(function () {
                this.betmoney.prop("disabled", true);
            });
            this.form[0].btnSubmit.prop("disabled", true);
            this.betmoney.prop("disabled", true);
            this.premoney.prop("disabled", true);
            $('.bau3 select').prop("disabled", true);
        } else {
            this.d.removeClass("handicap-closed");
            this.items.each(function () {
                this.betmoney.prop("disabled", false);
            });
            this.form[0].btnSubmit.prop("disabled", false);
            this.betmoney.prop("disabled", false);
            this.premoney.prop("disabled", false);
            $('.bau3 select').prop("disabled", false);
        }
    };

    Bet.prototype.doChangeBetType = function (t) {
        this.form.find('.arrow_box').remove();
        if (t.name == this.bettype) { return; }
        this.bettype = t.name;
        $(t).addClass("on").siblings().removeClass("on");
        this.bd_bet[this.bettype == 1 ? "removeClass" : "addClass"]("normalbet");
        this.doReset();
    };

    Bet.prototype.doSelectNumber = function (t) {
        var ind;
        if (this.bettype == 2 || t.name == "empty" || !this.status || $(t).hasClass("status-stop")) { return; }
        if (this.id == 'guoguan') {
            var group = $(t).attr('group');
            if (group == 'guoguan') {
                var guoguan_period = $(t).attr('guoguan-period'),
                    selectedFlag = $(t).hasClass('selected') ? true : false;
                $('[guoguan-period=' + guoguan_period + ']').removeClass('selected');
                if (!selectedFlag) {
                    $(t).addClass('selected');
                }
            }
            if (group == 'compare') {
                var compareBetHeader = $('.tab-compare .tab-item.active');
                if (compareBetHeader.length < 1) {
                    $.alert("请选择 比大小玩法!");
                    return false;
                }

                if ($(t).hasClass('unclick')) { return; }
                $(t).toggleClass("selected");
                if ($(t).attr('position') == 'first') {
                    ind = $(t).attr('compare-first-index');
                    $('.item[compare-second-index="' + ind + '"]').toggleClass('unclick');
                }
                if ($(t).attr('position') == 'second') {
                    ind = $(t).attr('compare-second-index');
                    $('.item[compare-first-index="' + ind + '"]').toggleClass('unclick');
                }
            }

        } else {
            $(t).toggleClass("selected");
            this.changeFantanImg();
            this.getBetCount();
        }
    };

    Bet.prototype.doChangePlayType = function (t, index) {
        if (this.bettype == 2 || t.name == "empty" || !this.status) { return; }
        if ($(t).hasClass('active')) {
            this.playtype = undefined;
            $(t).removeClass("active").siblings().removeClass("active");
        } else {
            this.playtype = index;
            $(t).addClass("active").siblings().removeClass("active");
        }
    };

    Bet.prototype.getBetCount = function () {
        var len = this.items.filter(".selected").length;
        if (!len) {
            this.selectCount.parent().addClass("hide");
        } else {
            if (this.id == "lianma") {
                this.setNumberText(len);
            } else {
                this.selectCount.html(len).parent().removeClass("hide");
            }
        }
    };

    Bet.prototype.changeFantanImg = function () {
        var _1fan = $('._1fan').hasClass("selected");
        var _2fan = $('._2fan').hasClass("selected");
        var _3fan = $('._3fan').hasClass("selected");
        var _4fan = $('._4fan').hasClass("selected");
        $('._34fan').prop('src', _3fan && _4fan ? '/Images/img_colorblock1-4.png' : !_3fan && _4fan ? '/Images/img_colorblock1-2.png' : _3fan && !_4fan ? '/Images/img_colorblock1-3.png' : '/Images/img_colorblock1.png');
        $('._32fan').prop('src', _3fan && _2fan ? '/Images/img_colorblock2-4.png' : !_3fan && _2fan ? '/Images/img_colorblock2-2.png' : _3fan && !_2fan ? '/Images/img_colorblock2-3.png' : '/Images/img_colorblock2.png');
        $('._41fan').prop('src', _4fan && _1fan ? '/Images/img_colorblock3-4.png' : !_4fan && _1fan ? '/Images/img_colorblock3-2.png' : _4fan && !_1fan ? '/Images/img_colorblock3-3.png' : '/Images/img_colorblock3.png');
        $('._12fan').prop('src', _1fan && _2fan ? '/Images/img_colorblock4-4.png' : !_1fan && _2fan ? '/Images/img_colorblock4-3.png' : _1fan && !_2fan ? '/Images/img_colorblock4-2.png' : '/Images/img_colorblock4.png');
    };

    Bet.prototype.setNumberText = function (length) {
        var arr = [], str = "";
        this.items.filter(".selected").each(function () {
            arr.push(this.id);
        });
        arr.sort(function (a, b) {
            return a - b;
        });
        arr = arraymap(arr, function (o) { return o < 10 ? "0" + o : o; });
        if (this.playtype != undefined) {
            if (length >= this.config[this.playtype][0]) {
                str = " 共有注数 " + combin(arr, this.config[this.playtype][0]).length;
            }
        }
        this.selectCount.html("<span class='red'>" + arr.join(",") + "</span>" + str).parent().removeClass("hide");
    };

    Bet.prototype.doSave = function (form) {
        var _this = this, arr = [], number, multi = G.multi_set ? G.multi_value : 1, betmoney = this.betmoney.val() * multi, _arr, obj, bau3_selected;


        this.items.each(function () {
            if (_this.bettype == 1) {
                if (this.className.indexOf("selected") > -1) {
                    obj = {};
                    obj.BetNo = this.id;
                    obj.Odds = this.odds[0].firstChild.innerHTML;
                    obj.BetMoney = betmoney || G.pre_money;
                    obj.HandicapId = _this.param.handicapId;
                    if (this.id == '1190000') {
                        bau3_selected = [];
                        $('.bau3 select').each(function (i, d) {
                            bau3_selected.push($(d).val());
                        });
                        obj.BetOptions = bau3_selected.join(',');
                    }
                    arr.push(obj);
                }
            } else {
                if (this.betmoney.val() != undefined && this.betmoney.val() != "") {
                    obj = {};
                    obj.BetNo = this.id;
                    obj.Odds = this.odds[0].firstChild.innerHTML;
                    obj.BetMoney = this.betmoney.val() * multi;
                    obj.HandicapId = _this.param.handicapId;
                    if (this.id == '1190000') {
                        bau3_selected = [];
                        $('.bau3 select').each(function (i, d) {
                            bau3_selected.push($(d).val());
                        });
                        obj.BetOptions = bau3_selected.join(',');
                    }
                    arr.push(obj);
                }
            }
        });
        if (!arr.length) {
            $.alert("未选择任何号码!");
            return false;
        } else {
            if (this.id == "lianma") {
                if (this.playtype == undefined) {
                    $.alert("请选择玩法!");
                    return false;
                } else if (arr.length < this.config[this.playtype][0]) {
                    $.alert("至少选择" + this.config[this.playtype][0] + "个号码!");
                    return false;
                } else if (arr.length > this.config[this.playtype][1]) {
                    $.alert("最多选择" + this.config[this.playtype][1] + "个号码!");
                    return false;
                } else {
                    _arr = arraymap(arr, function (o) { return o.BetNo * 1; });
                    _arr = _arr.sort(function (a, b) {
                        return a - b;
                    });
                    arr = [{
                        BetNo: this.data.Odds[this.playtype].BetNo,
                        Odds: this.data.Odds[this.playtype].Odds,
                        BetMoney: betmoney,
                        HandicapId: _this.param.handicapId,
                        SubIds: _arr.join(","),
                        SubBetItem: arraymap(combin(_arr, this.config[this.playtype][0]), function (o) { return o.join(","); })
                    }];
                }
            }
        }
        arr.sort(function (a, b) {
            return Number(a.BetNo) - Number(b.BetNo);
        });


        G.isQuickSelectMode = false;

        $.dialog({
            title: "下注明细(请确认注单)",
            width: "400px",
            html: "/Htmls/Bet/order.html",
            param: arr
        });
    };

    //赔率变动后重新打开未成交的注单
    Bet.prototype.doReOpen = function (data) {
        var _this = this;
        $.each(data, function (i, item) {
            _this.items.filter("[id=" + item.BetNo + "]").addClass("selected");
        });
        $.dialog({
            title: "下注明细(请确认注单)",
            width: "400px",
            html: "/Htmls/Bet/order.html",
            param: data
        });
        doc.triggerHandler("loop");
    };

    Bet.prototype.doCancelOrder = function (id) {
        this.items.each(function () {
            if (this.id == id) {
                $(this).removeClass("selected")[0].betmoney.val("");
                return false;
            }
        });
    };

    Bet.prototype.doRepeatLastSubmit = function () {

        var _this = this, id_list = "_", arr = [], i;
        var betNoMoneyMap = {};
        var link = this.d[0].json.Param.Link;
        var previousData = [];

        // 封盤則直接return
        if (_this.status == false) return;

        if (parent.G.savedHistorySendData) {
            if (parent.G.savedHistorySendData[Global.GameId + "_" + link]) {
                previousData = parent.G.savedHistorySendData[Global.GameId + "_" + link];
            }
        }

        if (!previousData.length) {
            $.alert("查无上次下单纪录!");
            return false;
        }

        if (_this.id == 'bet') {
            var betDataMap = {};
            for (i = 0; i < previousData.length; i++) {
                id_list = id_list.concat(previousData[i].BetNo) + "_";
                betDataMap[previousData[i].BetNo] = previousData[i];
            }
            this.items.each(function () {
                if (id_list.indexOf("_" + this.id + "_") > -1) {
                    var obj = betDataMap[this.id];
                    obj.Odds = this.odds[0].firstChild.innerHTML;
                    arr.push(obj);
                }
            });
        } else if (_this.id == 'lianma') {
            for (i = 0; i < previousData.length; i++) {
                id_list = id_list.concat(previousData[i].BetNo) + "_";
                betNoMoneyMap[previousData[i].BetNo] = previousData[i].BetMoney;
            }

            var _arr = [];
            _arr = arraymap(arr, function (o) { return o.BetNo * 1; });
            _arr = _arr.sort(function (a, b) {
                return a - b;
            });

            // 從上次下單的betno找到當前賠率
            var curOdds = null;
            for (i = 0; i < this.data.Odds.length; i++) {
                if (this.data.Odds[i].BetNo == previousData[0].BetNo) {
                    curOdds = this.data.Odds[i].Odds;
                    break;
                }
            }

            if (curOdds == null) {
                $.alert("查无上次下单纪录!");
                return;
            }

            arr = [{
                BetNo: previousData[0].BetNo,
                Odds: curOdds, // pick current odd.
                BetMoney: previousData[0].BetMoney,
                SubIds: previousData[0].SubIds,
                SubBetItem: previousData[0].SubBetItem
            }];
        } else if (_this.id == 'guoguan') {
            var compareFirstBetItemList = $('.item[group="compare"][position="first"]'); //第一顆

            for (i = 0; i < compareFirstBetItemList.length; i++) {
                betNo = $(compareFirstBetItemList[i]).attr('id');
                betNoMoneyMap[betNo] = $(compareFirstBetItemList[i]).find('.status1').html();
            }

            for (i = 0; i < previousData.length; i++) {
                arr.push({
                    BetNo: previousData[i].BetNo,
                    Odds: betNoMoneyMap[previousData[i].BetNo],
                    BetMoney: previousData[i].BetMoney,
                    Compare: previousData[i].Compare
                });
            }
        } else {
            console.warn('unknown playtype: ' + _this.id + ', forget to handle ?');
        }

        // note: 原先談定之"重複上次下單"功能是透過游戏+玩法做key, 確保各玩法都能保存自己的紀錄 
        // 若使用快選, 則上次下注內容可能與當前選擇玩法不同, 導致找不到當前賠率, 使得arr為空
        // 討論後此種呈現應為合理, 故不修改邏輯, 僅加上判斷避免template error
        if (!arr.length) {
            $.alert("查无上次下单纪录!");
            return false;
        }

        $.dialog({
            title: "下注明细(请确认注单)",
            width: "400px",
            html: "/Htmls/Bet/order.html",
            param: arr
        });
    };

    Bet.prototype.doReset = function (isreset) {
        if (isreset && !G.pre_set) {
            this.dom_pre_money.val("");
            this.betmoney.val("");
            G.pre_money = "";
        }
        this.items.removeClass("selected").removeClass("unclick").each(function () {
            this.betmoney.val("");
        });

        $('._34fan').prop('src', '/Images/img_colorblock1.png');
        $('._32fan').prop('src', '/Images/img_colorblock2.png');
        $('._41fan').prop('src', '/Images/img_colorblock3.png');
        $('._12fan').prop('src', '/Images/img_colorblock4.png');
        this.getBetCount();
    };

    Bet.prototype.doFilterKeyCode = function (e, t) {
        var keyCode = e.keyCode;
        if (this.ctrlDown && (keyCode === 65 || keyCode === 67 || keyCode === 86 || keyCode === 88)) {
            // a: 65, c: 67, v: 86, x: 88
            this.ctrlDown = false;
            return true;
        }
        this.ctrlDown = e.ctrlKey;
        if (!e.shiftKey && (keyCode > 47 && keyCode < 58 || keyCode > 95 && keyCode < 106 || keyCode == 46 || keyCode == 8 || keyCode == 9 || keyCode == 13 || keyCode == 37 || keyCode == 39) || keyCode == 229 || keyCode == 231) {
            if (t.value == "" && (keyCode == 48 || keyCode == 96)) {
                return false;
            }
        } else {
            return false;
        }
    };

    Bet.prototype.doChangeCodeHot = function (element) {
        var t = $(element), index = t.index();
        t.addClass("on").siblings().removeClass("on");
        $(".codehot-item", this.d).addClass("hide").eq(index).removeClass("hide");
        $(".item-historymodel", this.d).addClass("hide").eq(index).removeClass("hide");
    };

    Bet.prototype.changeHistoryModel = function (t) {
        var target = t.getAttribute("target"), index = $(t).index();
        $(t).addClass("on").siblings().removeClass("on");
        $(".item-sub", target).addClass("hide").eq(index).removeClass("hide");
    };

    Bet.prototype.getLatestNotice = function () {
        //var _this = this;
        //loadModule({
        //    bd: this.bd_latest_notice,
        //    html: this.tpl_latest_notice,
        //    json: "/Notice/GetNoticeData"
        //});
    };

    Bet.prototype.showNotice = function () {
        window.top.doc.find("#fn_more_notice").click(); // trigger outside
        //var _this = this;
        //G.post({
        //    url: "/Notice/GetNoticeData?isLimit=0&dataNum=100",
        //    success: function (x) {
        //        $.dialog({
        //            title: "公告",
        //            html: _this.tpl_notice,
        //            button: ["确定"],
        //            jsondata: x,
        //            closeBtn: false
        //        });
        //    }
        //});
    };

    Bet.prototype.destroy = function () {
        if (this.timer) {
            clearTimeout(this.timer);
        }
    };

    Bet.prototype.updateTopMenu = function () {
        //更新topMenu
        loadModule({
            html: this.tpl_topMenuInfo,
            bd: this.bd_topMenuInfo,
            jsondata: { Data: this.data },
            param: this.param
        });
    };

    Bet.prototype.preSetting = function () {
        var _this = this;
        this.dom_pre_set = $("#pre_set").prop("checked", G.pre_set ? true : false).on("click", function () {
            G.pre_set = this.checked;
            G.util.global_prop({ key: "pre_set", val: this.checked });
        });
        this.dom_pre_money = $("#pre_money").val(G.pre_set ? G.pre_money : "").on("keyup", function () {
            if (/^[1-9]\d*$/.test(this.value) || !this.value) {
                G.pre_money = this.value;
                G.util.global_prop({ key: "pre_money", val: this.value });
                _this.betmoney.val(this.value);
            }
        });
        this.multi_set = $("#multi_set").prop("checked", G.multi_set ? true : false).on("change", function () {
            G.multi_set = this.checked;
            G.util.global_prop({ key: "multi_set", val: this.checked });
            _this.multi_items.prop("disabled", (G.multi_set ? false : true));
        });
        G.multi_value = G.multi_value || 100;
        this.multi_items = $("[name=multi_item]").prop("disabled", G.multi_set ? false : true).on("change", function () {
            G.multi_value = this.value * 1;
            G.util.global_prop({ key: "multi_value", val: this.value * 1 });
        });
        this.multi_items.filter("[value=" + G.multi_value + "]").prop("checked", true);
    };

    Bet.prototype.addQuickSelectedMenu = function (e, t) {
        var _this = this;
        var buttonMoneyList = G.quickMoneyList;
        var element = $(t);
        var html = G.util.compile('\
                <div class="quickmoney-list" id="quickmoney-list">\
                    {{each List as item}}\
                        <div class="item fn-quickbet-item" name="{{item}}">下注{{item}}元</div>\
                    {{/each}}\
                    <div class="item fn-stop-quickmoney">\
                        <span class="red">停用</span>\
                    </div>\
                </div>\
            ', { List: buttonMoneyList });

        $('#quickmoney-list').remove();
        $(html).appendTo(document.body).css({
            left: element.offset().left,
            top: function () {
                var _h = element.offset().top + element.height() + 2;
                if (_h + $(this).height() > $(window).height()) {
                    return element.offset().top - $(this).height() - 2;
                } else {
                    return element.offset().top + element.height() + 2;
                }
            }
        }).on("click", ".fn-quickbet-item", function (e) {
            t.value = $(this).attr("name");
            $(t).trigger("blur");
        }).on("click", ".fn-stop-quickmoney", function () {
            _this.stopQuickMoneyStatus();
        });
        e.stopPropagation();
    };

    return Bet;
});