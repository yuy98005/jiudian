define([], function () {

    function Monitor(d) {
        this.d = $(d);
        this.json = d.json;
        this.data = d.json.Data;
        this.param = d.json.Param;
        this.status = this.data.MainData.CurrentPeriod.IsOpened;
        this.oddsDelta = G.oddsDelta || 0.005;
        this.property = ["Odds", "TotalMoney", "HoldMoney"];
        this.is_allow_sell = this.data.IsAllowSell;

        //上方控制項
        this.BETNOS = (function () {
            // 0=全部, 1= 號碼, 2=兩面, 3 = 過關,  4 = 比大小,  5 = 特码,  6 = 色波,  7 = 五行, 8 = 四季
            var o = { 0: [], 1: [], 2: [], 3: [], 4: [], 5: [], 6: [], 7: [], 8: [] }, betno, pre, marketTypeId;
            var controlBetSelected = G.monitorControlSelectedBet;
            $.each(d.json.Data.MainData.OddsData, function (i, item) {
                betno = String(item.BetNo);
                marketTypeId = String(item.MarketTypeId);
                o[0].push(betno);
                // [1, 2, 3, 4,5, 6,7,8] 對應上方的o
                $.each([1, 2, 3, 4, 5, 6, 7, 8], function (i, k) {
                    if ($.inArray(marketTypeId, controlBetSelected[k]) != -1) {
                        o[k].push(betno);
                        return false;
                    }
                });
            });
            return o;
        }());
        this.betno = {};
        this.marketType = {};
        this.PeriodId = this.data.MainData.CurrentPeriod.PeriodNo;
    }

    Monitor.prototype.init = function () {
        var _this = this;
        this.form = $("form");
        this.form.each(function () {
            $(this).validate({
                submitHandler: function (form) {
                    _this[form.getAttribute("fn") || "doSave"](form);
                }
            });
        });
        this.ifr_download = $("#ifr_download");
        this.dialog_odds = $("#dialog_odds");
        this.tpl_dialog_odds = $("#tpl_dialog_odds").html();
        this.odds_step = $("#odds_step").on("change", function () {
            _this.oddsDelta = this.value * 1;
            G.oddsDelta = _this.oddsDelta;
        }).val(G.oddsDelta || this.oddsDelta);
        this.subCompanyId = $("#subCompanyId").val();
        this.odds_step_val = G.odds_step * 1;
        this.sel_betnos = $("#sel_betnos");
        this.totalCountData = $(".total-count-data");
        this.bd_totalcountdata = $("#bd_totalcountdata").on("click", "a", function () {
            G.util.setHash($(this).attr("href") + "&subCompanyId=" + G.util.global_prop("subcompanyid"));
            return false;
        });
        this.tpl_totalcountdata = $("#tpl_totalcountdata").html();
        this.bd_missdata = $("#bd_missdata");
        this.tpl_missdata = $("#tpl_missdata").html();
        this.bd_package_handicap_info = $("#bd_package_handicap_info");
        this.tpl_package_handicap_info = $("#tpl_package_handicap_info").html();
        this.bd_company_list = $("#bd_company_list");
        this.tpl_company_list = $("#tpl_company_list").html();
        this.bd_doubledragondata = $("#bd_doubledragondata");
        this.tpl_doubledragondata = $("#tpl_doubledragondata").html();
        this.bd_fantandata = $("#bd_fantandata");
        this.tpl_fantandata = $("#tpl_fantandata").html();
        this.summoney = $(".summoney", this.d);
        this.tbody_winorlose = $("#tbody_winorlose");
        this.bd_periodinfo = $("#bd_periodinfo");
        this.tpl_periodinfo = $("#tpl_periodinfo").html();
        this.form = $('form', this.d);
        this.package = $('[name=packageId]', this.form);
        this.handicap = $('[name=handicapId]', this.form);
        this.subCompanyBatchModifyCheckbox = $('.fn-sub-company-batch-modify-odds-checkbox');

        this.d.on('click', '.subnav a.item', function () {
            var href = $(this).attr('href');
            G.util.setHash(href + (/\?/.test(href) ? "&" : "?") + "subCompanyId=" + G.util.global_prop("subcompanyid"));
            return false;
        });
        this.winorlose = (function () {
            var obj = {}, arr = [];
            $(".item-winorlose", _this.d).each(function () {
                arr.push({
                    id: this.getAttribute("_id"),
                    el: this
                });
            });
            arr.sort(function (a, b) {
                return a.id - b.id;
            });
            return arr;
        }());
        $("tr[name=betno]", this.d).each(function (i) {
            var $this = $(this),
                betno = $this.add(_this.winorlose[i] && _this.winorlose[i].el || null);
            _this.betno[this.id] = {
                BetNo: betno,
                Odds: $(".Odds", betno),
                TotalMoney: $(".TotalMoney", betno),
                HoldMoney: $(".HoldMoney", betno)
            };
            var marketType = $this.attr('marketType');
            if (_this.marketType[marketType]) {
                _this.marketType[marketType].push(betno);
            } else {
                _this.marketType[marketType] = [betno];
            }
        });
        this.$CompanySell = $('.fn-company-sell');
        this.d.on("click", ".fn-betlist", function () {
            _this.openBetList();
        });
        this.d.on("click", ".fn-tiaopeilist", function () {
            _this.openTiaoPeiList();
        });
        this.d.on("click", ".fn-refresh", function () {
            doc.triggerHandler("loop");
        });
        this.d.on("change", "select", function () {
            if (this.name === 'subCompanyId') {
                _this.subCompanyId = this.value;
                G.util.global_prop({ key: "subcompanyid", val: this.value });
                _this.$CompanySell[this.value === '0' ? 'removeClass' : 'addClass']('disabled');
                _this.doRefreshPage({
                    subCompanyId: _this.subCompanyId
                });

                return false;
            }
            if (this.name == "packageId" || this.name == "handicapId" || this.name == "statMoney") {
                doc.triggerHandler("loop");
            }
        });
        this.d.on("click", ".fn-view-detail", function () {
            _this.doViewDetail(this);
        });
        this.d.on("click", ".fn-close-dialog-odds", function () {
            _this.dialog_odds.addClass("hide");
        });

        this.d.on("click", ".fn-download", function () {
            _this.doDownLoad();
        });

        doc.on("refresh.monitor", function () {
            _this.refresh();
        });
        doc.on("keydown.monitor", function (e) {
            if (e.keyCode == 27) {
                _this.dialog_odds.addClass("hide");
            }
        }).on("close_dialog_odds.monitor", function () {
            _this.dialog_odds.addClass("hide");
        });
        this.d.on("click", ".fn-fullodds", function () {
            _this.doChangeOdds(this);
        });

        this.d.on("click", ".fn-itemodds", function () {
            _this.doChangeOdds(this);
        });
        this.d.on("click", ".Odds", function () {
            _this.doQuickChangeOdds(this);
        });
        this.d.on("click", ".fn-status", function () {
            _this.doChangeStatus(this);
        });
        this.d.on("click", ".fn-company-sell", function () {
            if (_this.subCompanyId !== '0' && typeof (_this.subCompanyId) !== 'undefined') {
                return false;
            }
            _this.doCompanySellBet(this);
        });
        this.d.on("click", ".fn-sell", function () {
            _this.doSellBet(this);
        });

        this.d.on("click", ".fn-sub-company-batch-modify-odds-checkbox", function () {
            G.isSubCompanyBatchModifyOdds = _this.subCompanyBatchModifyCheckbox.prop('checked') == true ? true : false;
        });

        if (G.isSubCompanyBatchModifyOdds) {
            _this.subCompanyBatchModifyCheckbox.prop('checked', true);
        }
    };

    Monitor.prototype.doChangeOdds = function (t) {
        if (!this.status) { return; }
        var _this = this, betno = t.parentNode.getAttribute("betno"), oddsDelta = t.name == 1 ? this.oddsDelta : this.oddsDelta * -1,
            data = {
                oddsDelta: oddsDelta,
                periodNo: this.PeriodId
            };

        if (betno != undefined) {
            data.betNos = JSON.stringify([betno]);//(列表調賠)
        } else {
            data.betNos = JSON.stringify(this.BETNOS[this.sel_betnos.val()]);  //(上方全部調賠)
        }
        if (t.disabled) { return; }
        t.disabled = true;

        if (this.subCompanyBatchModifyCheckbox.prop('checked') && this.subCompanyId == 0) {
            G.post({
                url: "/Monitor/UpdateOddsForMultiSubCompany",
                data: data,
                success: function (res) {
                    doc.triggerHandler("loop");
                    if (res.Data.length > 0) {
                        $.alert(res.Data.join('<br>'));
                    }
                },
                complete: function (x) {
                    t.disabled = false;
                }
            });
        } else {
            data.subCompanyId = this.subCompanyId;
            G.post({
                url: "/Monitor/UpdateOdds",
                data: data,
                success: function () {
                    doc.triggerHandler("loop");
                },
                complete: function (x) {
                    t.disabled = false;
                }
            });
        }
    };

    Monitor.prototype.doChangeStatus = function (t) {
        var sel_marketTypeIds = $(t).next("select"),
            data = {
                isPaused: t.name,
                marketTypeIds: ""
            };
        if (sel_marketTypeIds.length) {
            var arr = sel_marketTypeIds.val().replace(/\s/g, '').split(',');
            data.marketTypeIds = JSON.stringify(arr);
        } else {
            data.marketTypeIds = this.param.marketTypeIds;
        }
        if (t.disable) {
            return;
        }
        t.disable = true;
        G.post({
            url: "/Monitor/UpdateStatus",
            data: data,
            success: $.proxy(function (data) {
                if (!this.marketType) return;
                var _this = this,
                    arr = JSON.parse(data.marketTypeIds);
                $.each(arr, function (i, item) {
                    if (_this.marketType[item]) {
                        $.each(_this.marketType[item], function () {
                            this[data.isPaused === '1' ? 'addClass' : 'removeClass']('status-stop');
                        });
                    }
                });
            }, this, data),
            complete: function () {
                t.disable = false;
            }
        });
    };

    Monitor.prototype.doDownLoad = function () {
        var _this = this;
        $.confirm("确定下载注单列表吗?", function (index) {
            $.close(index);
            _this.ifr_download.attr("src", SESSIONID + "/Monitor/ExportBetList?&marketTypeIds=" + _this.param.marketTypeIds);
        });

    };

    Monitor.prototype.openBetList = function () {
        var url = "#" + encodeURIComponent("!monitor.betlist?popup=1");
        var windowName = "Instance" + new Date().getTime();
        var features = {
            width: 1240,
            innerWidth: 1240,
            height: 500,
            scrollbars: 'yes'
        };
        // Reset for cross browsers
        var resetWindowOpen = "top=nInt,left=nInt,width=nInt,height=nInt,location=yes,menubar=no,resizable=yes,status=no,toolbar=no,";
        var windowFeatures = resetWindowOpen + $.map(features, function (val, key) {
            return key + '=' + val;
        }).join(',');
        window.open(url, windowName, windowFeatures);
    };

    Monitor.prototype.openTiaoPeiList = function () {
        var url = "#" + encodeURIComponent("!monitor.tiaopei?popup=1&showNotice=0");
        var windowName = "Instance" + new Date().getTime();
        var features = {
            width: 1800,
            innerWidth: 1800,
            height: 815,
            scrollbars: 'yes'
        };
        // Reset for cross browsers
        var resetWindowOpen = "top=0,left=0,location=yes,menubar=no,resizable=yes,status=no,toolbar=no,";
        var windowFeatures = resetWindowOpen + $.map(features, function (val, key) {
            return key + '=' + val;
        }).join(',');
        window.open(url, windowName, windowFeatures);
    };

    Monitor.prototype.refresh = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        data = $.extend({}, this.param, data);
        data.subCompanyId = this.subCompanyId;
        G.get({
            scope: this,
            url: "/Monitor/GetPageRefresh",
            data: data,
            success: function (x) {
                x = G.format.monitor(x, _this.param, G.marketTypeId[_this.param.Link]);
                if (_this.PeriodId != x.Data.MainData.CurrentPeriod.PeriodNo) {
                    if (_this.PeriodId == 0 || x.Data.MainData.CurrentPeriod.PeriodNo == 0) {
                        G.util.reload();
                    } else {
                        _this.render(x);
                        document.getElementById("PeriodId").innerHTML = x.Data.MainData.CurrentPeriod.PeriodNo;
                        _this.PeriodId = x.Data.MainData.CurrentPeriod.PeriodNo;
                    }
                } else {
                    _this.render(x);
                }
                $("#TodayProfit").html(G.util.format_mathround(x.Data.MainData.TodayProfit));
                $("#TodayProfit")[x.Data.MainData.TodayProfit < 0 ? "addClass" : "removeClass"]("red");
            }
        });
    };

    Monitor.prototype.render = function (x) {
        var _this = this;
        this.setStatus(x.Data.MainData.CurrentPeriod.IsOpened);
        if (this.data.MainData.CurrentPeriod.PeriodNo != x.Data.MainData.CurrentPeriod.PeriodNo && x.Data.MainData.CurrentPeriod.IsOpened || this.data.MainData.LastDrawPeriodNo != x.Data.MainData.LastDrawPeriodNo) {
            this.doRefreshPage();
            this.data.MainData.CurrentPeriod.PeriodNo = x.Data.MainData.CurrentPeriod.PeriodNo;
            this.data.MainData.LastDrawPeriodNo = x.Data.MainData.LastDrawPeriodNo;
            this.dialog_odds.addClass('hide');
        } else {
            doc.triggerHandler("updateOpenTime", [x.Data]);
        }
        this.markChangedOdds(x);
        this.updateTotalCountData(x);
        this.updateSumMoney(x);
        this.updateWinOrLose();
        this.data.MainData.OddsData = x.Data.MainData.OddsData;
    };

    Monitor.prototype.doUpdatePeriodInfo = function (data) {
        loadModule({
            html: this.tpl_periodinfo,
            bd: this.bd_periodinfo,
            jsondata: data,
            param: this.param
        });
    };

    Monitor.prototype.updateWinOrLose = function () {
        if (!this.winorlose.length) { return; }
        var frg = document.createDocumentFragment(), innerText = this.winorlose[0].el.innerText ? "innerText" : "textContent";
        this.winorlose.sort(function (a, b) {
            return a.el.cells[3][innerText].replace(",", "") - b.el.cells[3][innerText].replace(",", "") || a.id - b.id;
        });

        $.each(this.winorlose, function (i, item) {
            frg.appendChild(item.el);
        });
        this.tbody_winorlose.append(frg);
    };


    //頭部玩法匯總
    Monitor.prototype.updateSumMoney = function (x) {
        var SumMoney = x.Data.MainData.SumMoney;
        this.summoney.each(function (i) {
            this.innerHTML = G.util.format_thousands(SumMoney[i] ? G.util.evenRound(SumMoney[i]) : 0);
        });
    };

    Monitor.prototype.markChangedOdds = function (x) {
        if (!this.data || !this.data.MainData.OddsData || this.data.MainData.OddsData.length === 0) {
            if (x.Data.MainData.OddsData.length !== 0) {
                G.util.reload();
            }
            return;
        }
        var _this = this, n = 0;
        $.each(x.Data.MainData.OddsData, function (i, item) {
            $.each(_this.property, function (j, _item) {
                if (item[_item] != _this.data.MainData.OddsData[i][_item]) {
                    if (j === 0) {
                        // Odds
                        _this.betno[item.BetNo][_item].html(G.util.format_thousands(G.util.evenRound(item[_item], 4)));
                    } else {
                        // TotalMoney or HoldMoney
                        _this.betno[item.BetNo][_item].html(G.util.format_thousands(G.util.evenRound(item[_item])));
                    }
                    _this.betno[item.BetNo][_item].removeClass("red");
                    if (item[_item] < 0) {
                        _this.betno[item.BetNo][_item].addClass("red");
                    }
                    if (_item == "Odds") {
                        _this.betno[item.BetNo].BetNo.addClass("flag-oddschange");
                        n++;
                    }
                }
            });
        });
        if (n && this.status) {
            this.dialog_odds.addClass('hide');
            this.d.addClass("oddschange").delay(5000).queue(function () {
                _this.d.removeClass("oddschange").dequeue();
                $(".flag-oddschange", _this.d).removeClass("flag-oddschange");
            });
        }
    };

    Monitor.prototype.updateTotalCountData = function (data) {
        loadModule({
            html: this.tpl_totalcountdata,
            bd: this.bd_totalcountdata,
            jsondata: data,
            param: this.param
        });
    };

    Monitor.prototype.doRefreshPage = function (param) {
        var _this = this;
        var params = $.extend(this.param, param || {});
        G.get({
            url: "/Monitor/GetPageInit",
            data: $.extend({}, params, {
                handicapId: this.handicap.val(),
                statMoney: $('[name=statMoney]', this.form).val()
            }),
            success: function (x) {
                x = G.format.monitor(x, _this.param, G.marketTypeId[_this.param.Link]);
                _this.doUpdatePeriodInfo(x);
                _this.doUpdateDoubleDragonData(x);
                _this.doUpdatePackageHandicapInfo(x);
                _this.doUpdateCompanyList(x);
                _this.render(x);
            }
        });
    };

    Monitor.prototype.doUpdateDoubleDragonData = function (data) {
        if (this.tpl_missdata) {
            loadModule({
                html: this.tpl_missdata,
                jsondata: data,
                bd: this.bd_missdata
            });
        }
        if (this.tpl_doubledragondata) {
            loadModule({
                html: this.tpl_doubledragondata,
                bd: this.bd_doubledragondata,
                jsondata: data,
                param: this.param
            });
        }
        if (this.tpl_fantandata) {
            loadModule({
                html: this.tpl_fantandata,
                bd: this.bd_fantandata,
                jsondata: data,
                param: this.param
            });
        }
    };

    Monitor.prototype.doUpdatePackageHandicapInfo = function (data) {
        if (this.tpl_package_handicap_info) {
            var handicapId = this.handicap.val();
            loadModule({
                html: this.tpl_package_handicap_info,
                bd: this.bd_package_handicap_info,
                jsondata: data,
                param: this.param
            });
            this.handicap = $('[name=handicapId]', this.form);
            if (this.handicap.find('option').filter(function () { return this.value === handicapId; }).length) {
                this.handicap.val(handicapId);
            }
        }
    };

    Monitor.prototype.doUpdateCompanyList = function (data) {
        if (this.tpl_company_list) {
            loadModule({
                html: this.tpl_company_list,
                bd: this.bd_company_list,
                jsondata: data,
                param: this.param
            });
        }
    };

    Monitor.prototype.setStatus = function (Status) {
        if (this.status == Status) { return; }
        this.dialog_odds.addClass('hide');
        this.status = Status;
        this.d[Status ? 'removeClass' : 'addClass']("handicap-closed");
    };

    Monitor.prototype.doViewDetail = function (t) {
        var tr = t.parentNode.parentNode, data = {
            betNo: tr.id || tr.getAttribute("_id"),
            action: "monitor.detail",
            subCompanyId: this.subCompanyId,
            pageSize: 20

        };
        $.dialog({
            title: "注单列表",
            width: "1200px",
            module: "monitor",
            html: "detail",
            json: "detail",
            param: data
        });
    };

    Monitor.prototype.doSellBet = function (t) {
        if (!this.status || !this.is_allow_sell) { return; }
        var tr = t.parentNode.parentNode, data = {
            betNo: tr.id || tr.getAttribute("_id"),
            handicapId: this.handicap.val(),
            periodNo: this.PeriodId,
            handicapIds: this.json.Data.HandicapIds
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

    Monitor.prototype.doCompanySellBet = function (t) {
        if (!this.status || !this.is_allow_sell) { return; }
        var tr = t.parentNode.parentNode, data = {
            betNo: tr.id || tr.getAttribute("_id"),
            handicapId: this.handicap.val(),
            subCompanyId: this.subCompanyId
        };
        $.dialog({
            title: "后台补货",
            module: "monitor",
            html: "companysellbet",
            json: "companysellbet",
            param: data
        });
    };

    Monitor.prototype.doQuickChangeOdds = function (t) {
        if (!this.status || t.tagName == "SPAN") { return; }
        var _this = this,
            $this = $(t),
            data = {
                betno: t.parentNode.getAttribute("betno"),
                odds: t.innerHTML,
                subCompanyId: this.subCompanyId
            };
        loadModule({
            html: this.tpl_dialog_odds,
            param: data,
            bd: this.doOpenDialogOdds($this),
            renderSuccess: function () {
                if (_this.dialog_odds) {
                    _this.dialog_odds.find("[name=afterOdds]").select();
                }
            }
        });
    };

    Monitor.prototype.doOpenDialogOdds = function (t) {
        var left = t.offset().left, top = t.offset().top - 65, distance = $(window).width() - left;
        if (distance < 200) {
            this.dialog_odds.removeClass("hide").css({ left: left - 180, top: top });
        } else {
            this.dialog_odds.removeClass("hide").css({ left: left, top: top });
        }
        return this.dialog_odds;
    };

    // 中间商补货设定only
    Monitor.prototype.doSave = function (form) {
        var data = $(form).serialize();
        form.btn_submit_holdsell.disabled = true;
        G.post({
            url: '/SettingSell/UpdateOneSettingSell',
            data: data,
            success: function (x) {
                if (x.Status == 1) {
                    $.alert('补货设定保存成功!<br/><p class="red">' + x.Data + '</p>');
                }
                else {
                    $.alert('补货设定保存失败!' + x.Data);
                }
            },
            complete: function () {
                form.btn_submit_holdsell.disabled = false;
            }
        });
    };

    Monitor.prototype.destroy = function () {
        if (this.timer) {
            clearInterval(this.timer);
        }
    };
    return Monitor;
});
