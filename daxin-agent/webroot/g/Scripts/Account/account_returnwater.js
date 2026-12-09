define([], function () {

    function AccountReturnWater(d) {
        this.d = $(d);
        this.Data = d.json.Data;
        this.dom = {};
        this.member_id = d.json.Param.memberid;
        this.EarnWaterHandicap = JSON.parse(JSON.stringify(d.json.Data.EarnWaterHandicap));
    }

    AccountReturnWater.prototype.init = function () {
        var _this = this;
        this.parentEarnWater_changed = (function () {
            var obj = {};
            $.each(_this.Data.EarnWaterHandicap, function (i, d) {
                if (d.BalanceGroup) {
                    obj["BalanceGroup_" + d.BalanceGroup] = false;
                }
                else if (d.CompetitionId) {
                    obj["CompetitionId_" + d.CompetitionId] = false;
                }
            })
            return obj;
        })();
        this.detect_formvalue = false;
        this.sync = false;
        this.dom.tbody = $("#tbody");

        this.form1 = $("#form1", this.d);
        this.form1.validate({
            submitHandler: function (form1) {
                _this.do_save_form3(form3);
            }
        });

        this.form2 = $("#form2", this.d);
        this.form2.validate({
            submitHandler: function (form2) {
                _this.do_save_form2(form2);
            }
        });

        this.form3 = $("#form3", this.d);
        this.form3.validate({
            submitHandler: function (form3) {
                _this.do_save_form3(form3);
            }
        });

        //切換第三方退水設定
        this.d.on("click", ".fn-change-third-party", function () {
            $(this).addClass("active").siblings().removeClass("active");

            var third_party_url = $(this).attr("third-party-url");
            third_party_url = third_party_url ? third_party_url + "/#/account?token=" + Global.TOKEN + "&memberid=" + _this.Data.MemberId + "&companyid=" + _this.Data.CompanyId : "";

            $("#account_returnwater_content")[third_party_url ? "addClass" : "removeClass"]("hide");
            $('#ifr_account_third_party').remove();

            if (third_party_url) {
                loadModule({
                    html: $("#tpl_third_party").html(),
                    bd: $("#third_party_content"),
                    param: { third_party_url: third_party_url }
                });
            }

            $("#third_party_content")[!third_party_url ? "addClass" : "removeClass"]("hide");
        });
        $('.fn-change-third-party[gameid="' + Global.GameId + '"]').click();

        //開啟盤口設定 (popup)
        this.d.on('click', '.fn-handicap-popup', function () {
            $(this).parent().find('.handicap-bd').removeClass('hide');
            $('.handicap-mask').removeClass('hide');
        });

        //關閉盤口設定 (popup)
        this.d.on('click', '.handicap-mask', function () {
            var HandicapIds = $('[name^=HandicapIds_]:visible');
            var length = $(HandicapIds).filter(':checked').length;
            if (length < 1) {
                $.alert('至少选择一个盘口');
            } else {
                $('.handicap-bd , .handicap-mask').addClass('hide');
            }
        });

        //設定盤口
        this.d.on("change", ":checkbox[name^=HandicapIds_],:radio[name^=HandicapIds_]", function () {
            var balancegroup = $(this).closest("tr").attr("data-balancegroup");
            if (balancegroup) {
                _this.toggle_handicap(this, balancegroup);
                _this.show_handicap(this, balancegroup);
            }
            else {
                var competitionId = $(this).closest("tr").attr("data-competitionid");
                if (competitionId) {
                    _this.toggle_competition_handicap(this, competitionId);
                    _this.show_competition_handicap(this, competitionId);
                }
            }
        });

        //大項快速設置游戏全選
        this.d.on('click', '.fn-check-allgame', function () {
            var status = $(this).prop('checked');
            var balanceGroup = $(this).attr('data-balancegroup');
            $('.SyncLimitWaterGameIds[data-balancegroup=' + balanceGroup + ']').prop('checked', status);
        });

        //大項快速設置切換額度組
        this.d.on('change', '#selectQuickBalanceGroup', function () {
            $('div[id^="divQuick_"]').hide();
            $('div[id="divQuick_' + $(this).val() + '"]').show();
        });

        if ($('#selectQuickBalanceGroup option').length == 1) {
            $('#selectQuickBalanceGroup').hide();
        } else {
            $('#selectQuickBalanceGroup').change();
        }

        this.d.on('click', '.QuickSubmit', function () {
            var balanceGroup = $(this).attr('data-balancegroup');
            $('#SubmitBalanceGroup').val(balanceGroup);
            $('#form2').submit();
        });

        //退水游戏全選
        this.d.on('click', '#fn-check-allgame-returnwater', function () {
            var status = $(this).prop('checked');
            $('[name="SyncGameIds"]').prop('checked', status);
        });

        //切換游戏
        this.d.on('focus', '.fn-changeGame', function () {
            _this.preGameName = $(this).find(":selected").text();
            _this.preGameId = $(this).val();
        });

        //切換竞赛
        this.d.on('focus', '.fn-changeCompetition', function () {
            _this.preCompetitionName = $(this).find(":selected").text();
            _this.preCompetitionId = $(this).val();
        });

        this.d.on('change', '.fn-changeGame', function () {
            if (_this.detect_formvalue) {
                $.confirm('本次有调整' + _this.preGameName + '退水设定，是否保存？', { closeBtn: false }, function () {
                    if ($(_this.form3).valid()) {
                        _this.do_save_form3(_this.form3, 'change-game');
                    }
                }, function () {
                    _this.changeGame();
                });
            } else {
                _this.changeGame();
            }
        });

        this.d.on('change', '.fn-changeCompetition', function () {
            if (_this.detect_formvalue) {
                $.confirm('本次有调整' + _this.preCompetitionName + '退水设定，是否保存？', { closeBtn: false }, function () {
                    if ($(_this.form3).valid()) {
                        _this.do_save_form3(_this.form3, 'change-game');
                    }
                }, function () {
                    _this.changeGame();
                });
            } else {
                _this.changeGame();
            }
        });

        //退水設定 下方水位連動
        $(".fn-ParentEarnWater").change(function () {
            var balancegroup = $(this).closest("tr").attr("data-balancegroup");
            if (balancegroup) {
                _this.set_return_water(this.value, balancegroup);
                _this.parentEarnWater_changed["BalanceGroup_" + balancegroup] = true;
            } else {
                var competitionId = $(this).closest("tr").attr("data-competitionid");
                if (competitionId) {
                    _this.set_competition_return_water(this.value, competitionId);
                    _this.parentEarnWater_changed["CompetitionId_" + competitionId] = true;
                }
            }
        });

        this.d.on('click', '.fn-account-history-back', function () {
            goto_accountlist();
        });

        //確認各游戏退水的值是否異動過 (改回原值也算異動)
        this.d.on("change paste keyup", ".fn-change-value input", function () {
            _this.detect_formvalue = true;
        });

        //(六合彩) 同步： 上级各盘口退水、上级单注最高、上级单项最高
        this.d.on("click", ".fn-mark-six-reset-water", function () {
            var sync_type = $(this).attr("sync-type");
            var target = sync_type == 1 ? "returnwaterrate" : sync_type == 2 ? "OneBetMax" : sync_type == 3 ? "OneItemMax" : "";
            var elements = $(".reset-" + target);
            $.each(elements, function () {
                var value = $(this).attr("max");
                $(this).val(value);
            });
        });

        if ($(".SyncLimitWaterGameIds").length === 0) {
            $("#fn-check-allgame").hide();
        }

        this.d.on("click", ".fn-ico-switch", function () {
            _this.switchImage(this);
        });

        this.dom.return_water = $('#form3').find('tbody select')
        $('#form3').on("change", "tbody select", function () {
            _this.renderSelectChange(this);
        });

        $("select", this.dom.tbody).each(function () {
            var markettypeid = $(this).attr('markettypeid');
            // 4401:四定位 2001:二字现  3001:三字现 4001:四字现
            if (markettypeid == 4401 || markettypeid == 2001 || markettypeid == 3001 || markettypeid == 4001) {
                _this.findGroup(this);
            } else {
                _this.renderSelect(this);
            }
        });

        this.dom.one_limit = $('#form3').find('#sevenstar-limit-group :input[type=text]')
        $('#form3').on("change", "#sevenstar-limit-group :input[type=text]", function () {
            var markettypeid = $(this).attr('markettypeid');
            //1501:口XXXX  2401:口口XX   2501:口XXX口  3401:口口口X  4401:四定位 2001:二字现  3001:三字现 4001:四字现
            if (markettypeid == 1501 || markettypeid == 2401 || markettypeid == 2501 || markettypeid == 3401 || markettypeid == 4401) {
                _this.findOneLimit(this);
            }
        });
        this.dom.syncs = $('#form3').find('#sync')
        $("#form3").on("change", "#sync", function () {
            _this.sync = this.checked;
            if (_this.sync) {
                _this.findGroup(_this.dom.return_water[0]);
            }
        });

    };

    AccountReturnWater.prototype.renderSelectChange = function (e) {
        var markettypeid = $(e).attr('markettypeid');
        var _this = this;
        //1501:口XXXX  2401:口口XX   2501:口XXX口  3401:口口口X  4401:四定位 2001:二字现  3001:三字现 4001:四字现
        if (markettypeid == 1501 || markettypeid == 2401 || markettypeid == 2501 || markettypeid == 3401 || markettypeid == 4401 || markettypeid == 2001 || markettypeid == 3001 || markettypeid == 4001) {
            _this.findGroup(e);
        } else {
            _this.renderSelect(e);
        }
    };

    AccountReturnWater.prototype.renderSelect = function (t) {
        var value = parseFloat(t.value, 10) * 1000,
            limit = t.getAttribute("odds_max_limit"),
            diff = t.getAttribute("return_water_diff"),
            sum = parseFloat(t.getAttribute("return_water_sum"), 10) * 1000;
        var addSum = value.add(sum);
        $(t).parent().next().html(limit.subtract(addSum.multiply(diff)));
    };

    AccountReturnWater.prototype.findOneLimit = function (t) {
        var _this = this, cls = t.className, val = t.value;
        _this.dom.one_limit.each(function () {
            if (this.className == cls) {
                this.value = val;
            }
        });
    };

    AccountReturnWater.prototype.findGroup = function (t) {
        var _this = this, cls = t.className, val = t.value;
        _this.dom.return_water.each(function () {
            if (_this.sync && cls == "s_yid") {
                _this.changeOdds(this, val);
            } else if (_this.sync && cls == "s_erd") {
                _this.changeOdds(this, val);
            } else {
                if (this.className == cls) {
                    _this.changeOdds(this, val);
                }
            }
        });
    };

    AccountReturnWater.prototype.changeOdds = function (t, value) {
        if (G.util.hasOption(t, value)) {
            t.value = value;
            var value = parseFloat(t.value, 10) * 1000;
            var odds_max_limit = $.map(t.getAttribute("odds_max_limit").split("/"), function (val) {
                return val;
            });
            var return_water_sum = parseFloat(t.getAttribute("return_water_sum"), 10) * 1000;
            var return_water_diff = $.map(t.getAttribute("return_water_diff").split("/"), function (val) {
                return val;
            });
            var odds = [];
            var addSum = value.add(return_water_sum);
            $.each(return_water_diff, function (i, j) {
                odds.push(odds_max_limit[i].subtract(addSum.multiply(j)));
            });
            $(t.parentNode).next().html(odds.join("/"));
        }
    };

    //大項快速設置、各游戏退水 盘口隐藏显示
    AccountReturnWater.prototype.toggle_handicap = function (t, balancegroup) {
        if (t.type === "checkbox") {
            var action = t.checked ? "removeClass" : "addClass";
            $("[id^=QuickWater_" + balancegroup + "_" + t.value + "][data-balancegroup='" + balancegroup + "']")[action]("hide");
            $("[id^=Water_" + t.value + "][data-balancegroup='" + balancegroup + "']")[action]("hide");
        } else {
            $("[id^=QuickWater_][data-balancegroup='" + balancegroup + "']").addClass("hide");
            $("[id^=Water_][data-balancegroup='" + balancegroup + "']").addClass("hide");
            $("[id^=QuickWater_" + balancegroup + "_" + t.value + "][data-balancegroup='" + balancegroup + "'],[id^=Water_" + t.value + "][data-balancegroup='" + balancegroup + "']").removeClass("hide");
        }
    };

    AccountReturnWater.prototype.toggle_competition_handicap = function (t, competitionId) {
        if (t.type === "checkbox") {
            var action = t.checked ? "removeClass" : "addClass";
            $("[id^=Water_" + t.value + "][data-competitionid='" + competitionId + "']")[action]("hide");
        } else {
            $("[id^=Water_][data-competitionid='" + competitionId + "']").addClass("hide");
            $("[id^=Water_" + t.value + "][data-competitionid='" + competitionId + "']").removeClass("hide");
        }
    };

    //1.更新外層顯示所選盤口 2.更新EarnWaterHandicap(用於切換下方遊戲時，渲染所選盤口)
    AccountReturnWater.prototype.show_handicap = function (t, balancegroup) {
        var checked_handicap = "";
        var items = $("tr[data-balancegroup=" + balancegroup + "] [name=HandicapIds_" + balancegroup + "]:checked");
        var tempHandicapIds = [];

        $(items).each(function (i, d) {
            checked_handicap += G.dict.handicap_name[d.value] + " ";
            tempHandicapIds.push(d.value * 1);
        });

        $('.handicap_detail', $(t).closest("tr")).html(checked_handicap);

        $.each(this.EarnWaterHandicap, function (i, d) {
            if (d.BalanceGroup == balancegroup * 1) {
                d.HandicapIds = tempHandicapIds;
                return false;
            }
        });
    };

    //1.更新外層顯示所選盤口 2.更新EarnWaterHandicap(用於切換下方遊戲時，渲染所選盤口)
    AccountReturnWater.prototype.show_competition_handicap = function (t, competitionId) {
        var checked_handicap = "";
        var items = $("tr[data-competitionid=" + competitionId + "] [name=HandicapIds_Competition_" + competitionId + "]:checked");
        var tempHandicapIds = [];

        $(items).each(function (i, d) {
            checked_handicap += G.dict.handicap_name[d.value] + " ";
            tempHandicapIds.push(d.value * 1);
        });

        $('.handicap_detail', $(t).closest("tr")).html(checked_handicap);

        $.each(this.EarnWaterHandicap, function (i, d) {
            if (d.CompetitionId == competitionId * 1) {
                d.HandicapIds = tempHandicapIds;
                return false;
            }
        });
    };

    //賺取退水公式
    AccountReturnWater.prototype.set_return_water = function (val, balancegroup) {
        var returnwaterrate = $("[id^=Water_][data-balancegroup=" + balancegroup + "] .returnwaterrate", this.d);
        if (returnwaterrate.length != 0) {
            if (val === '0') {
                returnwaterrate.each(function () {
                    this.value = this.getAttribute("max");
                });
            } else if (val === '1') {
                returnwaterrate.val(0);
            } else {
                returnwaterrate.each(function () {
                    this.value = (this.getAttribute("max") * 1).sub(val * 1);
                    this.value = this.value < 0 ? 0 : this.value;
                });
            }
        }
    };

    //賺取退水公式
    AccountReturnWater.prototype.set_competition_return_water = function (val, competitionId) {
        var returnwaterrate = $("[id^=Water_][data-competitionid=" + competitionId + "] .returnwaterrate", this.d);
        if (returnwaterrate.length != 0) {
            if (val === '0') {
                returnwaterrate.each(function () {
                    this.value = this.getAttribute("max");
                });
            } else if (val === '1') {
                returnwaterrate.val(0);
            } else {
                returnwaterrate.each(function () {
                    this.value = (this.getAttribute("max") * 1).sub(val * 1);
                    this.value = this.value < 0 ? 0 : this.value;
                });
            }
        }
    };

    AccountReturnWater.prototype.changeGame = function () {
        var _this = this;
        var MemberId = $('[name="MemberId"]', _this.d).val(),
            GameId = $('[name="GameId"]', _this.d).val(),
            CompetitionId = 0;

        if (GameId === "2600") {
            CompetitionId = $('[name="CompetitionId"]', _this.d).val();
            $('[name="CompetitionId"]', _this.d).show();
        } else {
            $('[name="CompetitionId"]', _this.d).hide();
        }

        loadModule({
            html: $("#tpl_limitwater").html(),
            json: "/Member/GetLimitWaterSetting",
            bd: $("#bd_limitwater"),
            param: { MemberId: MemberId, GameId: GameId, CompetitionId },
            jsonSuccess: function (x) {
                x.Data.HandicapIds = [];
                x.Data.MarketTypeSubFlag = false;

                //判斷玩法是否有子名稱
                $.each(x.Data.LimitWaterSetting, function (i, d) {
                    if (d.MarketTypeSubName != "") {
                        x.Data.MarketTypeSubFlag = true;
                        return false;
                    }
                });

                x.Data.EarnWaterHandicap = _this.EarnWaterHandicap;

                //六合彩系列顯示 (同步： 上级各盘口退水、上级单注最高、上级单项最高)
                $(".fn-mark-six-reset-water[sync-type=1]").addClass("btn");
                $(".fn-mark-six-reset-water[sync-type=1]").attr("disabled", null);

                if (x.Data.IsCanNotModifyWater) {
                    $(".fn-mark-six-reset-water[sync-type=1]").removeClass("btn");
                    $(".fn-mark-six-reset-water[sync-type=1]").attr("disabled", "disabled");
                }

                //x.Data.quicklimit_name = G.dict.quicklimit_name;
                x.Data.MarketTypeSubFlag = false;

                // TODO 尚未完成
                /* x.Data.MemberLevel = Param.MemberLevel;
                 x.Data.one_bet_or_one_item_close = 0;
                 x.Data.limit_big_shareholder_modify_return_water = 0;
                 x.Data.shareholder_lower_return_water_limit = 0;*/

                $.each(x.Data.LimitWaterSetting, function (i, d) {
                    if (d.MarketTypeSubName !== "") {
                        x.Data.MarketTypeSubFlag = true;
                        return false;
                    }
                });

                $.each(x.Data.SevenStarLimitWaterSetting, function (a, b) {
                    b.WelfareRateArray = [];
                    if (b.WelfareRateMax > 0.1) {
                        b.WelfareRateMax = 0.1;
                    }

                    while (b.WelfareRateMin <= b.WelfareRateMax) {
                        b.WelfareRateArray.push(b.WelfareRateMax);
                        b.WelfareRateMax = (b.WelfareRateMax * 1000 - 1) / 1000;
                    }
                });

                return x;
            }, renderSuccess: function (x) {
                _this.detect_formvalue = false;
                _this.dom.return_water = $('#form3').find('tbody select');
                _this.sync = false;
                _this.dom.one_limit = $('#form3').find('#sevenstar-limit-group :input[type=text]');
                if (x.Data.BalanceGroup) {
                    if (_this.parentEarnWater_changed["BalanceGroup_" + x.Data.BalanceGroup]) {
                        $(".EarnWaterHandicapRow[data-balancegroup=" + x.Data.BalanceGroup + "] .fn-ParentEarnWater").change();
                    }
                }
                else if (x.Data.CompetitionId) {
                    if (_this.parentEarnWater_changed["CompetitionId_" + x.Data.CompetitionId]) {
                        $(".EarnWaterHandicapRow[data-competitionid=" + x.Data.CompetitionId + "] .fn-ParentEarnWater").change();
                    }
                }
            }
        });
    };

    AccountReturnWater.prototype.reset_parentEarnWater_changed = function () {
        var _this = this;
        $.each(_this.parentEarnWater_changed, function (i, d) {
            d = false;
        });
    };

    AccountReturnWater.prototype.do_save_form1 = function () {
        var data = {};

        data.MemberId = $("[name=MemberId]", $("#form1")).val();

        data.EarnWaterHandicap = [];

        $('.EarnWaterHandicapRow', this.d).each(function (i, d) {
            var row_data = {};

            row_data.BalanceGroup = $(d).data('balancegroup');
            row_data.CompetitionId = $(d).data('competitionid');
            row_data.ParentEarnWater = $(d).find('[name="ParentEarnWater"]').val();

            row_data.HandicapIds = [];

            if (row_data.CompetitionId) {
                $(d).find('[name=HandicapIds_' + row_data.BalanceGroup + '_Competition_' + row_data.CompetitionId + ']:checked').each(function () {
                    var id = $(this).val();
                    row_data.HandicapIds.push(id);
                });
            } else {
                $(d).find('[name=HandicapIds_' + row_data.BalanceGroup + ']:checked').each(function () {
                    var id = $(this).val();
                    row_data.HandicapIds.push(id);
                });
            }

            data.EarnWaterHandicap.push(row_data);
        });

        return data;
    };

    AccountReturnWater.prototype.do_save_form2 = function (form) {
        var _this = this, data;
        var submit_btn = $('.QuickSubmit', form);
        submit_btn.prop('disable', true);

        var balanceGroup = $('#SubmitBalanceGroup').val();

        var form2_data = {};
        form2_data.ApplyBalanceGroup = balanceGroup;

        //同步游戏
        form2_data.SyncLimitWaterGameIds = [];
        $('.SyncLimitWaterGameIds[data-balancegroup=' + balanceGroup + ']:checked').each(function () {
            form2_data.SyncLimitWaterGameIds.push($(this).val());
        });

        if (form2_data.SyncLimitWaterGameIds.length == 0) {
            $.alert('请选择需同步的游戏');
            submit_btn.prop('disable', false);
            return;
        }

        //大項快速設置 單注 、 退水
        form2_data.QuickLimitWaterSetting = [];
        $('.QuickLimitRow[data-balancegroup="' + balanceGroup + '"]', this.d).each(function (i, d) {
            var row_data = {};
            row_data.TypeId = $(d).data('typeid');
            row_data.OneBetMin = $(d).find('[name="QuickOneBetMin"]').val();
            row_data.OneBetMax = $(d).find('[name="QuickOneBetMax"]').val();
            row_data.OneItemMax = $(d).find('[name="QuickOneItemMax"]').val();

            row_data.WaterSetting = [];
            var water_setting = $(d).find('[name="QuickWaterRate"]:visible');
            $.each(water_setting, function () {
                var HandicapId = $(this).data('handicapid'),
                    WaterRate = $(this).val();
                row_data.WaterSetting.push({ HandicapId: HandicapId, WaterRate: WaterRate });
            });
            form2_data.QuickLimitWaterSetting.push(row_data);
        });

        var form1_data = this.do_save_form1();

        data = $.extend(form1_data, form2_data);

        function _save(safe_password) {
            G.post({
                url: "/Member/ApplyQuickMemberLimitWater/",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else if (x.Status == 1) {
                        $.alert("保存成功");
                        if ($.inArray($('.fn-changeGame').val(), form2_data.SyncLimitWaterGameIds) != -1) {
                            _this.reset_parentEarnWater_changed();
                            _this.detect_formvalue = false;
                            $('.fn-changeGame').change();
                        }
                    }
                },
                complete: function () {
                    submit_btn.prop('disable', false);
                }
            });
        }
        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    AccountReturnWater.prototype.do_save_form3 = function (form, status) {
        var _this = this, data;
        var submit_btn = $("input[type=submit]", form);
        submit_btn.prop('disable', true);

        var form1_data = this.do_save_form1();

        var form3_data = {};

        //同步游戏
        form3_data.SyncLimitWaterGameIds = [];
        $('[name="SyncGameIds"]:checked').each(function () {
            form3_data.SyncLimitWaterGameIds.push($(this).val());
        });

        if ($("#sevenstar-limit-group").attr("id") != undefined) {
            var arr = [];

            $("input[id^=OneBetMax_]", this.d).each(function () {
                var index = parseInt(this.getAttribute("index"));

                var tr = this.parentNode.parentNode;

                var waterSettings = [];

                $("input[id^=WaterRate_" + index + "_]:visible", this.d).each(function () {
                    var waterSetting = {
                        HandicapId: this.getAttribute("handicapid"),
                        WaterRate: this.value
                    };

                    waterSettings.push(waterSetting);
                });

                var obj = {
                    MarketTypeId: tr.id,
                    OneBetMax: this.value,
                    OneItemMax: $("#OneItemMax_" + index).val(),
                    ParentWelfareRate: $("#ParentWelfareRate_" + index).val(),
                    WaterSetting: waterSettings
                };

                arr.push(obj);
            });

            form3_data.SevenStarLimitWaterSetting = arr;
        } else {
            //单注最低 单注最高 单项最高
            form3_data.LimitWaterSetting = [];
            $(".limit", this.d).each(function () {
                var index = parseInt(this.getAttribute("index"));

                if (!form3_data.LimitWaterSetting[index]) {
                    form3_data.LimitWaterSetting[index] = {
                        MarketTypeId: $(this).data('markettypeid')
                    };
                }

                form3_data.LimitWaterSetting[index][this.name] = this.value;
            });

            //各個盤口退水
            $(".returnwaterrate:visible", this.d).each(function () {
                var index = parseInt(this.getAttribute("index"));

                if (!form3_data.LimitWaterSetting[index].WaterSetting) {
                    form3_data.LimitWaterSetting[index].WaterSetting = [];
                }

                var obj = {
                    HandicapId: this.getAttribute("handicapid"),
                    MarketTypeId: this.getAttribute("markettypeid"),
                    WaterRate: this.value
                };

                form3_data.LimitWaterSetting[index].WaterSetting.push(obj);
            });
        }

        //status = game-change
        if (status) {
            form3_data.GameId = _this.preGameId;
            form3_data.CompetitionId = _this.preCompetitionId;
        } else {
            form3_data.GameId = $('.fn-changeGame').val();
            form3_data.CompetitionId = $('.fn-changeCompetition').val();
        }

        form3_data.IsDefaultSource = $('input:checkbox:checked[name="IsDefaultSource"]').val() ? true : false;

        data = $.extend(form1_data, form3_data);

        function _save(safe_password) {
            G.post({
                url: "/Member/UpdateMemberLimitWater",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else if (x.Status == 1) {
                        _this.reset_parentEarnWater_changed();

                        if (status == 'change-game') {
                            $.alert('保存成功', function (index) {
                                $.close(index);
                                _this.changeGame();
                            });

                        } else {
                            if (_this.detect_formvalue) {
                                $.confirm($(".fn-changeGame option:selected").text() + "退水保存成功，是否继续修改其他游戏？", function (index) {
                                    $.close(index);
                                }, function (index) {
                                    $.close(index);
                                    goto_accountlist();
                                });
                            } else {
                                $.alert('保存成功', function (index) {
                                    $.close(index);
                                    goto_accountlist();
                                });
                            }

                        }
                        _this.detect_formvalue = false;
                    }
                },
                complete: function () {
                    submit_btn.prop('disable', false);
                }
            });
        }

        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    AccountReturnWater.prototype.toggleThirdPartyContent = function (e) {

    }
    return AccountReturnWater;
});
