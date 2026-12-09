define([], function () {

    function AccountBasic(d) {
        this.d = $(d);
        this.id = d.id;
        this.Data = d.json.Data;
        this.member_id = d.json.Param.memberid;
        this.member_level = d.json.Param.MemberLevel;
        this.type = d.json.Param.type;
        this._Param = d.json.Param;
    }

    AccountBasic.prototype.init = function () {
        var _this = this;
        this.detect_formvalue = false;
        this.form = $("form", this.d);
        this.form.validate({
            rules: {
                password: "required",
                password_again: {
                    equalTo: "#LoginPwd"
                }
            },
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        doc.bind("reload." + this.id, function () {
            G.util.reload();
        });

        this.d.on("click", ".fn-IsAllowAutoReduceOdds-alert", function () {
            var msg = "<p>1. 可以在非营业时间(4-8)强制关闭自动降赔功能</p>" +
                "<p>2. 如果要在营业时间关闭此功能，需要一级代理所有游戏自动跳水设置都停用</p>";
            $.alert(msg, { maxWidth: 700 });
        });

        if (_this.member_level > 1) {

            if (this.type !== "add") {
                this.d.on("click", ".btn_recycle_balance", function () {
                    G.util.emit("recycle_balance", { MemberId: $(this).data("memberid"), BalanceGroup: $(this).data("balancegroup"), BalanceGroupName: $(this).data("balancegroupname") });
                });
            }

            //(n級代理)补货 onchange
            this.d.on("change", "input[name=IsAllowSell]", function () {
                var value = $(this).val();

                if (value == "1") {
                    $(".labelIsAllowSellDetail").show();
                } else {
                    $(".labelIsAllowSellDetail").hide();
                }
            });

            if (_this.member_level === "2") {
                //資金模式切換
                this.d.on("change", "input[name=MoneyType]", function () {
                    $(".tr-credit", _this.d).toggle(this.value == 1);
                    $(".tr-money", _this.d).toggle(this.value == 2);
                });
            } else {
                if (_this.member_level === "11" && (this.Data.MemberLevel === 0 || this.Data.MemberLevel === 1)) {
                    goto_accountlist();
                }

                this.HoldRate = $(".HoldRate", this.d);

                this.MaxTotalHoldRate = [];

                for (var i = 0; i < this.Data.BalanceGroupSetting.length; i++) {
                    if (this.Data.BalanceGroupSetting[i].BalanceGroup != 7) {
                        this.MaxTotalHoldRate.push(this.type == "add" ? parseInt(this.Data.BalanceGroupSetting[i].TotalHoldRate, 10) :
                            parseInt(this.Data.BalanceGroupSetting[i].MaxTotalHoldRate, 10));
                    }
                }

                if (this.Data.CompetitionSetting) {
                    for (var i = 0; i < this.Data.CompetitionSetting.length; i++) {
                        this.MaxTotalHoldRate.push(this.type == "add" ? parseInt(this.Data.CompetitionSetting[i].TotalHoldRate, 10) :
                            parseInt(this.Data.CompetitionSetting[i].MaxTotalHoldRate, 10));
                    }
                }

                //本级及下级占成权限总和 onchange
                this.d.on("change", ".TotalHoldRate", function () {
                    var value = parseInt($(this).val() || 0, 10);
                    var max = parseInt($(this).attr("max"));

                    if (value > max) {
                        $(this).val(max);
                        return false;
                    }

                    var index = $(this).attr("index");

                    var limit = _this.MaxTotalHoldRate[index] - value;

                    var balanceGroup = $(this).attr("BalanceGroup");
                    var competitionId = $(this).attr("CompetitionId");

                    if (competitionId) {
                        $(".ParentHoldRate").each(function () {
                            if ($(this).attr("CompetitionId") == competitionId) {
                                $(this).selectExpand({
                                    end: limit
                                }).attr("max", limit).attr("end", limit);

                                if (parseInt($(this).val()) > limit) {
                                    $(this).val(limit);
                                }
                            }
                        });

                        $(".InterceptHoldRate").each(function () {
                            if ($(this).attr("CompetitionId") == competitionId) {
                                $(this).selectExpand({
                                    end: value
                                }).attr("max", value).attr("end", value);

                                if (parseInt($(this).val()) > limit) {
                                    $(this).val(limit);
                                }
                            }
                        });

                        $("#ParentHoldRateQuick_" + balanceGroup).selectExpand({
                            end: limit
                        }).attr("max", limit).attr("end", limit);

                        if (parseInt($("#ParentHoldRateQuick_" + balanceGroup).val()) > limit) {
                            $("#ParentHoldRateQuick_" + balanceGroup).val(limit);
                        }

                        $("#InterceptHoldRateQuick_" + balanceGroup).selectExpand({
                            end: value
                        }).attr("max", value).attr("end", value);

                        if (parseInt($("#InterceptHoldRateQuick_" + balanceGroup).val()) > limit) {
                            $("#InterceptHoldRateQuick_" + balanceGroup).val(limit);
                        }
                    } else {

                        $(".HoldRate").each(function () {
                            if ($(this).attr("BalanceGroup") == balanceGroup) {
                                $(this).selectExpand({
                                    end: limit
                                }).attr("max", limit).attr("end", limit);

                                if (parseInt($(this).val()) > limit) {
                                    $(this).val(limit);
                                }
                            }
                        });

                        $("#ParentHoldRateQuick_" + balanceGroup).selectExpand({
                            end: limit
                        }).attr("max", limit).attr("end", limit);

                        if (parseInt($("#ParentHoldRateQuick_" + balanceGroup).val()) > limit) {
                            $("#ParentHoldRateQuick_" + balanceGroup).val(limit);
                        }

                        $(".InterceptHoldRate").each(function () {
                            if ($(this).attr("BalanceGroup") == balanceGroup) {
                                $(this).selectExpand({
                                    end: value
                                }).attr("max", value).attr("end", value);

                                if (parseInt($(this).val()) > limit) {
                                    $(this).val(limit);
                                }
                            }
                        });

                        $("#InterceptHoldRateQuick_" + balanceGroup).selectExpand({
                            end: value
                        }).attr("max", value).attr("end", value);

                        if (parseInt($("#InterceptHoldRateQuick_" + balanceGroup).val()) > limit) {
                            $("#InterceptHoldRateQuick_" + balanceGroup).val(limit);
                        }
                    }
                });

                //(n級代理)占成 onchange
                this.d.on("change", ".ParentHoldRateQuick", function () {
                    var value = parseInt($(this).val() || 0, 10);
                    var balanceGroup = $(this).attr("BalanceGroup");
                    var index = $(this).attr("index");
                    var max = parseInt($(this).attr("max"));

                    if (value > max) {
                        $(this).val(max);
                        return false;
                    }

                    $(".HoldRate").each(function () {
                        if ($(this).attr("BalanceGroup") == balanceGroup) {
                            //同步各游戏占成值
                            $(this).val(value);
                        }
                    });

                    $(".ParentHoldRate").each(function () {
                        if ($(this).attr("BalanceGroup") == balanceGroup) {
                            //同步各游戏占成值
                            $(this).val(value);
                        }
                    });

                    var limit = _this.MaxTotalHoldRate[index] - value;

                    if (balanceGroup == 7) {
                        $("input[id^=TotalHoldRate_Com_]").each(function () {
                            $(this).selectExpand({
                                end: limit
                            }).attr("max", limit).attr("end", limit);

                            if (parseInt($(this).val()) > limit) {
                                $(this).val(limit);
                            }
                        });
                    } else {
                        $("#TotalHoldRate_" + balanceGroup).selectExpand({
                            end: limit
                        }).attr("max", limit).attr("end", limit);

                        if (parseInt($("#TotalHoldRate_" + balanceGroup).val()) > limit) {
                            $("#TotalHoldRate_" + balanceGroup).val(limit);
                        }
                    }

                });

                //各游戏(n級代理)占成 onchange
                this.d.on("change", ".HoldRate", function () {
                    var value = 0;
                    var balanceGroup = $(this).attr("BalanceGroup");
                    var index = 0;
                    var max = parseInt($(this).attr("max"));

                    $(".TotalHoldRate").each(function () {
                        if ($(this).attr("BalanceGroup") == balanceGroup) {
                            index = $(this).attr("index");
                        }
                    });

                    $(".HoldRate").each(function (i, d) {
                        var thisValue = $(d).val();

                        if (value < thisValue) {
                            value = thisValue;
                        }
                    });

                    if (value > max) {
                        $(this).val(max);
                        return false;
                    }

                    var limit = _this.MaxTotalHoldRate[index] - value;

                    $("#TotalHoldRate_" + balanceGroup).selectExpand({
                        end: limit
                    }).attr("max", limit).attr("end", limit);

                    if (parseInt($("#TotalHoldRate_" + balanceGroup).val()) > limit) {
                        $("#TotalHoldRate_" + balanceGroup).val(limit);
                    }
                });

                //各竞赛(n級代理)占成 onchange
                this.d.on("change", ".ParentHoldRate", function () {
                    var value = 0;
                    var balanceGroup = $(this).attr("BalanceGroup");
                    var competitionId = $(this).attr("CompetitionId");
                    var index = 0;
                    var max = parseInt($(this).attr("max"));

                    $(".TotalHoldRate").each(function () {
                        if ($(this).attr("BalanceGroup") == balanceGroup) {
                            index = $(this).attr("index");
                        }
                    });

                    $(".ParentHoldRate").each(function (i, d) {
                        var thisValue = $(d).val();

                        if (value < thisValue) {
                            value = thisValue;
                        }
                    });

                    if (value > max) {
                        $(this).val(max);
                        return false;
                    }

                    var limit = _this.MaxTotalHoldRate[index] - value;

                    $("#TotalHoldRate_Com_" + competitionId).selectExpand({
                        end: limit
                    }).attr("max", limit).attr("end", limit);

                    if (parseInt($("#TotalHoldRate_Com_" + competitionId).val()) > limit) {
                        $("#TotalHoldRate_Com_" + competitionId).val(limit);
                    }
                });

                //(n級代理)拦截占成 onchange
                this.d.on("change", ".InterceptHoldRateQuick", function () {
                    var balanceGroup = $(this).attr("BalanceGroup");
                    var value = $(this).val();
                    var max = parseInt($(this).attr("max"));

                    if (value > max) {
                        $(this).val(max);
                        return false;
                    }

                    $(".InterceptHoldRate").each(function () {
                        if ($(this).attr("BalanceGroup") == balanceGroup) {
                            //同步各游戏拦截占成值
                            $(this).val(value);
                        }
                    });
                });

                //(n級代理)拦截占成 onchange
                this.d.on("change", ".InterceptHoldRate", function () {
                    var value = $(this).val();
                    var max = parseInt($(this).attr("max"));

                    if (value > max) {
                        $(this).val(max);
                        return false;
                    }
                });

                //攔截占成 全選checkbox
                this.d.on("change", "input[name=IsInterceptHoldQuick]", function () {
                    var balanceGroup = $(this).attr("BalanceGroup");
                    var status = $(this).prop("checked") ? true : false;

                    $(".IsInterceptHold").each(function () {
                        if ($(this).attr("BalanceGroup") == balanceGroup) {
                            $(this).prop("checked", status);
                        }
                    });
                });

                $("[name=IsInterceptHoldQuick]").prop("checked", true);

                $(".IsInterceptHold").each(function () {
                    if (!$(this).prop("checked")) {
                        $("#IsInterceptHoldQuick_" + $(this).attr("BalanceGroup")).prop("checked", false);
                    }
                });
            }
        } else if (_this.member_level == 1) {

            this.d.on("change", "input[name=OddsType]", function () {
                if (this.value == 1) {
                    $("#trIsCanUpdateOddsSetting").hide();
                } else {
                    $("#trIsCanUpdateOddsSetting").show();
                }
            });

            this.d.on("change", "#CompanyMinHoldRate", function () {
                var value = parseInt($(this).val() || 0, 10);
                var max = parseInt($(this).attr("max"));

                if (value > max) {
                    $(this).val(max);
                    return false;
                }

                var limit = 100 - value;

                $(".FixateHoldRate").each(function () {
                    var competitionId = $(this).attr("CompetitionId");

                    if (competitionId) {

                        var maxLimit = parseInt($(this).attr("maxlimit"));

                        if (limit > maxLimit) {
                            limit = maxLimit;
                        }

                        $(this).selectExpand({
                            end: limit
                        }).attr("max", limit).attr("end", limit);

                        if (parseInt($(this).val()) > limit) {
                            $(this).val(limit);
                        }
                    }
                });
            });

            this.d.on("change", ".FixateHoldRate, .CompanyHoldRate", function () {
                var value = parseInt($(this).val() || 0, 10);
                var max = parseInt($(this).attr("max"));

                if (value > max) {
                    $(this).val(max);
                    return false;
                }

                var limit = 100 - value;

                var name = this.name == "FixateHoldRate" ? "CompanyHoldRate" : "FixateHoldRate";
                var competitionId = $(this).attr("CompetitionId");

                if (competitionId) {
                    if (this.name == "FixateHoldRate") {
                        $("#CompanyMinHoldRate").selectExpand({
                            end: limit
                        }).attr("max", limit).attr("end", limit);

                        if (parseInt($("#CompanyMinHoldRate").val()) > limit) {
                            $("#CompanyMinHoldRate").val(limit);
                        }
                    } else {
                        $("#CompanyMinHoldRate").selectExpand({
                            start: value
                        }).attr("min", value).attr("start", value);

                        if (parseInt($("#CompanyMinHoldRate").val()) < value) {
                            $("#CompanyMinHoldRate").val(value);
                        }
                    }

                    if (name === "FixateHoldRate") {
                        var maxLimit = parseInt($("#" + name + "_Com_" + competitionId).attr("maxlimit"));

                        if (limit > maxLimit) {
                            limit = maxLimit;
                        }
                    }

                    $("#" + name + "_Com_" + competitionId).selectExpand({
                        end: limit
                    }).attr("max", limit).attr("end", limit);

                    if (parseInt($("#" + name + "_Com_" + competitionId).val()) > limit) {
                        $("#" + name + "_Com_" + competitionId).val(limit);
                    }
                }
                else {
                    var balanceGroup = $(this).attr("BalanceGroup");

                    if (balanceGroup) {
                        if (name === "FixateHoldRate") {
                            var maxLimit = parseInt($("#" + name + "_" + balanceGroup).attr("maxlimit"));

                            if (limit > maxLimit) {
                                limit = maxLimit;
                            }
                        }

                        $("#" + name + "_" + balanceGroup).selectExpand({
                            end: limit
                        }).attr("max", limit).attr("end", limit);

                        if (parseInt($("#" + name + "_" + balanceGroup).val()) > limit) {
                            $("#" + name + "_" + balanceGroup).val(limit);
                        }
                    }
                }
            });
        }

        //占成相關欄位 綁定comboBox
        $(".selectExpand").selectExpand();

        //额度设置 綁定國字位數tooltip
        //$(".showChineseDigits").on("keyup focus", function () {
        //    var val = G.util.chineseDigits($(this).val());
        //    index_tips = $.tips(val || '请输入额度', this, { tips: 1 });
        //    $(this).parent().find(".printChineseDigits").html(val);
        //}).blur(function () {
        //    $.close(index_tips);
        //});

        //確認頁面上的值是否異動過 (改回原值也算異動)
        $("input").on("change paste keyup", function () {
            _this.detect_formvalue = true;
        });

        $("input[name = 'Amount']").keyup(function (e) {
            if (e.target.value.length > 1) {
                e.target.value = _this.check_input(e);
            }
            _this.show_chinese_digits(e);
        });

        $("input[name = 'MaxLostMoney']").keyup(function (e) {

            if (e.target.value.length > 1) {
                e.target.value = _this.check_input(e);
            }
            _this.show_chinese_digits(e);
        });

        $("input[name = 'PreAddMaxLose']").keyup(function (e) {
            if (e.target.value.length > 1) {
                e.target.value = _this.check_input(e);
            }
            _this.show_chinese_digits(e);
        });

        $("input[name = 'NextDayAmount']").keyup(function (e) {
            if (e.target.value.length > 1) {
                e.target.value = _this.check_input(e);
            }
            _this.show_chinese_digits(e);
        });

        //退水設定導頁
        this.d.on("click", ".fn-go-returnwater", function () {
            if (_this.detect_formvalue) {
                $.confirm("是否储存已修改数据？", function () {
                    if ($(_this.form).valid()) {
                        _this.do_save(_this.form, "go-returnwater");
                    }
                });
            } else {
                _this.goto_returnwater();
            }
        });

        //保存
        this.d.on("click", ".fn-submit", function () {
            if ($(this.form).valid()) {
                var status = $(this).attr("status");
                _this.do_save(_this.form, status);
            }
        });

        this.d.on("click", ".fn-account-history-back", function () {
            goto_accountlist();
        });

        // 當輸入密碼，將再次輸入密碼改為必填
        $("input[name='LoginPwd']").bind('input porpertychange', function () {
            if ($(this).val().length > 0) {
                $("input[name='AgainLoginPwd']").attr("required", '');
            } else {
                $("input[name='AgainLoginPwd']").removeAttr("required");
            }
        });
    };

    //额度设置 綁定國字位數tooltip
    AccountBasic.prototype.show_chinese_digits = function (t) {

        $(".showChineseDigits").on("keyup focus", function (t) {
            //   
            var val = G.util.chineseDigits($(this).val());

            index_tips = $.tips(val || '请输入额度', this, { tips: 1 });

            $(this).parent().find(".printChineseDigits").html(val);


        }).blur(function () {
            $.close(index_tips);
        });
    };

    AccountBasic.prototype.check_input = function (t) {
        var reg = /^[1-9][0-9]+$/gi //定义正整数正则
        var taegetName = t.currentTarget.name;
        var length = t.target.value.length;

        //如果是 最大亏损初始值 || 预加亏损值
        if (taegetName == 'MaxLostMoney' || taegetName == 'PreAddMaxLose') {

            var replaceEmpty = t.target.value.replace('-', '');

            if (t.target.value.indexOf('-') !== -1 && t.target.value[1] == 0) {
                return t.target.value.substr(1, length);
            }

            if (replaceEmpty.length > 1 && !reg.test(replaceEmpty)) {
                return t.target.value.substr(1, length);
            }
            else {
                return t.target.value;
            }

        } else {
            if (length > 1 && !reg.test(t.target.value)) {
                //$.alert("输入数字且首位不能为0");
                return t.target.value.substr(1, length);
            }
            else {
                return t.target.value;
            }
        }
    };

    AccountBasic.prototype.goto_returnwater = function () {
        var _Param = this._Param;
        G.util.setHash("#!account.account_returnwater?memberid=" + _Param.memberid + "&MemberLevel=" + _Param.MemberLevel + "&parent_level=" + _Param.parent_level);
    };

    AccountBasic.prototype.do_save = function (form, status) {
        $(".fn-submit").prop("disabled", true);
        var _this = this;
        var req = {};

        var data = $.unparam($(form).serialize());

        var hasError = false;

        // 前端校验
        if (data.MemberLevel === "1") {
            if (this.type === "add") {
                if (!data.OddsType) {
                    ValdiateError("水位设置模式尚未设置");
                    return false;
                }

                if (parseInt(data.OddsType) !== 0 && parseInt(data.OddsType) !== 1) {
                    ValdiateError("水位设置模式错误");
                    return false;
                }
            }

            var checkItems = ['FixateHoldRate', 'BackendHoldRate', 'BackendCrossHoldRate', 'CompanyHoldRate'];
            var checkItemNames = ['固定占成', '后台占成', '跨盘占成', '公司最低占成'];

            for (var i = 0; i < checkItems.length; i++) {
                $("[name=" + checkItems[i] + "]", this.d).each(function (j) {

                    let title = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (j + 1) + ")").text());
                    let value = $(this).val();

                    if (value === "") {
                        hasError = true;
                        ValdiateError(checkItemNames[i] + "尚未设置(" + title + ")");
                        return false;
                    }

                    if (parseFloat(value) < 0 || parseFloat(value) > 100) {
                        hasError = true;
                        ValdiateError(checkItemNames[i] + "设置错误(" + title + ")");
                        return false;
                    }
                });

                if (hasError) {
                    break;
                }
            }

            if (hasError) {
                return false;
            }

            $("[name=FixateHoldRate]", this.d).each(function (i) {

                let title = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (i + 1) + ")").text());
                let fixateHoldRate = $(this).val();
                let companyHoldRate = $("[name=CompanyHoldRate]:eq(" + i + ")", this.d).val();

                if (parseFloat(fixateHoldRate) + parseFloat(companyHoldRate) > 100) {
                    hasError = true;
                    ValdiateError("固定占成和公司最低占成加总超过100 (" + title + ")");
                    return false;
                }
            });

            if (hasError) {
                return false;
            }

            if (!data.IsAllowOuterSell) {
                ValdiateError("是否允许公司外调补货尚未设置");
                return false;
            }

            if (!data.IsAllowBackendReport) {
                ValdiateError("是否允许查看总控报表汇总尚未设置");
                return false;
            }

            if (!data.IsAllowBackendReportDetail) {
                ValdiateError("是否允许查看总控报表明细尚未设置");
                return false;
            }
        } else {

            if (data.ParentIsMultipleBet === "1" && !data.IsMultipleBet) {
                ValdiateError("倍数投注尚未设置");
                return false;
            }

            if (data.MemberLevel !== "11") {
                $("[name=TotalHoldRate]", this.d).each(function (i) {

                    let title = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (i + 1) + ")").text());
                    let totalHoldRate = $(this).val();

                    if (totalHoldRate === "") {
                        hasError = true;
                        ValdiateError("本级及下级占成权限总和尚未设置 (" + title + ")");
                        return false;
                    }

                    if (parseFloat(totalHoldRate) < 0 || parseFloat(totalHoldRate) > 100) {
                        hasError = true;
                        ValdiateError("本级及下级占成权限总和设置错误 (" + title + ")");
                        return false;
                    }
                });

                if (hasError) {
                    return false;
                }

                if (data.ParentIsAllowSell === "1" && !data.IsAllowSell) {
                    ValdiateError("上级是否允许补货尚未设置");
                    return false;
                }

                if (data.IsParentAllowOddsGap) {

                    if (!data.IsAllowOddsGap) {
                        ValdiateError("允许赚取赔率差尚未设置");
                        return false;
                    }
                }
            }

            if (data.MemberLevel === "2") {
                if (this.type === "add") {
                    if (!data.MoneyType) {
                        ValdiateError("资金模式尚未设置");
                        return false;
                    }

                    if (data.MoneyType !== "1" &&
                        data.MoneyType !== "2") {
                        ValdiateError("资金模式设置错误");
                        return false;
                    }
                }

                if (data.MoneyType === "2") {
                    if (!data.IsOverLevelSaveDraw) {
                        ValdiateError("是否可跨层级存取现金尚未设置");
                        return false;
                    }
                }

                if (!data.IsViewSummaryReport) {
                    ValdiateError("查看后台报表汇总尚未设置");
                    return false;
                }

                if (!data.IsViewDetailReport) {
                    ValdiateError("查看后台报表明细尚未设置");
                    return false;
                }

                if (data.IsViewSummaryReport === "0" &&
                    data.IsViewDetailReport === "1") {
                    ValdiateError("若允许查看后台报表明细，也需允许查看后台报表汇总");
                    return false;
                }

                if (!data.IsCompanyHoldLeft) {
                    ValdiateError("剩余占成尚未设置");
                    return false;
                }
                if (data.IsCompanyHoldLeft !== "0" &&
                    data.IsCompanyHoldLeft !== "1") {
                    ValdiateError("剩余占成设置错误");
                    return false;
                }

                if (!data.IsInterceptHold) {
                    ValdiateError("拦截占成尚未设置");
                    return false;
                }

                if (data.IsCompanyHoldLeft === "0" &&
                    data.IsInterceptHold === "1") {
                    ValdiateError("剩余占成归一级代理，则不能启用拦截占成");
                    return false;
                }

                if (data.IsEnableLv1AdjustOdds === "1") {

                    if (!data.IsAllowAdjustOdds) {
                        ValdiateError("是否允许调控赔率尚未设置");
                        return false;
                    }

                    if (!data.IsAllowAutoReduceOdds) {
                        ValdiateError("是否允许自动降赔尚未设置");
                        return false;
                    }

                    if (data.IsAllowAutoReduceOdds === "1" &&
                        data.IsAllowAdjustOdds !== "1") {
                        ValdiateError("若要允许公司自动降赔，也需允许公司调控赔率");
                        return false;
                    }
                }

                // 被控公司才有[是否开放货量比报表]设置
                if (data.IsTradingBackendCompany === "1" &&
                    !data.IsAllowHoldMoneyDiscountReport) {
                    ValdiateError("是否开放货量比报表尚未设置");
                    return false;
                }

            } else {
                $("[name=ParentHoldRateQuick]", this.d).each(function (i) {

                    let title = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (i + 1) + ")").text());
                    let parentHoldRateQuick = $(this).val();

                    if (parentHoldRateQuick === "") {
                        hasError = true;
                        ValdiateError("上级占成尚未设置 (" + title + ")");
                        return false;
                    }

                    if (parseFloat(parentHoldRateQuick) < 0 || parseFloat(parentHoldRateQuick) > 100) {
                        hasError = true;
                        ValdiateError("上级占成设置错误 (" + title + ")");
                        return false;
                    }
                });

                if (hasError) {
                    return false;
                }

                if (data.MemberLevel === "3") {
                    if (data.ParentIsInterceptHold === "1") {

                        $("[name=InterceptHoldRateQuick]", this.d).each(function (i) {

                            let title = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (i + 1) + ")").text());
                            let interceptHoldRateQuick = $(this).val();

                            if (interceptHoldRateQuick === "") {
                                hasError = true;
                                ValdiateError("拦截占成尚未设置 (" + title + ")");
                                return false;
                            }

                            if (parseFloat(interceptHoldRateQuick) < 0 || parseFloat(interceptHoldRateQuick) > 100) {
                                hasError = true;
                                ValdiateError("拦截占成设置错误 (" + title + ")");
                                return false;
                            }
                        });

                        if (hasError) {
                            return false;
                        }
                    }
                }

                if (data.MemberLevel === "11" &&
                    data.MoneyType == 1 &&
                    !$("#credit").hasClass("hide")) {
                    $("[name=Amount]", this.d).each(function (i) {
                        if (parseFloat(this.value) < parseFloat($("#NextDayAmount" + i).val())) {
                            hasError = true;
                            let title = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (i + 1) + ")").text());
                            ValdiateError("不可设置大于信用额度之数值 (" + title + ")");
                            return false;
                        }
                    });

                    if (hasError) {
                        return false;
                    }
                }
            }
        }

        if (this.type == "add") {
            req.Info = callSecret(encodeURIComponent(data.Account) + "," + encodeURIComponent(data.LoginPwd));
            req.ParentId = data.ParentId;
        } else {
            req.MemberId = data.MemberId;
            if (data.LoginPwd !== "") {
                req.Info = callSecret(encodeURIComponent(data.MemberId) + "," + encodeURIComponent(data.LoginPwd));
            }
        }

        req.MemberLevel = data.MemberLevel;
        req.Nickname = data.Nickname;
        req.AccountMemo = data.AccountMemo;

        if (data.MemberLevel === "1") {
            if (this.type === "add") {
                req.OddsType = data.OddsType;
            }

            req.IsAllowOuterSell = data.IsAllowOuterSell === "1";

            req.IsAllowBackendReport = data.IsAllowBackendReport === "1";

            req.IsAllowBackendReportDetail = data.IsAllowBackendReportDetail === "1";

            req.CompanyMinHoldRate = data.CompanyMinHoldRate;

            req.BalanceGroupSetting = [];
            req.CompetitionSetting = [];

            $("[name=FixateHoldRate]", this.d).each(function (i) {

                let fixateHoldRate = $(this).val();
                let backendHoldRate = $("[name=BackendHoldRate]:eq(" + i + ")", this.d).val();
                let backendCrossHoldRate = $("[name=BackendCrossHoldRate]:eq(" + i + ")", this.d).val();
                let companyHoldRate = $("[name=CompanyHoldRate]:eq(" + i + ")", this.d).val();

                let balanceGroup = $(this).attr("BalanceGroup");
                if (balanceGroup) {

                    let isCanUpdateOddsSetting = $("input[name='IsCanUpdateOddsSetting_" + balanceGroup + "']:checked", this.d).val() === "1";

                    var obj = {
                        BalanceGroup: balanceGroup,
                        FixateHoldRate: fixateHoldRate,
                        BackendHoldRate: backendHoldRate,
                        BackendCrossHoldRate: backendCrossHoldRate,
                        CompanyHoldRate: companyHoldRate,
                        IsCanUpdateOddsSetting: isCanUpdateOddsSetting
                    };

                    req.BalanceGroupSetting.push(obj);
                } else {
                    let competitionId = $(this).attr("CompetitionId");
                    if (competitionId) {

                        let isCanUpdateOddsSetting = $("input[name='IsCanUpdateOddsSetting_Com_" + competitionId + "']:checked", this.d).val() === "1";

                        var obj = {
                            CompetitionId: competitionId,
                            FixateHoldRate: fixateHoldRate,
                            BackendHoldRate: backendHoldRate,
                            BackendCrossHoldRate: backendCrossHoldRate,
                            CompanyHoldRate: companyHoldRate,
                            IsCanUpdateOddsSetting: isCanUpdateOddsSetting
                        };

                        req.CompetitionSetting.push(obj);
                    }
                }
            });

            var waterModeArr = [];
            $("[name^=WaterModeGameId_]", this.d).each(function (i) {
                waterModeArr.push({
                    GameId: $(this).val(),
                    WaterMode: $("[name=" + $(this).attr("name").replace("WaterModeGameId_", "WaterMode_") + "]:checked").val()
                });
            });

            req.GameSetting = waterModeArr;
        } else {
            if (data.MemberLevel === "2") {
                if (this.type === "add") {
                    req.MoneyType = data.MoneyType;
                }

                if (data.MoneyType == 2) {
                    req.IsOverLevelSaveDraw = data.IsOverLevelSaveDraw;
                }
            }

            req.BalanceGroupSetting = [];
            req.CompetitionSetting = [];

            $(".BalanceGroups", this.d).each(function (i) {
                let balanceGroup = $(this).attr("BalanceGroup");

                var obj = {
                    BalanceGroup: balanceGroup
                };

                req.BalanceGroupSetting.push(obj);
            });

            $(".Competitions", this.d).each(function (i) {
                let competitionId = $(this).attr("CompetitionId");

                var obj = {
                    CompetitionId: competitionId
                };

                req.CompetitionSetting.push(obj);
            });

            if (data.MemberLevel !== "11") {

                //本级及下级占成权限总和(中间层才有)
                $("[name=TotalHoldRate]", this.d).each(function (i) {

                    let balanceGroup = $(this).attr("BalanceGroup");
                    let competitionId = $(this).attr("CompetitionId");
                    let totalHoldRate = $(this).val();

                    if (competitionId) {
                        const res = req.CompetitionSetting.filter(function (x) {
                            return x.CompetitionId === competitionId
                        })[0];

                        if (res) {
                            res.TotalHoldRate = totalHoldRate;
                        }
                    } else {
                        const res = req.BalanceGroupSetting.filter(function (x) {
                            return x.BalanceGroup === balanceGroup
                        })[0];

                        if (res) {
                            res.TotalHoldRate = totalHoldRate;
                        }
                    }

                });

                if (data.IsParentAllowOddsGap) {
                    req.IsAllowOddsGap = data.IsAllowOddsGap === "1"; //是否允许赚取赔率差(中间层才有)
                }
            }

            $(".ParentHoldRate", this.d).each(function (i) {

                let competitionId = $(this).attr("CompetitionId");
                if (competitionId) {

                    const res = req.CompetitionSetting.filter(function (x) {
                        return x.CompetitionId === competitionId
                    })[0];

                    if (res) {
                        res.ParentHoldRate = $(this).val();
                    }
                }

            });

            $(".IsInterceptHold", this.d).each(function (i) {

                let competitionId = $(this).attr("CompetitionId");
                if (competitionId) {

                    const res = req.CompetitionSetting.filter(function (x) {
                        return x.CompetitionId === competitionId
                    })[0];

                    if (res) {
                        res.IsInterceptHold = $(this).prop("checked");
                    }
                }

            });

            $(".InterceptHoldRate", this.d).each(function (i) {

                let competitionId = $(this).attr("CompetitionId");
                if (competitionId) {

                    const res = req.CompetitionSetting.filter(function (x) {
                        return x.CompetitionId === competitionId
                    })[0];

                    if (res) {
                        res.InterceptHoldRate = $(this).val();
                    }
                }

            });

            if (data.MemberLevel === "2") { //一級代理階層

                req.IsAllowSell = data.IsAllowSell === "1"; //是否允许补货(中间层才有)

                if (req.IsAllowSell) {
                    req.IsAllowSellDetail = data.IsAllowSellDetail === "1"; //是否允许补货明细(中间层才有)
                }

                req.IsViewSummaryReport = data.IsViewSummaryReport === "1"; //是否允许查看后台报表汇总(一级代理才有)

                req.IsViewDetailReport = data.IsViewDetailReport === "1"; //是否允许查看后台报表明细(一级代理才有)

                req.IsCompanyHoldLeft = data.IsCompanyHoldLeft === "1"; //是否剩余占成归总控(一级代理才有)

                req.IsInterceptHold = data.IsInterceptHold === "1"; //是否允许拦截占成(一级代理才有)

                if (data.IsAllowAdjustOdds) {
                    req.IsAllowAdjustOdds = data.IsAllowAdjustOdds === "1"; //是否允许调控赔率(一级代理才有)
                }

                if (data.IsAllowAutoReduceOdds) {
                    req.IsAllowAutoReduceOdds = data.IsAllowAutoReduceOdds === "1"; //是否允许自动降赔(一级代理才有)
                }

                if (data.IsTradingBackendCompany === "1") {
                    req.IsAllowHoldMoneyDiscountReport = data.IsAllowHoldMoneyDiscountReport === "1"; //是否开放货量比报表(被控公司的一级代理才有)
                }

                var waterModeArr = [];
                $("[name^=WaterModeGameId_]", this.d).each(function (i) {
                    waterModeArr.push({
                        GameId: $(this).val(),
                        WaterMode: $("[name=" + $(this).attr("name").replace("WaterModeGameId_", "WaterMode_") + "]:checked").val()
                    });
                });

                req.GameSetting = waterModeArr;
            } else {

                //上级占成数(Lv1没有)-只用于快捷设置
                $("[name=ParentHoldRateQuick]", this.d).each(function (i) {
                    req.BalanceGroupSetting[i].ParentHoldRateQuick = $(this).val();
                });

                if (this.type === "add" && (data.MemberLevel === "3" || data.MemberLevel === "11")) {
                    var waterModeArr = [];
                    $("[name^=WaterModeGameId_]", this.d).each(function (i) {
                        waterModeArr.push({
                            GameId: $(this).val(),
                            WaterMode: $("[name=" + $(this).attr("name").replace("WaterModeGameId_", "WaterMode_") + "]:checked").val()
                        });
                    });

                    req.GameSetting = waterModeArr;
                }

                if (data.MemberLevel !== "11") {

                    if (data.MemberLevel === "3") {

                        //拦截占成(Lv2才有)-只用于快捷设置
                        $("[name=InterceptHoldRateQuick]", this.d).each(function (i) {
                            req.BalanceGroupSetting[i].InterceptHoldRateQuick = $(this).val();
                        });

                        if (data.IsInterceptHoldQuick) {
                            req.IsInterceptHoldQuick = data.IsInterceptHoldQuick === "1"; //是否允许拦截占成(Lv2才有)-只用于快捷设置
                        } else {
                            req.IsInterceptHoldQuick = false;
                        }
                    }

                    if (data.IsAllowSell) {
                        req.IsAllowSell = data.IsAllowSell === "1";  //是否允许补货(中间层才有)
                    }

                    if (req.IsAllowSell) {
                        req.IsAllowSellDetail = data.IsAllowSellDetail === "1"; //是否允许补货明细(中间层才有)
                    }

                    req.IsParentHoldSell = data.IsParentHoldSell === "1"; //补货是否占成(中间层才有)
                }

                req.HoldSetting = []; //各游戏占成

                this.HoldRate.each(function () {

                    var gameid = parseInt(this.getAttribute("gameid"));

                    var obj = {
                        GameId: gameid,
                        HoldRate: this.value,
                        InterceptHoldRate: $(".InterceptHoldRate[gameid=" + gameid + "]").val(),
                        IsInterceptHold: $(".IsInterceptHold[gameid=" + gameid + "]").prop("checked")
                    };

                    req.HoldSetting.push(obj);
                });
            }

            if (data.IsMultipleBet) {
                req.IsMultipleBet = data.IsMultipleBet === "1";
            }

            if (!$("#credit").hasClass("hide")) {
                $("[name=Amount]", this.d).each(function (i) {
                    req.BalanceGroupSetting[i].MaxLostMoney = $("#MaxLostMoney" + i).val();
                    req.BalanceGroupSetting[i].PreAddMaxLose = $("#PreAddMaxLose" + i).val();
                    req.BalanceGroupSetting[i].ProfitLimitRate = $("#ProfitLimitRate" + i).val();

                    if (data.MoneyType == 1) {
                        req.BalanceGroupSetting[i].Amount = this.value;

                        if (data.MemberLevel === "11") {
                            req.BalanceGroupSetting[i].IsNextDayAmountEnabled = $("#IsNextDayAmountEnabled" + i).prop("checked");
                            req.BalanceGroupSetting[i].NextDayAmount = $("#NextDayAmount" + i).val();
                        }
                    }
                });
            }
        }

        function _save(safe_password) {
            G.post({
                url: _this.type == "add" ? "/Member/CreateMember" : "/Member/UpdateMemberSetting",
                data: { Data: JSON.stringify(req), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else if (x.Status == 1) {
                        $.alert("保存成功", function (index) {
                            $.close(index);
                            if (status == "go-returnwater") {
                                _this.goto_returnwater();
                            } else if (_this.member_level !== "1" && status == "add") {
                                G.util.setHash("#!account.account_returnwater?memberid=" + x.Data + "&MemberLevel=" + _this.member_level + "&parent_level=" + _this._Param.parent_level);
                            } else {
                                goto_accountlist();
                            }
                        });
                    }
                },
                complete: function () {
                    $(".fn-submit").prop("disabled", false);
                }
            });
        }
        if (Global.UseSafePassword) {
            $(".fn-submit").prop("disabled", false);
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    return AccountBasic;

});
