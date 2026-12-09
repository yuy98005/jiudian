define("Account/account", [], function() {
    function t(t) {
        this.d = $(t), this.id = t.id, this.json = t.json, this.param = t.json.Param
    }
    return t.prototype.init = function() {
        var i = this;
        this.SetAccountHistoryUrl(), this.d.on("click", ".fn-accountBack", function() {
            --parent.Global.AccountHistoryUrl.length, G.util.setHash(parent.Global.AccountHistoryUrl[parent.Global.AccountHistoryUrl.length - 1])
        }), this.d.on("click", ".fn-reset-history", function() {
            parent.Global.AccountHistoryUrl.length = 0
        }), this.d.on("click", ".fn-add-member", function() {
            var t = JSON.parse(this.getAttribute("param"));
            t.is_select ? G.util.emit("add_member", t) : G.util.setHash("#!account.account_basic?" + $.param(t))
        }), this.d.on("click", ".fn-status-popup", function() {
            $(".status-bd").addClass("hide"), $(this).next(".status-bd").removeClass("hide")
        }), this.d.on("click", ".status-bd-close", function() {
            $(this).closest(".status-bd").addClass("hide")
        }), this.d.on("click", ".switch", function() {
            i.d.toggleClass("opened"), Global.AccountListSwitchOpen = !Global.AccountListSwitchOpen
        }), this.d.on("click", ".btn_reset_binding_ip", function() {
            G.util.emit("reset_binding_ip", {
                MemberId: $(this).data("memberid"),
                LevelName: $(this).data("levelname"),
                Account: $(this).data("account")
            })
        }), this.d.on("click", ".btn_reset_binding_otp", function() {
            G.util.emit("reset_binding_otp", {
                MemberId: $(this).data("memberid"),
                LevelName: $(this).data("levelname"),
                Account: $(this).data("account")
            })
        }), this.d.on("click", "input[name=ChangeJointOdds]", function() {
            var e = this;
            $(e).prop("checked") ? $.confirm("勾选后，总控调整赔率时公司会连动调整", function(t) {
                G.util.emit("change_joint_odds", {
                    MemberId: $(e).data("memberid"),
                    Enabled: $(e).prop("checked")
                }), $.close(t)
            }, function() {
                $(e).attr("checked", null)
            }) : G.util.emit("change_joint_odds", {
                MemberId: $(e).data("memberid"),
                Enabled: $(e).prop("checked")
            })
        }), this.d.on("click", ".fn-odds-gap-setting", function() {
            G.util.emit("odds-gap-setting", $(this).data())
        }), this.d.on("click", ".fn-actual-hold-rate", function() {
            G.util.emit("actual-hold-rate", $(this).data())
        }), this.d.on("click", ".fn-hold-money-discount", function() {
            G.util.emit("hold-money-discount", $(this).data())
        }), this.d.on("click", ".fn-game-amount", function() {
            var t = JSON.parse(JSON.stringify(i.json));
            t.Param.MemberListIndex = $(this).data("index"), $.dialog({
                title: "彩种额度",
                html: $("#tpl_game_amount").html(),
                param: t
            })
        }), this.d.on("click", ".btn_edit_member", function() {
            G.util.emit("edit_member", $(this).data())
        }), this.d.on("click", ".btn_isdisabled_member", function() {
            G.util.emit("isdisabled_member", {
                MemberId: $(this).data("memberid"),
                State: $(this).data("state"),
                GameId: Global.GameId
            })
        }), this.d.on("click", ".btn_ispaused_member", function() {
            G.util.emit("ispaused_member", {
                MemberId: $(this).data("memberid"),
                State: $(this).data("state"),
                GameId: Global.GameId
            })
        }), this.d.on("click", ".btn_islocked_member", function() {
            G.util.emit("islocked_member", {
                MemberId: $(this).data("memberid"),
                State: $(this).data("state"),
                GameId: Global.GameId
            })
        }), this.d.on("click", ".fn-savedraw", function() {
            G.util.emit("savedraw", this.name)
        }), this.d.on("click", ".fn-memberlogin", function() {
            G.util.emit("log_memberlogin", $(this).data())
        }), this.d.on("click", ".fn-membermanage", function() {
            G.util.emit("log_membermanage", $(this).data())
        }), this.d.on("click", ".fn-iscustomaccount", function() {
            G.util.emit("iscustomaccount", $(this).data())
        }), this.d.on("click", ".fn-iscandelete", function() {
            G.util.emit("iscandelete", $(this).data())
        }), this.d.on("click", ".fn-submembers", function() {
            G.util.emit("submembers", $(this).data("memberid"))
        }), this.d.on("click", ".fn-holdsetting", function() {
            var t = $(this).attr("index"),
                e = i.json.Data.MemberList[t].HoldSetting,
                t = $(this).attr("parent_level");
            $.dialog({
                title: "游戏占成",
                html: "/Htmls/Account/list-holdsetting.html",
                param: {
                    HoldSetting: e,
                    parent_level: t
                }
            })
        }), this.d.on("click", ".fn-reset-safecode", function() {
            G.util.emit("reset-safecode", $(this).data())
        }), this.form = $("form", this.d).on("change", "select", function() {
            i.do_search()
        }), this.form.validate({
            submitHandler: function(t) {
                i.do_search(t)
            }
        }), $("#paging").pagination({
            data: {
                pageIndex: this.json.Data.SearchModel.PageIndex,
                recordCount: this.json.Data.SearchModel.RecordCount,
                pageSize: this.json.Data.SearchModel.PageSize
            },
            done: function(t, e) {
                i.get_pagedata(t, e)
            }
        }), doc.bind("add_member.account." + this.id, function() {}), doc.bind("reload." + this.id, function() {
            G.util.reload()
        }), this.get_lower_member_count(), Global.AccountListSwitchOpen && i.d.toggleClass("opened"), G.account_list_url_param = $.param(this.json.Param), null != $(".listop").html() && $(".listop").html().indexOf(" |") < 0 && $(".listop").each(function() {
            var e = $(this).find("a");
            e.each(function(t) {
                t !== e.length - 1 && $(this).after(" |")
            })
        })
    }, t.prototype.SetAccountHistoryUrl = function() {
        var t = G.util.getHash(),
            e = parent.Global.AccountHistoryUrl.indexOf(t); - 1 < e ? parent.Global.AccountHistoryUrl.length = e + 1 : parent.Global.AccountHistoryUrl.push(t), 1 < parent.Global.AccountHistoryUrl.length && $(".fn-accountBack").removeClass("hide")
    }, t.prototype.get_lower_member_count = function() {
        G.get({
            url: "/Member/GetLowerMemberCount",
            data: {
                MoneyType: this.json.Param.moneytype
            },
            success: function(e) {
                $("#member_level .more").each(function(t, i) {
                    this.innerHTML = 0;
                    var n = this.getAttribute("level");
                    $.each(e.Data.MemberCountList, function(t, e) {
                        if (e.Level == n) return i.innerHTML = e.MemberCount, !1
                    })
                }), $("#online_member_count").html(e.Data.OnlineMemberCount), $("#online_proxy_count").html(e.Data.OnlineMiddlemanCount), $("#max_online_member_count").html(e.Data.OnlineMaxMemberCount), $("#max_online_proxy_count").html(e.Data.OnlineMaxMiddlemanCount)
            }
        })
    }, t.prototype.do_search = function(t) {
        this.form[0].pageindex.value = 1, G.util.setHash("#!account.list?" + this.form.serialize().replace(/\+/g, " "))
    }, t.prototype.get_pagedata = function(t, e) {
        this.form[0].pageindex.value = t, this.form[0].pagesize.value = e, G.util.setHash("#!account.list?" + this.form.serialize().replace(/\+/g, " "))
    }, t
});
define("Account/account_basic", [], function() {
    function t(t) {
        this.d = $(t), this.id = t.id, this.Data = t.json.Data, this.member_id = t.json.Param.memberid, this.member_level = t.json.Param.MemberLevel, this.type = t.json.Param.type, this._Param = t.json.Param
    }
    return t.prototype.init = function() {
        var r = this;
        if (this.detect_formvalue = !1, this.form = $("form", this.d), this.form.validate({
                rules: {
                    password: "required",
                    password_again: {
                        equalTo: "#LoginPwd"
                    }
                },
                submitHandler: function(t) {
                    r.do_save(t)
                }
            }), doc.bind("reload." + this.id, function() {
                G.util.reload()
            }), this.d.on("click", ".fn-IsAllowAutoReduceOdds-alert", function() {
                $.alert("<p>1. 可以在非营业时间(4-8)强制关闭自动降赔功能</p><p>2. 如果要在营业时间关闭此功能，需要一级代理所有游戏自动跳水设置都停用</p>", {
                    maxWidth: 700
                })
            }), 1 < r.member_level)
            if ("add" !== this.type && this.d.on("click", ".btn_recycle_balance", function() {
                    G.util.emit("recycle_balance", {
                        MemberId: $(this).data("memberid"),
                        BalanceGroup: $(this).data("balancegroup"),
                        BalanceGroupName: $(this).data("balancegroupname")
                    })
                }), this.d.on("change", "input[name=IsAllowSell]", function() {
                    "1" == $(this).val() ? $(".labelIsAllowSellDetail").show() : $(".labelIsAllowSellDetail").hide()
                }), "2" === r.member_level) this.d.on("change", "input[name=MoneyType]", function() {
                $(".tr-credit", r.d).toggle(1 == this.value), $(".tr-money", r.d).toggle(2 == this.value)
            });
            else {
                "11" !== r.member_level || 0 !== this.Data.MemberLevel && 1 !== this.Data.MemberLevel || goto_accountlist(), this.HoldRate = $(".HoldRate", this.d), this.MaxTotalHoldRate = [];
                for (var t = 0; t < this.Data.BalanceGroupSetting.length; t++) 7 != this.Data.BalanceGroupSetting[t].BalanceGroup && this.MaxTotalHoldRate.push("add" == this.type ? parseInt(this.Data.BalanceGroupSetting[t].TotalHoldRate, 10) : parseInt(this.Data.BalanceGroupSetting[t].MaxTotalHoldRate, 10));
                if (this.Data.CompetitionSetting)
                    for (t = 0; t < this.Data.CompetitionSetting.length; t++) this.MaxTotalHoldRate.push("add" == this.type ? parseInt(this.Data.CompetitionSetting[t].TotalHoldRate, 10) : parseInt(this.Data.CompetitionSetting[t].MaxTotalHoldRate, 10));
                this.d.on("change", ".TotalHoldRate", function() {
                    var t = parseInt($(this).val() || 0, 10),
                        e = parseInt($(this).attr("max"));
                    if (e < t) return $(this).val(e), !1;
                    var e = $(this).attr("index"),
                        a = r.MaxTotalHoldRate[e] - t,
                        n = $(this).attr("BalanceGroup"),
                        i = $(this).attr("CompetitionId");
                    i ? ($(".ParentHoldRate").each(function() {
                        $(this).attr("CompetitionId") == i && ($(this).selectExpand({
                            end: a
                        }).attr("max", a).attr("end", a), parseInt($(this).val()) > a && $(this).val(a))
                    }), $(".InterceptHoldRate").each(function() {
                        $(this).attr("CompetitionId") == i && ($(this).selectExpand({
                            end: t
                        }).attr("max", t).attr("end", t), parseInt($(this).val()) > a && $(this).val(a))
                    }), $("#ParentHoldRateQuick_" + n).selectExpand({
                        end: a
                    }).attr("max", a).attr("end", a), parseInt($("#ParentHoldRateQuick_" + n).val()) > a && $("#ParentHoldRateQuick_" + n).val(a)) : ($(".HoldRate").each(function() {
                        $(this).attr("BalanceGroup") == n && ($(this).selectExpand({
                            end: a
                        }).attr("max", a).attr("end", a), parseInt($(this).val()) > a && $(this).val(a))
                    }), $("#ParentHoldRateQuick_" + n).selectExpand({
                        end: a
                    }).attr("max", a).attr("end", a), parseInt($("#ParentHoldRateQuick_" + n).val()) > a && $("#ParentHoldRateQuick_" + n).val(a), $(".InterceptHoldRate").each(function() {
                        $(this).attr("BalanceGroup") == n && ($(this).selectExpand({
                            end: t
                        }).attr("max", t).attr("end", t), parseInt($(this).val()) > a && $(this).val(a))
                    })), $("#InterceptHoldRateQuick_" + n).selectExpand({
                        end: t
                    }).attr("max", t).attr("end", t), parseInt($("#InterceptHoldRateQuick_" + n).val()) > a && $("#InterceptHoldRateQuick_" + n).val(a)
                }), this.d.on("change", ".ParentHoldRateQuick", function() {
                    var t = parseInt($(this).val() || 0, 10),
                        e = $(this).attr("BalanceGroup"),
                        a = $(this).attr("index"),
                        n = parseInt($(this).attr("max"));
                    if (n < t) return $(this).val(n), !1;
                    $(".HoldRate").each(function() {
                        $(this).attr("BalanceGroup") == e && $(this).val(t)
                    }), $(".ParentHoldRate").each(function() {
                        $(this).attr("BalanceGroup") == e && $(this).val(t)
                    });
                    var i = r.MaxTotalHoldRate[a] - t;
                    7 == e ? $("input[id^=TotalHoldRate_Com_]").each(function() {
                        $(this).selectExpand({
                            end: i
                        }).attr("max", i).attr("end", i), parseInt($(this).val()) > i && $(this).val(i)
                    }) : ($("#TotalHoldRate_" + e).selectExpand({
                        end: i
                    }).attr("max", i).attr("end", i), parseInt($("#TotalHoldRate_" + e).val()) > i && $("#TotalHoldRate_" + e).val(i))
                }), this.d.on("change", ".HoldRate", function() {
                    var a = 0,
                        t = $(this).attr("BalanceGroup"),
                        e = 0,
                        n = parseInt($(this).attr("max"));
                    if ($(".TotalHoldRate").each(function() {
                            $(this).attr("BalanceGroup") == t && (e = $(this).attr("index"))
                        }), $(".HoldRate").each(function(t, e) {
                            e = $(e).val();
                            a < e && (a = e)
                        }), n < a) return $(this).val(n), !1;
                    n = r.MaxTotalHoldRate[e] - a;
                    $("#TotalHoldRate_" + t).selectExpand({
                        end: n
                    }).attr("max", n).attr("end", n), parseInt($("#TotalHoldRate_" + t).val()) > n && $("#TotalHoldRate_" + t).val(n)
                }), this.d.on("change", ".ParentHoldRate", function() {
                    var a = 0,
                        t = $(this).attr("BalanceGroup"),
                        e = $(this).attr("CompetitionId"),
                        n = 0,
                        i = parseInt($(this).attr("max"));
                    if ($(".TotalHoldRate").each(function() {
                            $(this).attr("BalanceGroup") == t && (n = $(this).attr("index"))
                        }), $(".ParentHoldRate").each(function(t, e) {
                            e = $(e).val();
                            a < e && (a = e)
                        }), i < a) return $(this).val(i), !1;
                    i = r.MaxTotalHoldRate[n] - a;
                    $("#TotalHoldRate_Com_" + e).selectExpand({
                        end: i
                    }).attr("max", i).attr("end", i), parseInt($("#TotalHoldRate_Com_" + e).val()) > i && $("#TotalHoldRate_Com_" + e).val(i)
                }), this.d.on("change", ".InterceptHoldRateQuick", function() {
                    var t = $(this).attr("BalanceGroup"),
                        e = $(this).val(),
                        a = parseInt($(this).attr("max"));
                    if (a < e) return $(this).val(a), !1;
                    $(".InterceptHoldRate").each(function() {
                        $(this).attr("BalanceGroup") == t && $(this).val(e)
                    })
                }), this.d.on("change", ".InterceptHoldRate", function() {
                    var t = $(this).val(),
                        e = parseInt($(this).attr("max"));
                    if (e < t) return $(this).val(e), !1
                }), this.d.on("change", "input[name=IsInterceptHoldQuick]", function() {
                    var t = $(this).attr("BalanceGroup"),
                        e = !!$(this).prop("checked");
                    $(".IsInterceptHold").each(function() {
                        $(this).attr("BalanceGroup") == t && $(this).prop("checked", e)
                    })
                }), $("[name=IsInterceptHoldQuick]").prop("checked", !0), $(".IsInterceptHold").each(function() {
                    $(this).prop("checked") || $("#IsInterceptHoldQuick_" + $(this).attr("BalanceGroup")).prop("checked", !1)
                })
            }
        else 1 == r.member_level && (this.d.on("change", "input[name=OddsType]", function() {
            1 == this.value ? $("#trIsCanUpdateOddsSetting").hide() : $("#trIsCanUpdateOddsSetting").show()
        }), this.d.on("change", "#CompanyMinHoldRate", function() {
            var t = parseInt($(this).val() || 0, 10),
                e = parseInt($(this).attr("max"));
            if (e < t) return $(this).val(e), !1;
            var a = 100 - t;
            $(".FixateHoldRate").each(function() {
                var t;
                $(this).attr("CompetitionId") && ((t = parseInt($(this).attr("maxlimit"))) < a && (a = t), $(this).selectExpand({
                    end: a
                }).attr("max", a).attr("end", a), parseInt($(this).val()) > a && $(this).val(a))
            })
        }), this.d.on("change", ".FixateHoldRate, .CompanyHoldRate", function() {
            var t = parseInt($(this).val() || 0, 10),
                e = parseInt($(this).attr("max"));
            if (e < t) return $(this).val(e), !1;
            var a, n = 100 - t,
                i = "FixateHoldRate" == this.name ? "CompanyHoldRate" : "FixateHoldRate",
                e = $(this).attr("CompetitionId");
            e ? ("FixateHoldRate" == this.name ? ($("#CompanyMinHoldRate").selectExpand({
                end: n
            }).attr("max", n).attr("end", n), parseInt($("#CompanyMinHoldRate").val()) > n && $("#CompanyMinHoldRate").val(n)) : ($("#CompanyMinHoldRate").selectExpand({
                start: t
            }).attr("min", t).attr("start", t), parseInt($("#CompanyMinHoldRate").val()) < t && $("#CompanyMinHoldRate").val(t)), "FixateHoldRate" == i && (a = parseInt($("#" + i + "_Com_" + e).attr("maxlimit"))) < n && (n = a), $("#" + i + "_Com_" + e).selectExpand({
                end: n
            }).attr("max", n).attr("end", n), parseInt($("#" + i + "_Com_" + e).val()) > n && $("#" + i + "_Com_" + e).val(n)) : (e = $(this).attr("BalanceGroup")) && ("FixateHoldRate" == i && (a = parseInt($("#" + i + "_" + e).attr("maxlimit"))) < n && (n = a), $("#" + i + "_" + e).selectExpand({
                end: n
            }).attr("max", n).attr("end", n), parseInt($("#" + i + "_" + e).val()) > n && $("#" + i + "_" + e).val(n))
        }));
        $(".selectExpand").selectExpand(), $("input").on("change paste keyup", function() {
            r.detect_formvalue = !0
        }), $("input[name = 'Amount']").keyup(function(t) {
            1 < t.target.value.length && (t.target.value = r.check_input(t)), r.show_chinese_digits(t)
        }), $("input[name = 'MaxLostMoney']").keyup(function(t) {
            1 < t.target.value.length && (t.target.value = r.check_input(t)), r.show_chinese_digits(t)
        }), $("input[name = 'PreAddMaxLose']").keyup(function(t) {
            1 < t.target.value.length && (t.target.value = r.check_input(t)), r.show_chinese_digits(t)
        }), $("input[name = 'NextDayAmount']").keyup(function(t) {
            1 < t.target.value.length && (t.target.value = r.check_input(t)), r.show_chinese_digits(t)
        }), this.d.on("click", ".fn-go-returnwater", function() {
            r.detect_formvalue ? $.confirm("是否储存已修改数据？", function() {
                $(r.form).valid() && r.do_save(r.form, "go-returnwater")
            }) : r.goto_returnwater()
        }), this.d.on("click", ".fn-submit", function() {
            var t;
            $(this.form).valid() && (t = $(this).attr("status"), r.do_save(r.form, t))
        }), this.d.on("click", ".fn-account-history-back", function() {
            goto_accountlist()
        }), $("input[name='LoginPwd']").bind("input porpertychange", function() {
            0 < $(this).val().length ? $("input[name='AgainLoginPwd']").attr("required", "") : $("input[name='AgainLoginPwd']").removeAttr("required")
        })
    }, t.prototype.show_chinese_digits = function(t) {
        $(".showChineseDigits").on("keyup focus", function(t) {
            var e = G.util.chineseDigits($(this).val());
            index_tips = $.tips(e || "请输入额度", this, {
                tips: 1
            }), $(this).parent().find(".printChineseDigits").html(e)
        }).blur(function() {
            $.close(index_tips)
        })
    }, t.prototype.check_input = function(t) {
        var e = /^[1-9][0-9]+$/gi,
            a = t.currentTarget.name,
            n = t.target.value.length;
        if ("MaxLostMoney" != a && "PreAddMaxLose" != a) return 1 < n && !e.test(t.target.value) ? t.target.value.substr(1, n) : t.target.value;
        a = t.target.value.replace("-", "");
        return -1 !== t.target.value.indexOf("-") && 0 == t.target.value[1] || 1 < a.length && !e.test(a) ? t.target.value.substr(1, n) : t.target.value
    }, t.prototype.goto_returnwater = function() {
        var t = this._Param;
        G.util.setHash("#!account.account_returnwater?memberid=" + t.memberid + "&MemberLevel=" + t.MemberLevel + "&parent_level=" + t.parent_level)
    }, t.prototype.do_save = function(t, a) {
        $(".fn-submit").prop("disabled", !0);
        var e, n = this,
            l = {},
            i = $.unparam($(t).serialize()),
            r = !1;
        if ("1" === i.MemberLevel) {
            if ("add" === this.type) {
                if (!i.OddsType) return ValdiateError("水位设置模式尚未设置"), !1;
                if (0 !== parseInt(i.OddsType) && 1 !== parseInt(i.OddsType)) return ValdiateError("水位设置模式错误"), !1
            }
            for (var o = ["FixateHoldRate", "BackendHoldRate", "BackendCrossHoldRate", "CompanyHoldRate"], s = ["固定占成", "后台占成", "跨盘占成", "公司最低占成"], d = 0; d < o.length && ($("[name=" + o[d] + "]", this.d).each(function(t) {
                    var e = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (t + 1) + ")").text()),
                        t = $(this).val();
                    return "" === t ? (r = !0, ValdiateError(s[d] + "尚未设置(" + e + ")"), !1) : parseFloat(t) < 0 || 100 < parseFloat(t) ? (r = !0, ValdiateError(s[d] + "设置错误(" + e + ")"), !1) : void 0
                }), !r); d++);
            if (r) return !1;
            if ($("[name=FixateHoldRate]", this.d).each(function(t) {
                    var e = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (t + 1) + ")").text()),
                        a = $(this).val(),
                        t = $("[name=CompanyHoldRate]:eq(" + t + ")", this.d).val();
                    if (100 < parseFloat(a) + parseFloat(t)) return r = !0, ValdiateError("固定占成和公司最低占成加总超过100 (" + e + ")"), !1
                }), r) return !1;
            if (!i.IsAllowOuterSell) return ValdiateError("是否允许公司外调补货尚未设置"), !1;
            if (!i.IsAllowBackendReport) return ValdiateError("是否允许查看总控报表汇总尚未设置"), !1;
            if (!i.IsAllowBackendReportDetail) return ValdiateError("是否允许查看总控报表明细尚未设置"), !1
        } else {
            if ("1" === i.ParentIsMultipleBet && !i.IsMultipleBet) return ValdiateError("倍数投注尚未设置"), !1;
            if ("11" !== i.MemberLevel) {
                if ($("[name=TotalHoldRate]", this.d).each(function(t) {
                        var e = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (t + 1) + ")").text()),
                            t = $(this).val();
                        return "" === t ? (r = !0, ValdiateError("本级及下级占成权限总和尚未设置 (" + e + ")"), !1) : parseFloat(t) < 0 || 100 < parseFloat(t) ? (r = !0, ValdiateError("本级及下级占成权限总和设置错误 (" + e + ")"), !1) : void 0
                    }), r) return !1;
                if ("1" === i.ParentIsAllowSell && !i.IsAllowSell) return ValdiateError("上级是否允许补货尚未设置"), !1;
                if (i.IsParentAllowOddsGap && !i.IsAllowOddsGap) return ValdiateError("允许赚取赔率差尚未设置"), !1
            }
            if ("2" === i.MemberLevel) {
                if ("add" === this.type) {
                    if (!i.MoneyType) return ValdiateError("资金模式尚未设置"), !1;
                    if ("1" !== i.MoneyType && "2" !== i.MoneyType) return ValdiateError("资金模式设置错误"), !1
                }
                if ("2" === i.MoneyType && !i.IsOverLevelSaveDraw) return ValdiateError("是否可跨层级存取现金尚未设置"), !1;
                if (!i.IsViewSummaryReport) return ValdiateError("查看后台报表汇总尚未设置"), !1;
                if (!i.IsViewDetailReport) return ValdiateError("查看后台报表明细尚未设置"), !1;
                if ("0" === i.IsViewSummaryReport && "1" === i.IsViewDetailReport) return ValdiateError("若允许查看后台报表明细，也需允许查看后台报表汇总"), !1;
                if (!i.IsCompanyHoldLeft) return ValdiateError("剩余占成尚未设置"), !1;
                if ("0" !== i.IsCompanyHoldLeft && "1" !== i.IsCompanyHoldLeft) return ValdiateError("剩余占成设置错误"), !1;
                if (!i.IsInterceptHold) return ValdiateError("拦截占成尚未设置"), !1;
                if ("0" === i.IsCompanyHoldLeft && "1" === i.IsInterceptHold) return ValdiateError("剩余占成归一级代理，则不能启用拦截占成"), !1;
                if ("1" === i.IsEnableLv1AdjustOdds) {
                    if (!i.IsAllowAdjustOdds) return ValdiateError("是否允许调控赔率尚未设置"), !1;
                    if (!i.IsAllowAutoReduceOdds) return ValdiateError("是否允许自动降赔尚未设置"), !1;
                    if ("1" === i.IsAllowAutoReduceOdds && "1" !== i.IsAllowAdjustOdds) return ValdiateError("若要允许公司自动降赔，也需允许公司调控赔率"), !1
                }
                if ("1" === i.IsTradingBackendCompany && !i.IsAllowHoldMoneyDiscountReport) return ValdiateError("是否开放货量比报表尚未设置"), !1
            } else {
                if ($("[name=ParentHoldRateQuick]", this.d).each(function(t) {
                        var e = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (t + 1) + ")").text()),
                            t = $(this).val();
                        return "" === t ? (r = !0, ValdiateError("上级占成尚未设置 (" + e + ")"), !1) : parseFloat(t) < 0 || 100 < parseFloat(t) ? (r = !0, ValdiateError("上级占成设置错误 (" + e + ")"), !1) : void 0
                    }), r) return !1;
                if ("3" === i.MemberLevel && "1" === i.ParentIsInterceptHold && ($("[name=InterceptHoldRateQuick]", this.d).each(function(t) {
                        var e = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (t + 1) + ")").text()),
                            t = $(this).val();
                        return "" === t ? (r = !0, ValdiateError("拦截占成尚未设置 (" + e + ")"), !1) : parseFloat(t) < 0 || 100 < parseFloat(t) ? (r = !0, ValdiateError("拦截占成设置错误 (" + e + ")"), !1) : void 0
                    }), r)) return !1;
                if ("11" === i.MemberLevel && 1 == i.MoneyType && !$("#credit").hasClass("hide") && ($("[name=Amount]", this.d).each(function(t) {
                        if (parseFloat(this.value) < parseFloat($("#NextDayAmount" + t).val())) {
                            r = !0;
                            t = $.trim($(this).parents("table:eq(0)").find("thead td:eq(" + (t + 1) + ")").text());
                            return ValdiateError("不可设置大于信用额度之数值 (" + t + ")"), !1
                        }
                    }), r)) return !1
            }
        }

        function c(t) {
            G.post({
                url: "add" == n.type ? "/Member/CreateMember" : "/Member/UpdateMemberSetting",
                data: {
                    Data: JSON.stringify(l),
                    InfoS: t
                },
                fn: c,
                success: function(e) {
                    7 == e.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(c)) : 1 == e.Status && $.alert("保存成功", function(t) {
                        $.close(t), "go-returnwater" == a ? n.goto_returnwater() : "1" !== n.member_level && "add" == a ? G.util.setHash("#!account.account_returnwater?memberid=" + e.Data + "&MemberLevel=" + n.member_level + "&parent_level=" + n._Param.parent_level) : goto_accountlist()
                    })
                },
                complete: function() {
                    $(".fn-submit").prop("disabled", !1)
                }
            })
        }
        "add" == this.type ? (l.Info = callSecret(encodeURIComponent(i.Account) + "," + encodeURIComponent(i.LoginPwd)), l.ParentId = i.ParentId) : (l.MemberId = i.MemberId, "" !== i.LoginPwd && (l.Info = callSecret(encodeURIComponent(i.MemberId) + "," + encodeURIComponent(i.LoginPwd)))), l.MemberLevel = i.MemberLevel, l.Nickname = i.Nickname, l.AccountMemo = i.AccountMemo, "1" === i.MemberLevel ? ("add" === this.type && (l.OddsType = i.OddsType), l.IsAllowOuterSell = "1" === i.IsAllowOuterSell, l.IsAllowBackendReport = "1" === i.IsAllowBackendReport, l.IsAllowBackendReportDetail = "1" === i.IsAllowBackendReportDetail, l.CompanyMinHoldRate = i.CompanyMinHoldRate, l.BalanceGroupSetting = [], l.CompetitionSetting = [], $("[name=FixateHoldRate]", this.d).each(function(t) {
            var e, a = $(this).val(),
                n = $("[name=BackendHoldRate]:eq(" + t + ")", this.d).val(),
                i = $("[name=BackendCrossHoldRate]:eq(" + t + ")", this.d).val(),
                r = $("[name=CompanyHoldRate]:eq(" + t + ")", this.d).val(),
                o = $(this).attr("BalanceGroup");
            o ? (e = {
                BalanceGroup: o,
                FixateHoldRate: a,
                BackendHoldRate: n,
                BackendCrossHoldRate: i,
                CompanyHoldRate: r,
                IsCanUpdateOddsSetting: "1" === $("input[name='IsCanUpdateOddsSetting_" + o + "']:checked", this.d).val()
            }, l.BalanceGroupSetting.push(e)) : (t = $(this).attr("CompetitionId")) && (o = "1" === $("input[name='IsCanUpdateOddsSetting_Com_" + t + "']:checked", this.d).val(), e = {
                CompetitionId: t,
                FixateHoldRate: a,
                BackendHoldRate: n,
                BackendCrossHoldRate: i,
                CompanyHoldRate: r,
                IsCanUpdateOddsSetting: o
            }, l.CompetitionSetting.push(e))
        }), e = [], $("[name^=WaterModeGameId_]", this.d).each(function(t) {
            e.push({
                GameId: $(this).val(),
                WaterMode: $("[name=" + $(this).attr("name").replace("WaterModeGameId_", "WaterMode_") + "]:checked").val()
            })
        }), l.GameSetting = e) : ("2" === i.MemberLevel && ("add" === this.type && (l.MoneyType = i.MoneyType), 2 == i.MoneyType && (l.IsOverLevelSaveDraw = i.IsOverLevelSaveDraw)), l.BalanceGroupSetting = [], l.CompetitionSetting = [], $(".BalanceGroups", this.d).each(function(t) {
            var e = {
                BalanceGroup: $(this).attr("BalanceGroup")
            };
            l.BalanceGroupSetting.push(e)
        }), $(".Competitions", this.d).each(function(t) {
            var e = {
                CompetitionId: $(this).attr("CompetitionId")
            };
            l.CompetitionSetting.push(e)
        }), "11" !== i.MemberLevel && ($("[name=TotalHoldRate]", this.d).each(function(t) {
            var e = $(this).attr("BalanceGroup"),
                a = $(this).attr("CompetitionId"),
                n = $(this).val();
            if (a) {
                const t = l.CompetitionSetting.filter(function(t) {
                    return t.CompetitionId === a
                })[0];
                t && (t.TotalHoldRate = n)
            } else {
                const t = l.BalanceGroupSetting.filter(function(t) {
                    return t.BalanceGroup === e
                })[0];
                t && (t.TotalHoldRate = n)
            }
        }), i.IsParentAllowOddsGap && (l.IsAllowOddsGap = "1" === i.IsAllowOddsGap)), $(".ParentHoldRate", this.d).each(function(t) {
            var e = $(this).attr("CompetitionId");
            if (e) {
                const t = l.CompetitionSetting.filter(function(t) {
                    return t.CompetitionId === e
                })[0];
                t && (t.ParentHoldRate = $(this).val())
            }
        }), $(".IsInterceptHold", this.d).each(function(t) {
            var e = $(this).attr("CompetitionId");
            if (e) {
                const t = l.CompetitionSetting.filter(function(t) {
                    return t.CompetitionId === e
                })[0];
                t && (t.IsInterceptHold = $(this).prop("checked"))
            }
        }), $(".InterceptHoldRate", this.d).each(function(t) {
            var e = $(this).attr("CompetitionId");
            if (e) {
                const t = l.CompetitionSetting.filter(function(t) {
                    return t.CompetitionId === e
                })[0];
                t && (t.InterceptHoldRate = $(this).val())
            }
        }), "2" === i.MemberLevel ? (l.IsAllowSell = "1" === i.IsAllowSell, l.IsAllowSell && (l.IsAllowSellDetail = "1" === i.IsAllowSellDetail), l.IsViewSummaryReport = "1" === i.IsViewSummaryReport, l.IsViewDetailReport = "1" === i.IsViewDetailReport, l.IsCompanyHoldLeft = "1" === i.IsCompanyHoldLeft, l.IsInterceptHold = "1" === i.IsInterceptHold, i.IsAllowAdjustOdds && (l.IsAllowAdjustOdds = "1" === i.IsAllowAdjustOdds), i.IsAllowAutoReduceOdds && (l.IsAllowAutoReduceOdds = "1" === i.IsAllowAutoReduceOdds), "1" === i.IsTradingBackendCompany && (l.IsAllowHoldMoneyDiscountReport = "1" === i.IsAllowHoldMoneyDiscountReport), e = [], $("[name^=WaterModeGameId_]", this.d).each(function(t) {
            e.push({
                GameId: $(this).val(),
                WaterMode: $("[name=" + $(this).attr("name").replace("WaterModeGameId_", "WaterMode_") + "]:checked").val()
            })
        }), l.GameSetting = e) : ($("[name=ParentHoldRateQuick]", this.d).each(function(t) {
            l.BalanceGroupSetting[t].ParentHoldRateQuick = $(this).val()
        }), "add" !== this.type || "3" !== i.MemberLevel && "11" !== i.MemberLevel || (e = [], $("[name^=WaterModeGameId_]", this.d).each(function(t) {
            e.push({
                GameId: $(this).val(),
                WaterMode: $("[name=" + $(this).attr("name").replace("WaterModeGameId_", "WaterMode_") + "]:checked").val()
            })
        }), l.GameSetting = e), "11" !== i.MemberLevel && ("3" === i.MemberLevel && ($("[name=InterceptHoldRateQuick]", this.d).each(function(t) {
            l.BalanceGroupSetting[t].InterceptHoldRateQuick = $(this).val()
        }), i.IsInterceptHoldQuick ? l.IsInterceptHoldQuick = "1" === i.IsInterceptHoldQuick : l.IsInterceptHoldQuick = !1), i.IsAllowSell && (l.IsAllowSell = "1" === i.IsAllowSell), l.IsAllowSell && (l.IsAllowSellDetail = "1" === i.IsAllowSellDetail), l.IsParentHoldSell = "1" === i.IsParentHoldSell), l.HoldSetting = [], this.HoldRate.each(function() {
            var t = parseInt(this.getAttribute("gameid")),
                t = {
                    GameId: t,
                    HoldRate: this.value,
                    InterceptHoldRate: $(".InterceptHoldRate[gameid=" + t + "]").val(),
                    IsInterceptHold: $(".IsInterceptHold[gameid=" + t + "]").prop("checked")
                };
            l.HoldSetting.push(t)
        })), i.IsMultipleBet && (l.IsMultipleBet = "1" === i.IsMultipleBet), $("#credit").hasClass("hide") || $("[name=Amount]", this.d).each(function(t) {
            l.BalanceGroupSetting[t].MaxLostMoney = $("#MaxLostMoney" + t).val(), l.BalanceGroupSetting[t].PreAddMaxLose = $("#PreAddMaxLose" + t).val(), l.BalanceGroupSetting[t].ProfitLimitRate = $("#ProfitLimitRate" + t).val(), 1 == i.MoneyType && (l.BalanceGroupSetting[t].Amount = this.value, "11" === i.MemberLevel && (l.BalanceGroupSetting[t].IsNextDayAmountEnabled = $("#IsNextDayAmountEnabled" + t).prop("checked"), l.BalanceGroupSetting[t].NextDayAmount = $("#NextDayAmount" + t).val()))
        })), Global.UseSafePassword ? ($(".fn-submit").prop("disabled", !1), G.util.usesafepassword(c)) : c()
    }, t
});
define("Account/account_returnwater", [], function() {
    function t(t) {
        this.d = $(t), this.Data = t.json.Data, this.dom = {}, this.member_id = t.json.Param.memberid, this.EarnWaterHandicap = JSON.parse(JSON.stringify(t.json.Data.EarnWaterHandicap))
    }
    return t.prototype.init = function() {
        var a, e = this;
        this.parentEarnWater_changed = (a = {}, $.each(e.Data.EarnWaterHandicap, function(t, e) {
            e.BalanceGroup ? a["BalanceGroup_" + e.BalanceGroup] = !1 : e.CompetitionId && (a["CompetitionId_" + e.CompetitionId] = !1)
        }), a), this.detect_formvalue = !1, this.sync = !1, this.dom.tbody = $("#tbody"), this.form1 = $("#form1", this.d), this.form1.validate({
            submitHandler: function(t) {
                e.do_save_form3(form3)
            }
        }), this.form2 = $("#form2", this.d), this.form2.validate({
            submitHandler: function(t) {
                e.do_save_form2(t)
            }
        }), this.form3 = $("#form3", this.d), this.form3.validate({
            submitHandler: function(t) {
                e.do_save_form3(t)
            }
        }), this.d.on("click", ".fn-change-third-party", function() {
            $(this).addClass("active").siblings().removeClass("active");
            var t = (t = $(this).attr("third-party-url")) ? t + "/#/account?token=" + Global.TOKEN + "&memberid=" + e.Data.MemberId + "&companyid=" + e.Data.CompanyId : "";
            $("#account_returnwater_content")[t ? "addClass" : "removeClass"]("hide"), $("#ifr_account_third_party").remove(), t && loadModule({
                html: $("#tpl_third_party").html(),
                bd: $("#third_party_content"),
                param: {
                    third_party_url: t
                }
            }), $("#third_party_content")[t ? "removeClass" : "addClass"]("hide")
        }), $('.fn-change-third-party[gameid="' + Global.GameId + '"]').click(), this.d.on("click", ".fn-handicap-popup", function() {
            $(this).parent().find(".handicap-bd").removeClass("hide"), $(".handicap-mask").removeClass("hide")
        }), this.d.on("click", ".handicap-mask", function() {
            var t = $("[name^=HandicapIds_]:visible");
            $(t).filter(":checked").length < 1 ? $.alert("至少选择一个盘口") : $(".handicap-bd , .handicap-mask").addClass("hide")
        }), this.d.on("change", ":checkbox[name^=HandicapIds_],:radio[name^=HandicapIds_]", function() {
            var t = $(this).closest("tr").attr("data-balancegroup");
            t ? (e.toggle_handicap(this, t), e.show_handicap(this, t)) : (t = $(this).closest("tr").attr("data-competitionid")) && (e.toggle_competition_handicap(this, t), e.show_competition_handicap(this, t))
        }), this.d.on("click", ".fn-check-allgame", function() {
            var t = $(this).prop("checked"),
                e = $(this).attr("data-balancegroup");
            $(".SyncLimitWaterGameIds[data-balancegroup=" + e + "]").prop("checked", t)
        }), this.d.on("change", "#selectQuickBalanceGroup", function() {
            $('div[id^="divQuick_"]').hide(), $('div[id="divQuick_' + $(this).val() + '"]').show()
        }), 1 == $("#selectQuickBalanceGroup option").length ? $("#selectQuickBalanceGroup").hide() : $("#selectQuickBalanceGroup").change(), this.d.on("click", ".QuickSubmit", function() {
            var t = $(this).attr("data-balancegroup");
            $("#SubmitBalanceGroup").val(t), $("#form2").submit()
        }), this.d.on("click", "#fn-check-allgame-returnwater", function() {
            var t = $(this).prop("checked");
            $('[name="SyncGameIds"]').prop("checked", t)
        }), this.d.on("focus", ".fn-changeGame", function() {
            e.preGameName = $(this).find(":selected").text(), e.preGameId = $(this).val()
        }), this.d.on("focus", ".fn-changeCompetition", function() {
            e.preCompetitionName = $(this).find(":selected").text(), e.preCompetitionId = $(this).val()
        }), this.d.on("change", ".fn-changeGame", function() {
            e.detect_formvalue ? $.confirm("本次有调整" + e.preGameName + "退水设定，是否保存？", {
                closeBtn: !1
            }, function() {
                $(e.form3).valid() && e.do_save_form3(e.form3, "change-game")
            }, function() {
                e.changeGame()
            }) : e.changeGame()
        }), this.d.on("change", ".fn-changeCompetition", function() {
            e.detect_formvalue ? $.confirm("本次有调整" + e.preCompetitionName + "退水设定，是否保存？", {
                closeBtn: !1
            }, function() {
                $(e.form3).valid() && e.do_save_form3(e.form3, "change-game")
            }, function() {
                e.changeGame()
            }) : e.changeGame()
        }), $(".fn-ParentEarnWater").change(function() {
            var t = $(this).closest("tr").attr("data-balancegroup");
            t ? (e.set_return_water(this.value, t), e.parentEarnWater_changed["BalanceGroup_" + t] = !0) : (t = $(this).closest("tr").attr("data-competitionid")) && (e.set_competition_return_water(this.value, t), e.parentEarnWater_changed["CompetitionId_" + t] = !0)
        }), this.d.on("click", ".fn-account-history-back", function() {
            goto_accountlist()
        }), this.d.on("change paste keyup", ".fn-change-value input", function() {
            e.detect_formvalue = !0
        }), this.d.on("click", ".fn-mark-six-reset-water", function() {
            var t = $(this).attr("sync-type"),
                t = $(".reset-" + (1 == t ? "returnwaterrate" : 2 == t ? "OneBetMax" : 3 == t ? "OneItemMax" : ""));
            $.each(t, function() {
                var t = $(this).attr("max");
                $(this).val(t)
            })
        }), 0 === $(".SyncLimitWaterGameIds").length && $("#fn-check-allgame").hide(), this.d.on("click", ".fn-ico-switch", function() {
            e.switchImage(this)
        }), this.dom.return_water = $("#form3").find("tbody select"), $("#form3").on("change", "tbody select", function() {
            e.renderSelectChange(this)
        }), $("select", this.dom.tbody).each(function() {
            var t = $(this).attr("markettypeid");
            4401 == t || 2001 == t || 3001 == t || 4001 == t ? e.findGroup(this) : e.renderSelect(this)
        }), this.dom.one_limit = $("#form3").find("#sevenstar-limit-group :input[type=text]"), $("#form3").on("change", "#sevenstar-limit-group :input[type=text]", function() {
            var t = $(this).attr("markettypeid");
            1501 != t && 2401 != t && 2501 != t && 3401 != t && 4401 != t || e.findOneLimit(this)
        }), this.dom.syncs = $("#form3").find("#sync"), $("#form3").on("change", "#sync", function() {
            e.sync = this.checked, e.sync && e.findGroup(e.dom.return_water[0])
        })
    }, t.prototype.renderSelectChange = function(t) {
        var e = $(t).attr("markettypeid");
        1501 == e || 2401 == e || 2501 == e || 3401 == e || 4401 == e || 2001 == e || 3001 == e || 4001 == e ? this.findGroup(t) : this.renderSelect(t)
    }, t.prototype.renderSelect = function(t) {
        var e = 1e3 * parseFloat(t.value, 10),
            a = t.getAttribute("odds_max_limit"),
            i = t.getAttribute("return_water_diff"),
            n = 1e3 * parseFloat(t.getAttribute("return_water_sum"), 10),
            n = e.add(n);
        $(t).parent().next().html(a.subtract(n.multiply(i)))
    }, t.prototype.findOneLimit = function(t) {
        var e = t.className,
            a = t.value;
        this.dom.one_limit.each(function() {
            this.className == e && (this.value = a)
        })
    }, t.prototype.findGroup = function(t) {
        var e = this,
            a = t.className,
            i = t.value;
        e.dom.return_water.each(function() {
            (e.sync && "s_yid" == a || e.sync && "s_erd" == a || this.className == a) && e.changeOdds(this, i)
        })
    }, t.prototype.changeOdds = function(t, e) {
        var a, i, n, r, o;
        G.util.hasOption(t, e) && (t.value = e, e = 1e3 * parseFloat(t.value, 10), a = $.map(t.getAttribute("odds_max_limit").split("/"), function(t) {
            return t
        }), i = 1e3 * parseFloat(t.getAttribute("return_water_sum"), 10), n = $.map(t.getAttribute("return_water_diff").split("/"), function(t) {
            return t
        }), r = [], o = e.add(i), $.each(n, function(t, e) {
            r.push(a[t].subtract(o.multiply(e)))
        }), $(t.parentNode).next().html(r.join("/")))
    }, t.prototype.toggle_handicap = function(t, e) {
        var a;
        "checkbox" === t.type ? (a = t.checked ? "removeClass" : "addClass", $("[id^=QuickWater_" + e + "_" + t.value + "][data-balancegroup='" + e + "']")[a]("hide"), $("[id^=Water_" + t.value + "][data-balancegroup='" + e + "']")[a]("hide")) : ($("[id^=QuickWater_][data-balancegroup='" + e + "']").addClass("hide"), $("[id^=Water_][data-balancegroup='" + e + "']").addClass("hide"), $("[id^=QuickWater_" + e + "_" + t.value + "][data-balancegroup='" + e + "'],[id^=Water_" + t.value + "][data-balancegroup='" + e + "']").removeClass("hide"))
    }, t.prototype.toggle_competition_handicap = function(t, e) {
        var a;
        "checkbox" === t.type ? (a = t.checked ? "removeClass" : "addClass", $("[id^=Water_" + t.value + "][data-competitionid='" + e + "']")[a]("hide")) : ($("[id^=Water_][data-competitionid='" + e + "']").addClass("hide"), $("[id^=Water_" + t.value + "][data-competitionid='" + e + "']").removeClass("hide"))
    }, t.prototype.show_handicap = function(t, a) {
        var i = "",
            e = $("tr[data-balancegroup=" + a + "] [name=HandicapIds_" + a + "]:checked"),
            n = [];
        $(e).each(function(t, e) {
            i += G.dict.handicap_name[e.value] + " ", n.push(+e.value)
        }), $(".handicap_detail", $(t).closest("tr")).html(i), $.each(this.EarnWaterHandicap, function(t, e) {
            if (e.BalanceGroup == +a) return e.HandicapIds = n, !1
        })
    }, t.prototype.show_competition_handicap = function(t, a) {
        var i = "",
            e = $("tr[data-competitionid=" + a + "] [name=HandicapIds_Competition_" + a + "]:checked"),
            n = [];
        $(e).each(function(t, e) {
            i += G.dict.handicap_name[e.value] + " ", n.push(+e.value)
        }), $(".handicap_detail", $(t).closest("tr")).html(i), $.each(this.EarnWaterHandicap, function(t, e) {
            if (e.CompetitionId == +a) return e.HandicapIds = n, !1
        })
    }, t.prototype.set_return_water = function(t, e) {
        e = $("[id^=Water_][data-balancegroup=" + e + "] .returnwaterrate", this.d);
        0 != e.length && ("0" === t ? e.each(function() {
            this.value = this.getAttribute("max")
        }) : "1" === t ? e.val(0) : e.each(function() {
            this.value = (+this.getAttribute("max")).sub(+t), this.value = this.value < 0 ? 0 : this.value
        }))
    }, t.prototype.set_competition_return_water = function(t, e) {
        e = $("[id^=Water_][data-competitionid=" + e + "] .returnwaterrate", this.d);
        0 != e.length && ("0" === t ? e.each(function() {
            this.value = this.getAttribute("max")
        }) : "1" === t ? e.val(0) : e.each(function() {
            this.value = (+this.getAttribute("max")).sub(+t), this.value = this.value < 0 ? 0 : this.value
        }))
    }, t.prototype.changeGame = function() {
        var e = this,
            t = $('[name="MemberId"]', e.d).val(),
            a = $('[name="GameId"]', e.d).val(),
            i = 0;
        "2600" === a ? (i = $('[name="CompetitionId"]', e.d).val(), $('[name="CompetitionId"]', e.d).show()) : $('[name="CompetitionId"]', e.d).hide(), loadModule({
            html: $("#tpl_limitwater").html(),
            json: "/Member/GetLimitWaterSetting",
            bd: $("#bd_limitwater"),
            param: {
                MemberId: t,
                GameId: a,
                CompetitionId: i
            },
            jsonSuccess: function(a) {
                return a.Data.HandicapIds = [], a.Data.MarketTypeSubFlag = !1, $.each(a.Data.LimitWaterSetting, function(t, e) {
                    if ("" != e.MarketTypeSubName) return !(a.Data.MarketTypeSubFlag = !0)
                }), a.Data.EarnWaterHandicap = e.EarnWaterHandicap, $(".fn-mark-six-reset-water[sync-type=1]").addClass("btn"), $(".fn-mark-six-reset-water[sync-type=1]").attr("disabled", null), a.Data.IsCanNotModifyWater && ($(".fn-mark-six-reset-water[sync-type=1]").removeClass("btn"), $(".fn-mark-six-reset-water[sync-type=1]").attr("disabled", "disabled")), a.Data.MarketTypeSubFlag = !1, $.each(a.Data.LimitWaterSetting, function(t, e) {
                    if ("" !== e.MarketTypeSubName) return !(a.Data.MarketTypeSubFlag = !0)
                }), $.each(a.Data.SevenStarLimitWaterSetting, function(t, e) {
                    for (e.WelfareRateArray = [], .1 < e.WelfareRateMax && (e.WelfareRateMax = .1); e.WelfareRateMin <= e.WelfareRateMax;) e.WelfareRateArray.push(e.WelfareRateMax), e.WelfareRateMax = (1e3 * e.WelfareRateMax - 1) / 1e3
                }), a
            },
            renderSuccess: function(t) {
                e.detect_formvalue = !1, e.dom.return_water = $("#form3").find("tbody select"), e.sync = !1, e.dom.one_limit = $("#form3").find("#sevenstar-limit-group :input[type=text]"), t.Data.BalanceGroup ? e.parentEarnWater_changed["BalanceGroup_" + t.Data.BalanceGroup] && $(".EarnWaterHandicapRow[data-balancegroup=" + t.Data.BalanceGroup + "] .fn-ParentEarnWater").change() : t.Data.CompetitionId && e.parentEarnWater_changed["CompetitionId_" + t.Data.CompetitionId] && $(".EarnWaterHandicapRow[data-competitionid=" + t.Data.CompetitionId + "] .fn-ParentEarnWater").change()
            }
        })
    }, t.prototype.reset_parentEarnWater_changed = function() {
        $.each(this.parentEarnWater_changed, function(t, e) {})
    }, t.prototype.do_save_form1 = function() {
        var i = {};
        return i.MemberId = $("[name=MemberId]", $("#form1")).val(), i.EarnWaterHandicap = [], $(".EarnWaterHandicapRow", this.d).each(function(t, e) {
            var a = {};
            a.BalanceGroup = $(e).data("balancegroup"), a.CompetitionId = $(e).data("competitionid"), a.ParentEarnWater = $(e).find('[name="ParentEarnWater"]').val(), a.HandicapIds = [], a.CompetitionId ? $(e).find("[name=HandicapIds_" + a.BalanceGroup + "_Competition_" + a.CompetitionId + "]:checked").each(function() {
                var t = $(this).val();
                a.HandicapIds.push(t)
            }) : $(e).find("[name=HandicapIds_" + a.BalanceGroup + "]:checked").each(function() {
                var t = $(this).val();
                a.HandicapIds.push(t)
            }), i.EarnWaterHandicap.push(a)
        }), i
    }, t.prototype.do_save_form2 = function(t) {
        var e, a = this,
            i = $(".QuickSubmit", t);
        i.prop("disable", !0);
        var t = $("#SubmitBalanceGroup").val(),
            n = {};
        if (n.ApplyBalanceGroup = t, n.SyncLimitWaterGameIds = [], $(".SyncLimitWaterGameIds[data-balancegroup=" + t + "]:checked").each(function() {
                n.SyncLimitWaterGameIds.push($(this).val())
            }), 0 == n.SyncLimitWaterGameIds.length) return $.alert("请选择需同步的游戏"), void i.prop("disable", !1);
        n.QuickLimitWaterSetting = [], $('.QuickLimitRow[data-balancegroup="' + t + '"]', this.d).each(function(t, e) {
            var a = {};
            a.TypeId = $(e).data("typeid"), a.OneBetMin = $(e).find('[name="QuickOneBetMin"]').val(), a.OneBetMax = $(e).find('[name="QuickOneBetMax"]').val(), a.OneItemMax = $(e).find('[name="QuickOneItemMax"]').val(), a.WaterSetting = [];
            e = $(e).find('[name="QuickWaterRate"]:visible');
            $.each(e, function() {
                var t = $(this).data("handicapid"),
                    e = $(this).val();
                a.WaterSetting.push({
                    HandicapId: t,
                    WaterRate: e
                })
            }), n.QuickLimitWaterSetting.push(a)
        });
        t = this.do_save_form1();

        function r(t) {
            G.post({
                url: "/Member/ApplyQuickMemberLimitWater/",
                data: {
                    Data: JSON.stringify(e),
                    InfoS: t
                },
                fn: r,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(r)) : 1 == t.Status && ($.alert("保存成功"), -1 != $.inArray($(".fn-changeGame").val(), n.SyncLimitWaterGameIds) && (a.reset_parentEarnWater_changed(), a.detect_formvalue = !1, $(".fn-changeGame").change()))
                },
                complete: function() {
                    i.prop("disable", !1)
                }
            })
        }
        e = $.extend(t, n), Global.UseSafePassword ? G.util.usesafepassword(r) : r()
    }, t.prototype.do_save_form3 = function(t, e) {
        var a, i = this,
            n = $("input[type=submit]", t);
        n.prop("disable", !0);
        var r, t = this.do_save_form1(),
            o = {};

        function c(t) {
            G.post({
                url: "/Member/UpdateMemberLimitWater",
                data: {
                    Data: JSON.stringify(a),
                    InfoS: t
                },
                fn: c,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(c)) : 1 == t.Status && (i.reset_parentEarnWater_changed(), "change-game" == e ? $.alert("保存成功", function(t) {
                        $.close(t), i.changeGame()
                    }) : i.detect_formvalue ? $.confirm($(".fn-changeGame option:selected").text() + "退水保存成功，是否继续修改其他游戏？", function(t) {
                        $.close(t)
                    }, function(t) {
                        $.close(t), goto_accountlist()
                    }) : $.alert("保存成功", function(t) {
                        $.close(t), goto_accountlist()
                    }), i.detect_formvalue = !1)
                },
                complete: function() {
                    n.prop("disable", !1)
                }
            })
        }
        o.SyncLimitWaterGameIds = [], $('[name="SyncGameIds"]:checked').each(function() {
            o.SyncLimitWaterGameIds.push($(this).val())
        }), $("#sevenstar-limit-group").attr("id") != undefined ? (r = [], $("input[id^=OneBetMax_]", this.d).each(function() {
            var t = parseInt(this.getAttribute("index")),
                e = this.parentNode.parentNode,
                a = [];
            $("input[id^=WaterRate_" + t + "_]:visible", this.d).each(function() {
                var t = {
                    HandicapId: this.getAttribute("handicapid"),
                    WaterRate: this.value
                };
                a.push(t)
            });
            t = {
                MarketTypeId: e.id,
                OneBetMax: this.value,
                OneItemMax: $("#OneItemMax_" + t).val(),
                ParentWelfareRate: $("#ParentWelfareRate_" + t).val(),
                WaterSetting: a
            };
            r.push(t)
        }), o.SevenStarLimitWaterSetting = r) : (o.LimitWaterSetting = [], $(".limit", this.d).each(function() {
            var t = parseInt(this.getAttribute("index"));
            o.LimitWaterSetting[t] || (o.LimitWaterSetting[t] = {
                MarketTypeId: $(this).data("markettypeid")
            }), o.LimitWaterSetting[t][this.name] = this.value
        }), $(".returnwaterrate:visible", this.d).each(function() {
            var t = parseInt(this.getAttribute("index"));
            o.LimitWaterSetting[t].WaterSetting || (o.LimitWaterSetting[t].WaterSetting = []);
            var e = {
                HandicapId: this.getAttribute("handicapid"),
                MarketTypeId: this.getAttribute("markettypeid"),
                WaterRate: this.value
            };
            o.LimitWaterSetting[t].WaterSetting.push(e)
        })), e ? (o.GameId = i.preGameId, o.CompetitionId = i.preCompetitionId) : (o.GameId = $(".fn-changeGame").val(), o.CompetitionId = $(".fn-changeCompetition").val()), o.IsDefaultSource = !!$('input:checkbox:checked[name="IsDefaultSource"]').val(), a = $.extend(t, o), Global.UseSafePassword ? G.util.usesafepassword(c) : c()
    }, t.prototype.toggleThirdPartyContent = function(t) {}, t
});
define("Common/header", [], function() {
    function n(n) {
        this.d = $(n), this.id = n.id, this.timer_periodstatus = null
    }
    return n.prototype = {
        init: function() {
            -1 != G.util.getHash().indexOf("popup=1") && $(document.documentElement).addClass("new-window"), this.nav = $("#nav li"), this.d.on("click", ".fn-parent-followbet", function() {
                G.util.emit("list_followbet")
            }), doc.bind("change_hash", function(n, t) {
                G.util.setHash(t), Global.AccountListSwitchOpen = !1
            }), doc.bind("location_reload", function() {
                location.reload()
            }), doc.bind("reload_game", function() {
                G.util.reload()
            })
        }
    }, n
});
define("Common/set_usesafepassword", [], function() {
    function o(o) {
        this.d = $(o), this.param = o.json.Param, $("[autofocus]", o).focus()
    }
    return o.prototype.init = function() {
        var s = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(o) {
                s.do_save(o)
            }
        }), this.d.on("click", ".btn-cancel", function() {
            G.post({
                url: "/Member/SkipSafeCode",
                success: function(o) {
                    $.close(s.INDEX), s.param.fn()
                }
            })
        })
    }, o.prototype.do_save = function(o) {
        var s = this;
        G.post({
            url: "/Member/SetSafeCode",
            data: {
                InfoS: callSecret(encodeURIComponent(o.infos.value))
            },
            success: function(o) {
                $.close(s.INDEX), Global.UseSafePassword = !0, G.util.usesafepassword(s.param.fn)
            }
        })
    }, o
});
define("Monitor/changeodds", [], function() {
    function o(o) {
        this.d = $(o)
    }
    return o.prototype.init = function() {
        var t = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(o) {
                t.doSave(o)
            }
        })
    }, o.prototype.doSave = function(o) {
        var t = this.form.serializeArray(),
            d = {};
        $.each(t, function(o, t) {
            d[t.name] = t.value
        }), o.btn_submit_changeodds.disabled = !0;
        t = {
            oddsDelta: G.util.round(d.afterOdds - d.beforeOdds, 4),
            betNos: JSON.stringify([d.betno]),
            subCompanyId: d.subCompanyId
        };
        G.post({
            url: "/Monitor/UpdateOdds",
            data: t,
            success: function() {
                doc.triggerHandler("loop"), doc.triggerHandler("close_dialog_odds")
            },
            complete: function() {
                o.btn_submit_changeodds.disabled = !1
            }
        })
    }, o
});
define("Monitor/betdetail", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json, this.param = t.json.Param
    }
    return t.prototype.init = function() {
        var a = this;
        this.pagination_betlist = $("#pagination_betlist").pagination({
            data: {
                recordCount: this.json.Data.Condition.RecordCount,
                pageSize: this.json.Data.Condition.PageSize,
                pageIndex: this.json.Data.Condition.PageIndex,
                pageCount: this.json.Data.Condition.PageCount
            },
            done: function(t, n) {
                a.get_pagedata({
                    pageIndex: t,
                    pageSize: n
                })
            }
        })
    }, t.prototype.get_pagedata = function(t) {
        var n = this;
        delete(t = $.extend(this.param, t)).pagesize, loadModule({
            html: $("#tpl_betdetail").html(),
            json: "/Monitor/GetBetList",
            bd: $("#bd_betdetail"),
            param: t,
            jsonSuccess: function(t) {
                n.pagination_betlist.pagination({
                    data: {
                        pageIndex: t.Data.Condition.PageIndex,
                        pageSize: t.Data.Condition.PageSize,
                        recordCount: t.Data.Condition.RecordCount,
                        pageCount: t.Data.Condition.PageCount
                    }
                })
            }
        })
    }, t
});
define("Monitor/monitor", [], function() {
    function t(t) {
        var o, e, d, i;
        this.d = $(t), this.json = t.json, this.data = t.json.Data, this.param = t.json.Param, this.status = this.data.MainData.CurrentPeriod.IsOpened, this.oddsDelta = G.oddsDelta || .005, this.property = ["Odds", "TotalMoney", "HoldMoney"], this.is_allow_sell = this.data.IsAllowSell, this.BETNOS = (d = {
            0: [],
            1: [],
            2: [],
            3: [],
            4: [],
            5: [],
            6: [],
            7: [],
            8: []
        }, i = G.monitorControlSelectedBet, $.each(t.json.Data.MainData.OddsData, function(t, a) {
            o = String(a.BetNo), e = String(a.MarketTypeId), d[0].push(o), $.each([1, 2, 3, 4, 5, 6, 7, 8], function(t, a) {
                if (-1 != $.inArray(e, i[a])) return d[a].push(o), !1
            })
        }), d), this.betno = {}, this.marketType = {}, this.PeriodId = this.data.MainData.CurrentPeriod.PeriodNo
    }
    return t.prototype.init = function() {
        var t, o = this;
        this.form = $("form"), this.form.each(function() {
            $(this).validate({
                submitHandler: function(t) {
                    o[t.getAttribute("fn") || "doSave"](t)
                }
            })
        }), this.ifr_download = $("#ifr_download"), this.dialog_odds = $("#dialog_odds"), this.tpl_dialog_odds = $("#tpl_dialog_odds").html(), this.odds_step = $("#odds_step").on("change", function() {
            o.oddsDelta = +this.value, G.oddsDelta = o.oddsDelta
        }).val(G.oddsDelta || this.oddsDelta), this.subCompanyId = $("#subCompanyId").val(), this.odds_step_val = +G.odds_step, this.sel_betnos = $("#sel_betnos"), this.totalCountData = $(".total-count-data"), this.bd_totalcountdata = $("#bd_totalcountdata").on("click", "a", function() {
            return G.util.setHash($(this).attr("href") + "&subCompanyId=" + G.util.global_prop("subcompanyid")), !1
        }), this.tpl_totalcountdata = $("#tpl_totalcountdata").html(), this.bd_missdata = $("#bd_missdata"), this.tpl_missdata = $("#tpl_missdata").html(), this.bd_package_handicap_info = $("#bd_package_handicap_info"), this.tpl_package_handicap_info = $("#tpl_package_handicap_info").html(), this.bd_company_list = $("#bd_company_list"), this.tpl_company_list = $("#tpl_company_list").html(), this.bd_doubledragondata = $("#bd_doubledragondata"), this.tpl_doubledragondata = $("#tpl_doubledragondata").html(), this.bd_fantandata = $("#bd_fantandata"), this.tpl_fantandata = $("#tpl_fantandata").html(), this.summoney = $(".summoney", this.d), this.tbody_winorlose = $("#tbody_winorlose"), this.bd_periodinfo = $("#bd_periodinfo"), this.tpl_periodinfo = $("#tpl_periodinfo").html(), this.form = $("form", this.d), this["package"] = $("[name=packageId]", this.form), this.handicap = $("[name=handicapId]", this.form), this.subCompanyBatchModifyCheckbox = $(".fn-sub-company-batch-modify-odds-checkbox"), this.d.on("click", ".subnav a.item", function() {
            var t = $(this).attr("href");
            return G.util.setHash(t + (/\?/.test(t) ? "&" : "?") + "subCompanyId=" + G.util.global_prop("subcompanyid")), !1
        }), this.winorlose = (t = [], $(".item-winorlose", o.d).each(function() {
            t.push({
                id: this.getAttribute("_id"),
                el: this
            })
        }), t.sort(function(t, a) {
            return t.id - a.id
        }), t), $("tr[name=betno]", this.d).each(function(t) {
            var a = $(this),
                t = a.add(o.winorlose[t] && o.winorlose[t].el || null);
            o.betno[this.id] = {
                BetNo: t,
                Odds: $(".Odds", t),
                TotalMoney: $(".TotalMoney", t),
                HoldMoney: $(".HoldMoney", t)
            };
            a = a.attr("marketType");
            o.marketType[a] ? o.marketType[a].push(t) : o.marketType[a] = [t]
        }), this.$CompanySell = $(".fn-company-sell"), this.d.on("click", ".fn-betlist", function() {
            o.openBetList()
        }), this.d.on("click", ".fn-tiaopeilist", function() {
            o.openTiaoPeiList()
        }), this.d.on("click", ".fn-refresh", function() {
            doc.triggerHandler("loop")
        }), this.d.on("change", "select", function() {
            return "subCompanyId" === this.name ? (o.subCompanyId = this.value, G.util.global_prop({
                key: "subcompanyid",
                val: this.value
            }), o.$CompanySell["0" === this.value ? "removeClass" : "addClass"]("disabled"), o.doRefreshPage({
                subCompanyId: o.subCompanyId
            }), !1) : void("packageId" != this.name && "handicapId" != this.name && "statMoney" != this.name || doc.triggerHandler("loop"))
        }), this.d.on("click", ".fn-view-detail", function() {
            o.doViewDetail(this)
        }), this.d.on("click", ".fn-close-dialog-odds", function() {
            o.dialog_odds.addClass("hide")
        }), this.d.on("click", ".fn-download", function() {
            o.doDownLoad()
        }), doc.on("refresh.monitor", function() {
            o.refresh()
        }), doc.on("keydown.monitor", function(t) {
            27 == t.keyCode && o.dialog_odds.addClass("hide")
        }).on("close_dialog_odds.monitor", function() {
            o.dialog_odds.addClass("hide")
        }), this.d.on("click", ".fn-fullodds", function() {
            o.doChangeOdds(this)
        }), this.d.on("click", ".fn-itemodds", function() {
            o.doChangeOdds(this)
        }), this.d.on("click", ".Odds", function() {
            o.doQuickChangeOdds(this)
        }), this.d.on("click", ".fn-status", function() {
            o.doChangeStatus(this)
        }), this.d.on("click", ".fn-company-sell", function() {
            return ("0" === o.subCompanyId || "undefined" == typeof o.subCompanyId) && void o.doCompanySellBet(this)
        }), this.d.on("click", ".fn-sell", function() {
            o.doSellBet(this)
        }), this.d.on("click", ".fn-sub-company-batch-modify-odds-checkbox", function() {
            G.isSubCompanyBatchModifyOdds = 1 == o.subCompanyBatchModifyCheckbox.prop("checked")
        }), G.isSubCompanyBatchModifyOdds && o.subCompanyBatchModifyCheckbox.prop("checked", !0)
    }, t.prototype.doChangeOdds = function(a) {
        var t, o;
        this.status && (t = a.parentNode.getAttribute("betno"), o = {
            oddsDelta: 1 == a.name ? this.oddsDelta : -1 * this.oddsDelta,
            periodNo: this.PeriodId
        }, t != undefined ? o.betNos = JSON.stringify([t]) : o.betNos = JSON.stringify(this.BETNOS[this.sel_betnos.val()]), a.disabled || (a.disabled = !0, this.subCompanyBatchModifyCheckbox.prop("checked") && 0 == this.subCompanyId ? G.post({
            url: "/Monitor/UpdateOddsForMultiSubCompany",
            data: o,
            success: function(t) {
                doc.triggerHandler("loop"), 0 < t.Data.length && $.alert(t.Data.join("<br>"))
            },
            complete: function(t) {
                a.disabled = !1
            }
        }) : (o.subCompanyId = this.subCompanyId, G.post({
            url: "/Monitor/UpdateOdds",
            data: o,
            success: function() {
                doc.triggerHandler("loop")
            },
            complete: function(t) {
                a.disabled = !1
            }
        }))))
    }, t.prototype.doChangeStatus = function(t) {
        var a = $(t).next("select"),
            o = {
                isPaused: t.name,
                marketTypeIds: ""
            };
        a.length ? (a = a.val().replace(/\s/g, "").split(","), o.marketTypeIds = JSON.stringify(a)) : o.marketTypeIds = this.param.marketTypeIds, t.disable || (t.disable = !0, G.post({
            url: "/Monitor/UpdateStatus",
            data: o,
            success: $.proxy(function(o) {
                var e, t;
                this.marketType && (e = this, t = JSON.parse(o.marketTypeIds), $.each(t, function(t, a) {
                    e.marketType[a] && $.each(e.marketType[a], function() {
                        this["1" === o.isPaused ? "addClass" : "removeClass"]("status-stop")
                    })
                }))
            }, this, o),
            complete: function() {
                t.disable = !1
            }
        }))
    }, t.prototype.doDownLoad = function() {
        var a = this;
        $.confirm("确定下载注单列表吗?", function(t) {
            $.close(t), a.ifr_download.attr("src", SESSIONID + "/Monitor/ExportBetList?&marketTypeIds=" + a.param.marketTypeIds)
        })
    }, t.prototype.openBetList = function() {
        var t = "#" + encodeURIComponent("!monitor.betlist?popup=1"),
            a = "Instance" + (new Date).getTime(),
            o = "top=nInt,left=nInt,width=nInt,height=nInt,location=yes,menubar=no,resizable=yes,status=no,toolbar=no," + $.map({
                width: 1240,
                innerWidth: 1240,
                height: 500,
                scrollbars: "yes"
            }, function(t, a) {
                return a + "=" + t
            }).join(",");
        window.open(t, a, o)
    }, t.prototype.openTiaoPeiList = function() {
        var t = "#" + encodeURIComponent("!monitor.tiaopei?popup=1&showNotice=0"),
            a = "Instance" + (new Date).getTime(),
            o = "top=0,left=0,location=yes,menubar=no,resizable=yes,status=no,toolbar=no," + $.map({
                width: 1800,
                innerWidth: 1800,
                height: 815,
                scrollbars: "yes"
            }, function(t, a) {
                return a + "=" + t
            }).join(",");
        window.open(t, a, o)
    }, t.prototype.refresh = function() {
        var a = this,
            t = $.unparam(this.form.serialize());
        (t = $.extend({}, this.param, t)).subCompanyId = this.subCompanyId, G.get({
            scope: this,
            url: "/Monitor/GetPageRefresh",
            data: t,
            success: function(t) {
                t = G.format.monitor(t, a.param, G.marketTypeId[a.param.Link]), a.PeriodId != t.Data.MainData.CurrentPeriod.PeriodNo ? 0 == a.PeriodId || 0 == t.Data.MainData.CurrentPeriod.PeriodNo ? G.util.reload() : (a.render(t), document.getElementById("PeriodId").innerHTML = t.Data.MainData.CurrentPeriod.PeriodNo, a.PeriodId = t.Data.MainData.CurrentPeriod.PeriodNo) : a.render(t), $("#TodayProfit").html(G.util.format_mathround(t.Data.MainData.TodayProfit)), $("#TodayProfit")[t.Data.MainData.TodayProfit < 0 ? "addClass" : "removeClass"]("red")
            }
        })
    }, t.prototype.render = function(t) {
        this.setStatus(t.Data.MainData.CurrentPeriod.IsOpened), this.data.MainData.CurrentPeriod.PeriodNo != t.Data.MainData.CurrentPeriod.PeriodNo && t.Data.MainData.CurrentPeriod.IsOpened || this.data.MainData.LastDrawPeriodNo != t.Data.MainData.LastDrawPeriodNo ? (this.doRefreshPage(), this.data.MainData.CurrentPeriod.PeriodNo = t.Data.MainData.CurrentPeriod.PeriodNo, this.data.MainData.LastDrawPeriodNo = t.Data.MainData.LastDrawPeriodNo, this.dialog_odds.addClass("hide")) : doc.triggerHandler("updateOpenTime", [t.Data]), this.markChangedOdds(t), this.updateTotalCountData(t), this.updateSumMoney(t), this.updateWinOrLose(), this.data.MainData.OddsData = t.Data.MainData.OddsData
    }, t.prototype.doUpdatePeriodInfo = function(t) {
        loadModule({
            html: this.tpl_periodinfo,
            bd: this.bd_periodinfo,
            jsondata: t,
            param: this.param
        })
    }, t.prototype.updateWinOrLose = function() {
        var o, e;
        this.winorlose.length && (o = document.createDocumentFragment(), e = this.winorlose[0].el.innerText ? "innerText" : "textContent", this.winorlose.sort(function(t, a) {
            return t.el.cells[3][e].replace(",", "") - a.el.cells[3][e].replace(",", "") || t.id - a.id
        }), $.each(this.winorlose, function(t, a) {
            o.appendChild(a.el)
        }), this.tbody_winorlose.append(o))
    }, t.prototype.updateSumMoney = function(t) {
        var a = t.Data.MainData.SumMoney;
        this.summoney.each(function(t) {
            this.innerHTML = G.util.format_thousands(a[t] ? G.util.evenRound(a[t]) : 0)
        })
    }, t.prototype.markChangedOdds = function(t) {
        var d, i;
        this.data && this.data.MainData.OddsData && 0 !== this.data.MainData.OddsData.length ? (d = this, i = 0, $.each(t.Data.MainData.OddsData, function(o, e) {
            $.each(d.property, function(t, a) {
                e[a] != d.data.MainData.OddsData[o][a] && (0 === t ? d.betno[e.BetNo][a].html(G.util.format_thousands(G.util.evenRound(e[a], 4))) : d.betno[e.BetNo][a].html(G.util.format_thousands(G.util.evenRound(e[a]))), d.betno[e.BetNo][a].removeClass("red"), e[a] < 0 && d.betno[e.BetNo][a].addClass("red"), "Odds" == a && (d.betno[e.BetNo].BetNo.addClass("flag-oddschange"), i++))
            })
        }), i && this.status && (this.dialog_odds.addClass("hide"), this.d.addClass("oddschange").delay(5e3).queue(function() {
            d.d.removeClass("oddschange").dequeue(), $(".flag-oddschange", d.d).removeClass("flag-oddschange")
        }))) : 0 !== t.Data.MainData.OddsData.length && G.util.reload()
    }, t.prototype.updateTotalCountData = function(t) {
        loadModule({
            html: this.tpl_totalcountdata,
            bd: this.bd_totalcountdata,
            jsondata: t,
            param: this.param
        })
    }, t.prototype.doRefreshPage = function(t) {
        var a = this,
            t = $.extend(this.param, t || {});
        G.get({
            url: "/Monitor/GetPageInit",
            data: t,
            success: function(t) {
                t = G.format.monitor(t, a.param, G.marketTypeId[a.param.Link]), a.doUpdatePeriodInfo(t), a.doUpdateDoubleDragonData(t), a.doUpdatePackageHandicapInfo(t), a.doUpdateCompanyList(t), a.render(t)
            }
        })
    }, t.prototype.doUpdateDoubleDragonData = function(t) {
        this.tpl_missdata && loadModule({
            html: this.tpl_missdata,
            jsondata: t,
            bd: this.bd_missdata
        }), this.tpl_doubledragondata && loadModule({
            html: this.tpl_doubledragondata,
            bd: this.bd_doubledragondata,
            jsondata: t,
            param: this.param
        }), this.tpl_fantandata && loadModule({
            html: this.tpl_fantandata,
            bd: this.bd_fantandata,
            jsondata: t,
            param: this.param
        })
    }, t.prototype.doUpdatePackageHandicapInfo = function(t) {
        this.tpl_package_handicap_info && loadModule({
            html: this.tpl_package_handicap_info,
            bd: this.bd_package_handicap_info,
            jsondata: t,
            param: this.param
        })
    }, t.prototype.doUpdateCompanyList = function(t) {
        this.tpl_company_list && loadModule({
            html: this.tpl_company_list,
            bd: this.bd_company_list,
            jsondata: t,
            param: this.param
        })
    }, t.prototype.setStatus = function(t) {
        this.status != t && (this.dialog_odds.addClass("hide"), this.status = t, this.d[t ? "removeClass" : "addClass"]("handicap-closed"))
    }, t.prototype.doViewDetail = function(t) {
        t = t.parentNode.parentNode, t = {
            betNo: t.id || t.getAttribute("_id"),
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
            param: t
        })
    }, t.prototype.doSellBet = function(t) {
        this.status && this.is_allow_sell && (t = {
            betNo: (t = t.parentNode.parentNode).id || t.getAttribute("_id"),
            handicapId: this.handicap.val(),
            periodNo: this.PeriodId,
            handicapIds: this.json.Data.HandicapIds
        }, $.dialog({
            title: "后台补货",
            width: 500,
            module: "monitor",
            html: "sellbet",
            json: "sellbet",
            param: t
        }))
    }, t.prototype.doCompanySellBet = function(t) {
        this.status && this.is_allow_sell && (t = {
            betNo: (t = t.parentNode.parentNode).id || t.getAttribute("_id"),
            handicapId: this.handicap.val(),
            subCompanyId: this.subCompanyId
        }, $.dialog({
            title: "后台补货",
            module: "monitor",
            html: "companysellbet",
            json: "companysellbet",
            param: t
        }))
    }, t.prototype.doQuickChangeOdds = function(t) {
        var a, o;
        this.status && "SPAN" != t.tagName && (a = this, o = $(t), t = {
            betno: t.parentNode.getAttribute("betno"),
            odds: t.innerHTML,
            subCompanyId: this.subCompanyId
        }, loadModule({
            html: this.tpl_dialog_odds,
            param: t,
            bd: this.doOpenDialogOdds(o),
            renderSuccess: function() {
                a.dialog_odds && a.dialog_odds.find("[name=afterOdds]").select()
            }
        }))
    }, t.prototype.doOpenDialogOdds = function(t) {
        var a = t.offset().left,
            t = t.offset().top - 65;
        return $(window).width() - a < 200 ? this.dialog_odds.removeClass("hide").css({
            left: a - 180,
            top: t
        }) : this.dialog_odds.removeClass("hide").css({
            left: a,
            top: t
        }), this.dialog_odds
    }, t.prototype.doSave = function(t) {
        var a = $(t).serialize();
        t.btn_submit_holdsell.disabled = !0, G.post({
            url: "/SettingSell/UpdateOneSettingSell",
            data: a,
            success: function(t) {
                1 == t.Status ? $.alert('补货设定保存成功!<br/><p class="red">' + t.Data + "</p>") : $.alert("补货设定保存失败!" + t.Data)
            },
            complete: function() {
                t.btn_submit_holdsell.disabled = !1
            }
        })
    }, t.prototype.destroy = function() {
        this.timer && clearInterval(this.timer)
    }, t
});
define("Monitor/handicap-time", [], function() {
    function i(i) {
        this.d = $(i), this.audiotype = G.audio, this.remindtime = G.remindtime;
        try {
            this.audio = window.Audio ? new Audio : null
        } catch (t) {
            this.audio = null
        }
        null == this.audio && $(".bd-sound").html(""), this.parent = this.d.data("parent"), this.timer = null, this.timer_loop = null, this.timespan = i.getAttribute("timespan") ? +i.getAttribute("timespan") : 10, this.CloseTime = 0, this.DrawTime = 0, this.data = i.json.Data
    }
    return i.prototype.init = function() {
        var e = this;
        this.second = $("#second"), this.$CloseTime = $("#CloseTime"), this.$DrawTime = $("#DrawTime"), this.sel_timespan = $("#sel_timespan").on("change", function() {
            "-1" === this.value ? $(".liability-refresh").hide() : $(".liability-refresh").show(), e.timespan = +this.value, "monitor" === e.parent ? G.monitor_timespan = e.timespan : "liability" === e.parent && (G.liability_timespan = e.timespan), e.loop()
        }).val(this.timespan), "-1" === $("#sel_timespan").val() && $(".liability-refresh").hide(), this.d.on("click", function(i) {
            i.stopPropagation()
        }), this.$remindtime = $("#remindtime").on("change", function() {
            e.remindtime = this.value
        }).val(G.remindtime), this.d.on("click", ".fn-opensound", function() {
            e.doAudioSetting(this)
        }), this.sound = $("#sound"), this.sound.on("click", ".fn-close", function() {
            e.close()
        }), this.sound.on("click", ".ico-audio", function() {
            e.playAudio(this.getAttribute("value"))
        }), this.sound.on("click", ".fn-update", function() {
            G.audio = e.audiotype, G.util.setCookie("audio", G.audio), G.remindtime = e.remindtime, G.util.setCookie("remindtime", G.remindtime), e.close()
        }), this.$audio = $("input:radio", this.sound).each(function() {
            this.value == G.audio && (this.checked = !0), $(this).on("change", function() {
                e.audiotype = this.value
            })
        }), doc.on("updateTimespan.handicaptime", function(i, t) {
            e.timespan = t, e.loop()
        }), doc.on("updateOpenTime.handicaptime", function(i, t) {
            e.getPeriodInfo(t)
        }), doc.on("loop.handicaptime", function(i, t) {
            e.loop(t || 0)
        }), doc.on("stopPolling.handicaptime", function() {
            e.stop_polling = !0, clearTimeout(e.timer_loop)
        }), this.getPeriodInfo(this.data), this.loop()
    }, i.prototype.loop = function(i) {
        var t, e;
        this.stop_polling || (t = this, e = i != undefined ? i : this.timespan, this.timer_loop && clearTimeout(this.timer_loop), t.second.html(-1 == e ? "" : e), 0 == e ? (doc.triggerHandler("refresh"), e = this.timespan, this.loop(e)) : this.timer_loop = setTimeout(function() {
            e--, t.loop(e)
        }, 1e3))
    }, i.prototype.doAudioSetting = function(i) {
        $(i).offset();
        this.sound.removeClass("hide")
    }, i.prototype.getPeriodInfo = function(i) {
        var t = this;
        this.CloseTime = parseInt(i.MainData.CurrentPeriod.CloseCountDown), this.DrawTime = parseInt(i.MainData.CurrentPeriod.DrawCountDown), this.CloseTime < 0 ? t.$CloseTime.html("已封盘") : t.$CloseTime.html(G.util.formatSecond(this.CloseTime, 2)), 0 <= this.DrawTime && t.$DrawTime.html(G.util.formatSecond(this.DrawTime, 3600 <= this.DrawTime ? 1 : 2)), t.looptime()
    }, i.prototype.looptime = function() {
        var i = this;
        this.timer && clearInterval(this.timer), this.stop_polling || (this.timer = setInterval(function() {
            0 < i.CloseTime && i.CloseTime--, 0 < i.DrawTime && i.DrawTime--, i.CloseTime < 0 ? (i.$CloseTime.html("已封盘"), doc.triggerHandler("updatestatus")) : i.$CloseTime.html(G.util.formatSecond(i.CloseTime, 2)), i.CloseTime == G.remindtime && i.playAudio(G.audio), 0 <= i.DrawTime ? i.$DrawTime.html(G.util.formatSecond(i.DrawTime, 3600 <= i.DrawTime ? 1 : 2)) : i.$DrawTime.html("")
        }, 1e3))
    }, i.prototype.playAudio = function(i) {
        this.audio && 0 != i && (this.audio.pause(), this.audio.src = "/Images/Default/alert_audio_" + i + ".mp3", this.audio.play())
    }, i.prototype.close = function() {
        this.sound.addClass("hide")
    }, i.prototype.destroy = function() {
        this.stop_polling = !0, this.timer && clearInterval(this.timer), this.timer_loop && clearTimeout(this.timer_loop)
    }, i
});
define("Monitor/sell", [], function() {
    function e(e) {
        this.d = $(e), this.id = e.id
    }
    return e.prototype.init = function() {
        var n = this;
        switch (n.d.find(".doSell").first().prop("checked", !0), this.d.on("click", ".fn-close", function() {
                $.close(n.INDEX)
            }), this.form = $("form", this.d), this.form.validate({
                submitHandler: function(e) {
                    n.doSave(e)
                }
            }), this.action = {
                monitor_sell: "/Monitor/ProxySellHoldMoney",
                monitor_company_sell: "/Monitor/CompanySellHoldMoney"
            }, this.id) {
            case "monitor_sell":
                this.setMoney = 0, this.d.on("change", "[name=sellMoney]", function() {
                    n.setMoney = this.value
                }), this.tpl_bd = $("#tbody", this.d), this.tpl_list = $("#tpl_sell_option").html(), this.handicap = $("[name=HandicapId]", this.d), this.handicapId = this.handicap.val(), this.d.on("change", "[name=HandicapId]", function() {
                    n.handicapId = this.value;
                    var e = $.extend(n.d[0].json.Param, {
                        handicapId: n.handicapId,
                        setMoney: n.setMoney
                    });
                    loadModule({
                        bd: n.tpl_bd,
                        html: n.tpl_list,
                        module: "monitor",
                        json: "sellbet",
                        param: e
                    })
                });
                break;
            case "monitor_company_sell":
                this.sellMoney = $("#SellMoney"), this.tbody = $("#tbody", this.d), this.tpl_list = $("#tpl_list", this.d).html(), this.d.on("change", "[name=MemberId]", function() {
                    var e = $(this).closest("tr"),
                        t = this.value;
                    n.getSellMember(e, t)
                })
        }
    }, e.prototype.getSellMember = function(n, a) {
        var o = this;
        G.get({
            url: "/Monitor/GetSellMember/",
            data: {
                betNo: o.d[0].json.Param.betNo,
                sellCompanyId: n.find("[name=SellCompanyId]").val(),
                sellSubCompanyId: n.find("[name=SellSubCompanyId]").val(),
                memberId: a
            },
            success: function(e) {
                var t;
                o.d && (t = n.index(), o.d[0].json.Data.SellCompanyData[t].selectedMember = {
                    Id: a,
                    Handicap: e.Data.HandicapName,
                    WaterRate: e.Data.WaterRate,
                    Odds: e.Data.Odds
                }, e.Data.SellMoney && o.sellMoney.val(e.Data.SellMoney), n.find("td:eq(2)").html(e.Data.HandicapName), n.find("td:eq(3)").html(e.Data.WaterRate + "%"), n.find("td:eq(4)").html(e.Data.Odds))
            }
        })
    }, e.prototype.doSave = function(e) {
        var t = this,
            n = this.beforeSend();
        e.btn_submit_sell.disabled = !0, G.post({
            url: this.action[this.id],
            data: n,
            success: function() {
                $.close(t.INDEX), doc.triggerHandler("loop"), $.alert("补货请求已送出!")
            },
            business: function(e) {
                $.alert(e), 0 === this.data.sellMode && (e = t.form.find(".doSell:checked").closest("tr"), t.getSellMember(e, n.memberId))
            },
            complete: function() {
                e.btn_submit_sell.disabled = !1
            }
        })
    }, e.prototype.beforeSend = function() {
        switch (this.id) {
            case "monitor_sell":
                return $.unparam(this.form.serialize());
            case "monitor_company_sell":
                var e = $(".doSell:checked", this.d),
                    e = (e.val(), e.parents("tr")),
                    t = {
                        PeriodNo: $("#PeriodId").text(),
                        SellMoney: this.form[0].SellMoney.value
                    };
                return $("input", e).each(function() {
                    t[this.name] = this.value
                }), t
        }
    }, e
});
define("Monitor/betlist", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json, this.timespan = 3
    }
    return t.prototype.init = function() {
        var i = this;
        this.bd = $("#betlist_tbody"), this.tpl_list = $("#tpl_betlist_list").html(), this.$CountDown = $(".second", this.d), this.form = $("form", this.d), this.item = $(".item", this.d).click(function() {
            0 == this.value && i.item.prop("checked", this.checked)
        }), this.page_betlist = $("#page_betlist").pagination({
            data: {
                recordCount: this.json.Data.Condition.RecordCount,
                pageCount: this.json.Data.Condition.PageCount
            },
            done: G.util.debounce(function(t, o) {
                i.form[0].pageindex.value = t, i.form[0].pagesize.value = o, i.loop(0)
            })
        }), this.d.on("click", ".fn-refresh", function() {
            i.loop()
        }), this.d.on("change", ".sel_timespan", function() {
            i.timespan = +this.value, i.loop()
        }), this.d.on("keydown", "[name=betMoney]", function(t) {
            return G.util.key_digit(t)
        }), this.loop()
    }, t.prototype.loop = function(t) {
        t && 0 !== t || this.doRefresh(), this.timer_loop && clearTimeout(this.timer_loop);
        var o = this,
            i = t || this.timespan;
        this.$CountDown.html(i), this.timer_loop = setTimeout(function() {
            i--, o.loop(i)
        }, 1e3)
    }, t.prototype.doRefresh = function() {
        var o = this,
            t = $.unparam(this.form.serialize());
        t.GameIds = $.map(this.item.filter(":checked"), function(t) {
            return t.value
        }).join().replace(/^0,/, ""), /^\d+$/.test(t.betMoney) || (t.betMoney = ""), t.IsRefresh = 1, loadModule({
            html: this.tpl_list,
            json: "/Monitor/GetRealBetList",
            param: t,
            bd: this.bd,
            jsonSuccess: function(t) {
                o.form[0].pageindex.value = t.Data.Condition.PageIndex, o.page_betlist.pagination({
                    data: {
                        pageIndex: t.Data.Condition.PageIndex,
                        recordCount: t.Data.Condition.RecordCount,
                        pageCount: t.Data.Condition.PageCount
                    }
                })
            }
        })
    }, t.prototype.destroy = function() {
        this.timer_loop && clearTimeout(this.timer_loop)
    }, t
});
define("Monitor/tiaopei", [], function() {
    function e(e) {
        this.d = $(e), this.id = e.id
    }
    return e.prototype.init = function() {
        var t = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                t.doSave(e)
            }
        }), this.tpl_deleteAll = $("#tpl_tiaopei-deleteAll").html(), this.d.on("change", ".fn-doRefresh", function() {
            $(this).attr("val", this.value), t.doRefresh()
        }), this.d.on("change", "#game_list", function() {
            location.href = location.origin + SESSIONID + "/Monitor/QuickOddsSwitchGame?GameId=" + this.value + "&Path=!monitor.tiaopei%3Fpopup%3D1%26showNotice%3D0%26subcompanyid%3D" + $("#subCompanyId").attr("val")
        }), this.d.on("click", ".delta ", function(e) {
            e.stopPropagation();
            e = $(this).parent().find(".delta-dropdown"), e = $(e).hasClass("hide");
            $(".delta-dropdown").addClass("hide"), e && $(this).parent().find(".delta-dropdown").toggleClass("hide")
        }), this.d.on("click", ".delta-dropdown div", function() {
            var e = $(this).attr("value");
            $(this).parent().parent().find(".delta").val(e)
        }), $("html").on("click", function() {
            $(".delta-dropdown").addClass("hide")
        }), this.d.on("click", ".fn-reload", function() {
            t.doRefresh()
        }), this.d.on("click", ".fn-quick-select", function(e) {
            $(this).toggleClass("quick-selected");
            var t = $(this).hasClass("quick-selected"),
                d = $(this).attr("type"),
                s = $(this).attr("value");
            t ? $("." + d + " .betItem-" + s).addClass("selected") : $("." + d + " .betItem-" + s).removeClass("selected")
        }), this.d.on("click", ".fn-item-select", function() {
            $(this).toggleClass("selected")
        }), this.d.on("click", ".fn-doubleitem-select", function() {
            var e = $(this).attr("doubletypeid");
            selectedFlag = $(this).hasClass("selected"), $('td[doubletypeid="' + e + '"]').removeClass("selected"), selectedFlag || $(this).addClass("selected")
        }), this.d.on("click", ".fn-odds", function() {
            t.updateOddsByItems(this)
        }), this.d.on("click", ".fn-doubleodds", function() {
            t.updateDoubleOdds(this)
        }), this.d.on("click", ".fn-multiodds", function() {
            t.updateMultiOdds(this)
        }), this.d.on("click", ".fn-reset", function() {
            $("input[type='checkbox']").prop("checked", !1), $(".item.selected").removeClass("selected"), $(".quick-selected").removeClass("quick-selected"), $(".delta").val("0.0000")
        }), this.d.on("click", ".fn-delete", function() {
            t.doClearQuickOdds()
        })
    }, e.prototype.doRefresh = function() {
        var e = "#!monitor.tiaopei?popup=1";
        e += "&subcompanyid=" + $("#subCompanyId").val(), G.util.setHash(e)
    }, e.prototype.updateOddsByItems = function(t) {
        var e = $(t).attr("betgroup"),
            d = $(t).attr("_type"),
            s = $(t).attr("name"),
            a = $("." + d + " .selected.betItem-" + e),
            d = $.trim($("." + d + " .odds-delta-" + e).val()),
            e = $("#subCompanyId").val();
        if (!/^\d+(\.\d+)?$/.test(d)) return $.alert("请输入大于0的数"), !1;
        if (0 == d) return $.alert("请选择赔率"), !1;
        if (a.length < 1) return $.alert("请选择投注项"), !1;
        d = 1 == s ? d : -1 * d;
        var i = [],
            s = [];
        $.each(a, function() {
            i.push($(this).attr("betNo"))
        }), JSON.stringify(i), i.length && (d = {
            DiffOdds: d,
            BetNos: i
        }, s.push(d)), t.disabled || (t.disabled = !0, G.post({
            url: "/Monitor/UpdateMultiOdds/",
            data: {
                Data: JSON.stringify({
                    subCompanyId: e,
                    MultiData: s,
                    DoubleData: []
                })
            },
            success: function(e) {
                var t = window.opener;
                null != t && t.doc.triggerHandler("loop"), $("#changeOddsMessage").is(":animated") && $("#changeOddsMessage").stop(!0, !0), $("#changeOddsMessage").show(300).delay(800).fadeOut(300)
            },
            complete: function(e) {
                t.disabled = !1
            }
        }))
    }, e.prototype.updateDoubleOdds = function(t) {
        var e = $(t).attr("betgroup"),
            d = $(t).attr("_type"),
            s = $(t).attr("name"),
            a = $("." + d + " .selected.double-betItem-" + e),
            i = $.trim($("." + d + " .double-odds-delta-" + e).val()),
            d = $("#subCompanyId").val();
        if (!/^\d+(\.\d+)?$/.test(i)) return $.alert("请输入大于0的数"), !1;
        if (0 == i) return $.alert("请选择赔率"), !1;
        if (a.length < 1) return $.alert("请选择投注项"), !1;
        i = 1 == s ? i : -1 * i;
        e = $(a).attr("doubletypeid"), s = 1 == $(".double-betItem-" + e + ".selected").attr("doubletype"), a = 0 == $(".double-betItem-" + e + ".selected").attr("doubletype");
        t.disabled || (t.disabled = !0, G.post({
            url: "/Monitor/UpdateMultiOdds/",
            data: {
                Data: JSON.stringify({
                    subCompanyId: d,
                    MultiData: [],
                    DoubleData: [{
                        DoubleTypeId: e,
                        DiffOdds: i,
                        IsForward: s,
                        IsReverse: a
                    }]
                })
            },
            success: function(e) {
                var t = window.opener;
                $("#changeOddsMessage").is(":animated") && $("#changeOddsMessage").stop(!0, !0), $("#changeOddsMessage").show(300).delay(800).fadeOut(300), null != t && t.doc.triggerHandler("loop")
            },
            complete: function(e) {
                t.disabled = !1
            }
        }))
    }, e.prototype.updateMultiOdds = function(t) {
        var e = $("#subCompanyId").val(),
            a = $(t).attr("_type"),
            i = $(t).attr("name"),
            d = $("." + a + " .single-delta"),
            s = $("." + a + " .double-delta"),
            l = [],
            o = [],
            r = $(t).attr("position"),
            n = !1;
        $.each(d, function() {
            var e, t, d = "top" == r || "down" == r ? $.trim($(this).val()) : $.trim($("." + a + " .fullodds-delta").val()),
                s = $(this).attr("betgroup");
            if (!/^\d+(\.\d+)?$/.test(d)) return $.alert("请输入大于0的数"), !(n = !0);
            0 != d && (e = $("." + a + " .selected.betItem-" + s), d = 1 == i ? d : -1 * d, t = [], s = [], $.each(e, function() {
                t.push($(this).attr("betNo"))
            }), t.length && (s = {
                DiffOdds: d,
                BetNos: t
            }, l.push(s)))
        }), $.each(s, function() {
            var e, t, d = "top" == r || "down" == r ? $.trim($(this).val()) : $.trim($("." + a + " .fullodds-delta").val()),
                s = $(this).attr("betgroup");
            if (!/^\d+(\.\d+)?$/.test(d)) return $.alert("请输入大于0的数"), !(n = !0);
            0 != d && (e = $("." + a + " .selected.double-betItem-" + s), d = 1 == i ? d : -1 * d, t = [], e = $(e).attr("doubletypeid"), t = {
                DoubleTypeId: s,
                IsForward: 1 == $(".double-betItem-" + e + ".selected").attr("doubletype"),
                IsReverse: 0 == $(".double-betItem-" + e + ".selected").attr("doubletype"),
                DiffOdds: d
            }, o.push(t))
        }), t.disabled || n || (t.disabled = !0, G.post({
            url: "/Monitor/UpdateMultiOdds/",
            data: {
                Data: JSON.stringify({
                    subCompanyId: e,
                    MultiData: l,
                    DoubleData: o
                })
            },
            success: function(e) {
                var t = window.opener;
                $("#changeOddsMessage").is(":animated") && $("#changeOddsMessage").stop(!0, !0), $("#changeOddsMessage").show(300).delay(800).fadeOut(300), null != t && t.doc.triggerHandler("loop")
            },
            complete: function(e) {
                t.disabled = !1
            }
        }))
    }, e.prototype.doSave = function() {
        var e = [],
            t = [],
            d = {},
            s = {};
        $.each($(".openDrop .single-item.selected"), function() {
            e.push($(this).attr("betno"))
        }), $.each($(".drawDrop .single-item.selected"), function() {
            t.push($(this).attr("betno"))
        }), $.each($(".openDrop .single-delta"), function() {
            var e = $(this).attr("betgroup"),
                t = $.trim($(this).val()) || 0;
            d[e] = t
        }), $.each($(".drawDrop .single-delta"), function() {
            var e = $(this).attr("betgroup"),
                t = $.trim($(this).val()) || 0;
            s[e] = t
        });
        var a = {
            MemberId: subCompanyId = $("#subCompanyId").val(),
            OpenSelectedBetNo: e,
            DrawSelectedBetNo: t,
            OpenPartOdds: d,
            DrawPartOdds: s,
            IsOpenDrop: $("#IsOpenDrop").prop("checked") ? 1 : 0,
            IsDrawDrop: $("#IsDrawDrop").prop("checked") ? 1 : 0,
            IsBigSmallForward: $("#IsBigSmallForward").hasClass("selected") ? 1 : 0,
            IsBigSmallReverse: $("#IsBigSmallReverse").hasClass("selected") ? 1 : 0,
            BigSmallDiffOdds: $.trim($("#IsBigSmallOdds").val()) || 0,
            IsOddEvenForward: $("#IsOddEvenForward").hasClass("selected") ? 1 : 0,
            IsOddEvenReverse: $("#IsOddEvenReverse").hasClass("selected") ? 1 : 0,
            OddEvenDiffOdds: $.trim($("#IsOddEvenOdds").val()) || 0,
            IsDragonTigerForward: $("#IsDragonTigerForward").hasClass("selected") ? 1 : 0,
            IsDragonTigerReverse: $("#IsDragonTigerReverse").hasClass("selected") ? 1 : 0,
            DragonTigerDiffOdds: $.trim($("#IsDragonTigerOdds").val()) || 0,
            IsTailBigSmallForward: $("#IsTailBigSmallForward").hasClass("selected") ? 1 : 0,
            IsTailBigSmallReverse: $("#IsTailBigSmallReverse").hasClass("selected") ? 1 : 0,
            TailBigSmallDiffOdds: $.trim($("#IsTailBigSmallOdds").val()) || 0,
            IsSumOddEvenForward: $("#IsSumOddEvenForward").hasClass("selected") ? 1 : 0,
            IsSumOddEvenReverse: $("#IsSumOddEvenReverse").hasClass("selected") ? 1 : 0,
            SumOddEvenDiffOdds: $.trim($("#IsSumOddEvenOdds").val()) || 0,
            OpenAllDiffOdds: $.trim($("#OpenOdds").val()) || 0,
            DrawAllDiffOdds: $.trim($("#DrawOdds").val()) || 0
        };
        G.post({
            url: "/Monitor/UpdateQuickOdds/",
            data: {
                Data: JSON.stringify(a)
            },
            success: function(e) {
                $.alert("保存成功")
            }
        })
    }, e.prototype.doClearQuickOdds = function() {
        G.post({
            url: "/Monitor/ClearQuickOdds/",
            data: {
                subCompanyIds: $("#subCompanyId").val()
            },
            success: function(e) {
                $.alert("删除成功"), G.util.reload()
            }
        })
    }, e
});
define("Info/info", [], function() {
    function i(i) {
        this.d = $(i)
    }
    return i.prototype.init = function() {
        var t = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(i) {
                t.do_save(i)
            }
        })
    }, i
});
define("OddsChange/oddschange", [], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype.init = function() {
        var t = this;
        this.tbody = $("#tbody"), this.get_data(), setInterval(function() {
            t.get_data()
        }, 1e4), setInterval(function() {
            "" != $.trim(t.tbody.text()) && t.tbody.animate({
                top: "-=19px"
            }, function() {
                parseInt(t.tbody.css("top")) == -t.tbody.height() / 2 && t.tbody.css("top", 0)
            })
        }, 3e3)
    }, t.prototype.get_data = function() {
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Monitor/GetLatestOddsChanged",
            bd: this.tbody,
            jsonSucccess: function() {
                _this.tbody.css("top", 0)
            }
        })
    }, t
});
define("OddsLog/oddslog", ["jquery-calendar"], function() {
    function e(e) {
        this.d = $(e), this.id = e.id, this.pagesize = null, this.subsompany_odds_column = {
            1: {
                CreatedTimeString: !0,
                PeriodNo: !0,
                HandicapBelong: !0,
                OperatorAccount: !0,
                HandicapName: !0,
                BetNoName: !0,
                BeforeValue: !0,
                AfterValue: !0,
                ChangeValue: !0
            },
            2: {
                CreatedTimeString: !0,
                PeriodNo: !0,
                HandicapBelong: !0,
                OperatorAccount: !0,
                HandicapName: !0,
                BetNoName: !0,
                ChangeValue: !0
            }
        } [Global.Level]
    }
    return e.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                a.doSave()
            }
        }), this.thead = $("#thead"), this.container = $("#LogContainer"), this.tpl_header = $("#tpl_header").html(), this.tpl_list = $("#tpl_list").html(), this.bd_periods = $("#PeriodId"), this.bd_marketType = $("#MarketType"), this.tpl_periods = $("#tpl_periods").html(), this.tpl_marketType = $("#tpl_marketType").html(), this.tpl_categoryType = $("#tpl_categoryType").html(), this.pager = $("#pager").pagination({
            data: {
                pageCount: 0,
                recordCount: 0
            },
            done: function(e, t) {
                a.pagesize = t, a.doSave({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.periodId = $("#PeriodId"), this.recordType = $("#RecordType").val(), this.getPeriodURL = "/SystemLog/GetDataPeriods/", this.recordURLs = ["", "/SystemLog/GetOddsChangeData/", "/SystemLog/GetPauseChangeData/", "/SystemLog/GetAccountLog/", "/SystemLog/GetOpenChangeData/", "/SystemLog/GetResultChangeData/", "/SystemLog/GetSystemSettingData/", "/SystemLog/GetSellSettingData/", "/SystemLog/GetSellOperateData/", "/SystemLog/GetBonusSettingData/", "/systemLog/GetSubCompanyAdjustOddsData"], this.marketTypeURLs = ["/SystemLog/GetPlayTypes/", "/SystemLog/GetCategoryPlayTypes/"], this.display = [{}, {
            CreatedTimeString: !0,
            PeriodNo: !0,
            HandicapBelong: !0,
            OperatorAccount: !0,
            BetNoName: !0,
            PackageName: !0,
            HandicapName: !0,
            ChangeValue: !0,
            BeforeValue: !0,
            AfterValue: !0
        }, {
            CompanyName: !0,
            CreatedTimeString: !0,
            PeriodNo: !0,
            OperatorAccount: !0,
            CreatedAccount: !0,
            BetNoName: !0,
            BeforeValue: !0,
            AfterValue: !0
        }, {
            CompanyName: !0,
            CreatedTimeString: !0,
            OperatorAccount: !0,
            MemberAccount: !0,
            MemberLevel: !0,
            Description: !0,
            BeforeValue: !0,
            AfterValue: !0
        }, {
            CreatedTimeString: !0,
            PeriodNo: !0,
            OperatorAccount: !0,
            BeforeValue: !0,
            AfterValue: !0
        }, {
            CreatedTimeString: !0,
            PeriodNo: !0,
            OperatorAccount: !0,
            OperatorName: !0,
            BeforeValue: !0,
            AfterValue: !0
        }, {
            CreatedTimeString: !0,
            MemberAccount: !0,
            OperatorAccount: !0,
            SettingTypeId: !0,
            Description: !0,
            CategoryName: !0,
            BeforeValue: !0,
            AfterValue: !0
        }, {
            CreatedTimeString: !0,
            OperatorAccount: !0,
            MemberAccount: !0,
            CreatedAccount: !0,
            Description: !0,
            BeforeValue: !0,
            AfterValue: !0
        }, {
            CreatedTimeString: !0,
            PeriodNo: !0,
            OperatorAccount: !0,
            OperateIp: !0,
            OperateStatus: !0,
            SellMember: !0,
            SerialNo: !0,
            CategoryName: !0,
            BetNoName: !0,
            BeforeValue: !0,
            AfterValue: !0
        }, {
            CreatedTimeString: !0,
            OperatorAccount: !0,
            SettingTypeId: !0,
            Description: !0,
            CategoryName: !0,
            BeforeValue: !0,
            AfterValue: !0,
            SubCompany: !0
        }, this.subsompany_odds_column], this.$date = !0 === this.display[this.recordType].PeriodId ? $("#Date", this.d).val((new Date).toJSON().substr(0, 10)) : $("#Date", this.d).val(G.util.now()), this.$date.calendar({
            done: function() {
                a.updatePeriodList()
            }
        }), this.d.on("change", "#RecordType", function() {
            a.recordType = this.value, a.changeRecordType()
        }), this.sysSettingType = 1, this.d.on("change", "#PeriodId, #SysSettingTypeId, #MarketType", function() {
            "SysSettingTypeId" === this.id && (a.sysSettingType = this.value), a.doSave()
        }), doc.on("datechange.oddslog", function() {
            var e = a.$date.val().replace(/\-/g, "/");
            new Date(e) <= new Date ? a.updatePeriodList() : (a.$date.val(G.util.now()), $.alert("操作日期不能超过今天"))
        }), this.getSettingTypes(), this.getMarketType(), this.getAdjustOddsSubCompany(), this.changeRecordType()
    }, e.prototype.getAdjustOddsSubCompany = function() {
        $("#SubCompanyId").length && loadModule({
            html: $("#tpl_subcompanylist").html(),
            json: "/systemLog/GetAllowAdjustOddsSubcompany",
            bd: $("#SubCompanyId"),
            async: !1
        })
    }, e.prototype.getSettingTypes = function() {
        loadModule({
            html: $("#tpl_SysSettingTypeId").html(),
            json: "/SystemLog/GetSystemSettingTypes",
            bd: $("#SysSettingTypeId"),
            async: !1
        })
    }, e.prototype.getMarketType = function() {
        loadModule({
            html: $("#tpl_marketType").html(),
            json: "/SystemLog/GetPlayTypes",
            bd: $("#MarketType"),
            async: !1
        })
    }, e.prototype.updatePeriodList = function() {
        var e = this;
        loadModule({
            bd: this.bd_periods,
            html: this.tpl_periods,
            json: this.getPeriodURL,
            param: {
                Date: this.$date.val()
            },
            renderSuccess: function() {
                e.form && e.doSave()
            }
        })
    }, e.prototype.updateMarketTypeList = function() {
        var e = "";
        8 == this.recordType ? (e = this.marketTypeURLs[1], $("#MarketType").attr("name", "MarketCategoryType")) : (e = this.marketTypeURLs[0], $("#MarketType").attr("name", "MarketType")), $("#MarketType").val(0), loadModule({
            html: 8 == this.recordType ? this.tpl_categoryType : this.tpl_marketType,
            json: e,
            bd: this.bd_marketType,
            async: !1
        })
    }, e.prototype.changeRecordType = function() {
        this.$date = !0 === this.display[this.recordType].PeriodId ? $("#Date", this.d).val((new Date).toJSON().substr(0, 10)) : $("#Date", this.d).val(G.util.now()), this.changeSearchOptions(), this.updateMarketTypeList(), this.updatePeriodList()
    }, e.prototype.changeSearchOptions = function() {
        var a = [
            ["Date", "PeriodId", "SysSettingTypeId", "MarketType", "SubCompanyId"],
            [1, 1, 0, 1, 0],
            [1, 1, 0, 1, 0],
            [1, 0, 0, 0, 0],
            [1, 1, 0, 0, 0],
            [1, 1, 0, 0, 0],
            [1, 0, 1, 0, 0],
            [1, 0, 0, 0, 0],
            [1, 1, 0, 1, 0],
            [1, 0, 0, 0, 0],
            [1, 1, 0, 1, 1]
        ][this.recordType];
        $(["#Date", "#PeriodId", "#SysSettingTypeId", "#MarketType", "#SubCompanyId"]).each(function(e, t) {
            $(t).parent()[a[e] ? "show" : "hide"]()
        })
    }, e.prototype.doSave = function(e) {
        var t = this,
            a = $.unparam(this.form.serialize()),
            o = this.recordType,
            r = this.sysSettingType;
        "6" === o && "8" === r && (o = 7), "9" === o && (o = 6, a.SystemSettingTypeId = 11), a.pagesize = this.pagesize, a = $.extend(a, e), loadModule({
            html: this.tpl_header,
            json: this.recordURLs[o],
            param: a,
            bd: this.container,
            jsonSuccess: function(e) {
                return t.pager.pagination({
                    data: {
                        pageIndex: e.Data.PageIndex,
                        recordCount: e.Data.RecordCount,
                        pageCount: e.Data.PageCount
                    }
                }), t.form ? (e.Presenter = {
                    Display: t.display[o],
                    URL: t.recordURLs[o],
                    RecordType: o
                }, "2" === t.recordType && (e.Presenter.formatter = "interpretePauseStatus", t.interpretePauseStatus(e)), e) : {
                    isCanceled: !0
                }
            }
        })
    }, e.prototype.interpretePauseStatus = function(e) {
        return $.each(e.Data.Details, function(e, t) {
            t.AfterValue = 1 === t.AfterValue ? "停押" : "有效", t.BeforeValue = 1 === t.BeforeValue ? "停押" : "有效"
        }), e
    }, e
});
define("Report/packagelist", [], function() {
    function a(a) {
        this.d = $(a), this.dom = {}, this.id = a.id, this.json = a.json, this.data = a.json.Data, this.param = a.json.Param
    }
    return a.prototype.init = function() {
        var e = this;
        this.pageForm = $("#pageForm", this.d), this.tpl_refresh = $("#tpl_refresh").html(), this.dom.tbody = $("#tbody"), this.pager = $("#paging").pagination({
            data: {
                pageIndex: this.json.Data.PageIndex,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize
            },
            done: function(a, t) {
                e.get_pagedata(a, t)
            }
        }), this.d.on("click", "#btn-print", function() {
            var t = [];
            $("#tbody tr.list").each(function(a) {
                t.push(this.id)
            }), $("#print-area").printArea()
        })
    }, a.prototype.get_pagedata = function(a, t) {
        var e = this;
        this.pageForm[0].PageIndex.value = a, this.pageForm[0].PageSize.value = t;
        t = $.extend({}, e.param, $.unparam(e.pageForm.serialize()));
        loadModule({
            html: this.tpl_refresh,
            json: "/App/GetPackageBets",
            param: t,
            bd: this.dom.tbody,
            jsonSuccess: function(a) {
                return e.pager.pagination({
                    data: {
                        pageIndex: a.Data.PageIndex,
                        recordCount: a.Data.RecordCount,
                        pageCount: a.Data.PageCount,
                        pageSize: e.param.PageSize
                    }
                }), e.pageForm[0].PageIndex.value = a.Data.PageIndex, a
            }
        })
    }, a
});
define("Report/report", ["jquery-calendar"], function() {
    function e(e) {
        this.d = $(e), this.id = e.id, this.json = e.json, this.param = this.json.Param, this.pagesize = null
    }
    return e.prototype.init = function() {
        var a = this;
        this.gameIds_hf = "", this.gameIds_six = "", this.parent_periodNo = this.param.periodNo, this.datepicker = $(".datepicker", this.d).calendar({
            done: function(e) {
                $("#periodNo").html('<option value="0">全部</option>'), a.get_period()
            }
        }).val(this.now()), this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                a.do_save(e)
            }
        }), null == this.param.gameIds && this.get_game_checklist(), this.game_list = $("#game_list").on("click", ".item", function() {
            "0" != this.getAttribute("id") && ($(this).addClass("active").siblings().removeClass("active"), "0" == a.parent_periodNo && (a.param.periodNo = "0"), a.get_data({
                pageindex: 1,
                pagesize: a.pagesize,
                gameId: this.id,
                periodNo: a.param.periodNo
            }))
        }), this.d.on("click", ".fn-view-report", function() {
            a.viewreport(this)
        }), this.d.on("click", ".fn-view-myhold", function() {
            a.viewmyhold(this)
        }), this.d.on("click", ".fn-view-ledger", function() {
            a.view_ledger(this)
        }), this.d.on("click", ".fn-view-contribution", function() {
            a.view_contribution(this)
        }), this.d.on("change", ".checkbox_game", function() {
            a.is_select_all()
        }), this.d.on("click", ".fn-date", function() {
            var t = this;
            a.datepicker.each(function(e) {
                this.value = a.get_date(t.name)[e]
            }), a.get_period()
        }), this.d.on("click", ".openPackageDetail", function() {
            var e = $(this).parent().attr("serialno"),
                t = $(this).parent().attr("packagecount"),
                t = {
                    GameId: $(this).parent().attr("gameid"),
                    PeriodNo: $(this).parent().attr("periodno"),
                    SerialNo: e,
                    PackageCount: t,
                    PageIndex: 1,
                    IsPrint: $(this).parent().attr("isprint"),
                    MemberId: $("input[name=MemberId]").val()
                };
            a.popUpOpenPackageDetail(t)
        }), this.d.on("click", ".fn-view-serial", function() {
            var e = JSON.parse(JSON.stringify(a.param));
            $.dialog({
                title: "玩法明细",
                width: "650px",
                html: $("#tpl_serial").html(),
                json: "/Report/GetReportBetDetailSerial",
                param: $.extend(e, $.unparam(this.name))
            })
        }), this.d.on("click", ".fn-toggle-hide", function() {
            a.d.toggleClass(this.name)
        }), this.d.on("click", ".fn-path-back", function() {
            var e = $("a", this.parentNode);
            e.last().length ? (a.param.gameId = "", "0" == a.parent_periodNo && (a.param.periodNo = "0"), delete a.param.reportResult, e.last().click()) : G.util.setHash("#!" + this.name)
        }), this.reportresult = $("#reportresult").change(function() {
            a.get_data({
                reportResult: this.value,
                pageindex: 1,
                pagesize: a.pagesize
            })
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize
            },
            done: function(e, t) {
                a.pagesize = t, a.get_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.summary_pager = $("#summary_pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize,
                pageIndex: this.json.Data.PageIndex
            },
            done: function(e, t) {
                a.pagesize = t, a.get_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.ledger_summary_pager = $("#ledger_summary_pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize,
                pageIndex: this.json.Data.PageIndex
            },
            done: function(e, t) {
                a.pagesize = t, a.get_ledger_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.myhold_pager = $("#myhold_pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize,
                pageIndex: this.json.Data.PageIndex
            },
            done: function(e, t) {
                a.pagesize = t, a.get_myhold_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.larger_pager = $("#larger_pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize,
                pageIndex: this.json.Data.PageIndex
            },
            done: function(e, t) {
                a.pagesize = t, a.get_larger_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.member_summary_pager = $("#member_summary_pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize,
                pageIndex: this.json.Data.PageIndex
            },
            done: function(e, t) {
                a.pagesize = t, a.get_member_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.contribution_pager = $("#contribution_pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize,
                pageIndex: this.json.Data.PageIndex
            },
            done: function(e, t) {
                a.pagesize = t, a.get_contribution_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.d.on("click", ".btn_select_all", function() {
            a.game_select_hf(!0), a.game_select_six(!0), a.game_select_seven(!0), a.get_period(), $(".btn_select_none").removeClass("btn"), $(".btn_select_all").addClass("btn"), $(".checkbox_all").prop("checked", !0), $(".checkbox_all_none").prop("checked", !1)
        }), this.d.on("click", ".btn_select_none", function() {
            a.game_select_hf(!1), a.game_select_six(!1), a.game_select_seven(!1), a.get_period(), $(".btn_select_none").addClass("btn"), $(".btn_select_all").removeClass("btn"), $(".checkbox_all").removeAttr("checked"), $(".checkbox_all_none").prop("checked", !0)
        }), this.d.on("click", "[balancegroup_all=1]", function() {
            this.checked && (a.game_select_hf(!0), a.get_period(), $("[balancegroup_all_none = 1]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=1]", function() {
            this.checked && (a.game_select_hf(!1), a.get_period(), $("[balancegroup_all = 1]").prop("checked", !1), $(".btn_select_all").removeClass("btn"), $(".reportType7").addClass("hide"))
        }), this.d.on("click", "[balancegroup_all=3]", function() {
            this.checked && (a.game_select_six(!0), a.get_period(), $("[balancegroup_all_none = 3]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=3]", function() {
            this.checked && (a.game_select_six(!1), a.get_period(), $("[balancegroup_all = 3]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=4]", function() {
            this.checked && (a.game_select_seven(!0), a.get_period(), $("[balancegroup_all_none = 4]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=4]", function() {
            this.checked && (a.game_select_seven(!1), a.get_period(), $("[balancegroup_all = 4]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        })
    }, e.prototype.get_period = function() {
        var e = $("[gameGroup=1]:checked").length + $("[gameGroup=3]:checked").length + $("[gameGroup=4]:checked").length,
            t = $.makeArray($(".checkbox_game:checked").map(function() {
                return this.value
            })).toString();
        $("#periodNo").length && 1 == e ? loadModule({
            html: $("#tpl_period").html(),
            json: "/Report/GetPeriodData",
            bd: $("#periodNo"),
            param: {
                Data: JSON.stringify({
                    startDate: this.form[0].startDate.value,
                    endDate: this.form[0].endDate.value,
                    gameId: t
                })
            }
        }) : $("#periodNo").html('<option value="0">全部</option>')
    }, e.prototype.viewreport = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            a = $.extend({}, this.param, t);
        a.pageindex = 1, a.pagesize = 30, 0 == t.childtype || 1 == t.childtype || 2 == t.childtype ? G.util.setHash("#!report.list?" + $.param(a)) : 3 == t.childtype ? G.util.setHash("#!report.detail?" + $.param(a) + "&RecordCount=" + e.getAttribute("recordcount")) : 5 == t.childtype ? (a.startDate = t.reportday, a.endDate = t.reportday, G.util.setHash("#!report.detail?" + $.param(a))) : 4 == t.childtype && G.util.setHash("#!report.member_summary?" + $.param(a))
    }, e.prototype.view_ledger = function(e) {
        var t = JSON.parse(e.getAttribute("param"));
        this.param.pageindex = 1, this.param.pagesize = 30;
        e = $.extend({}, this.param, t);
        0 < t.betno ? G.util.setHash("#!report.detail?" + $.param(e)) : 0 < t.ledgerlargerid ? G.util.setHash("#!report.larger|ledger?" + $.param(e)) : 3 < t.marketcategoryid && G.util.setHash("#!report.ledger?" + $.param(e))
    }, e.prototype.view_contribution = function(e) {
        e = JSON.parse(e.getAttribute("param")), e = $.extend({}, this.param, e);
        G.util.setHash("#!report.contribution?" + $.param(e))
    }, e.prototype.viewmyhold = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            e = $.extend({}, this.param, t);
        0 == t.childtype || 1 == t.childtype || 2 == t.childtype ? G.util.setHash("#!report.myhold|list?" + $.param(e)) : 3 == t.childtype ? G.util.setHash("#!report.detail?" + $.param(e)) : 5 == t.childtype ? (e.startDate = t.reportday, e.endDate = t.reportday, G.util.setHash("#!report.detail?" + $.param(e))) : 4 == t.childtype && G.util.setHash("#!report.member_summary?" + $.param(e))
    }, e.prototype.now = function(e) {
        var t = e || new Date;
        e == undefined && t.getHours() < 6 && (t = new Date(t.getTime() - 864e5));
        var a = t.getFullYear(),
            e = (e = t.getMonth() + 1) < 10 ? "0" + e : e,
            t = t.getDate();
        return a + "-" + e + "-" + (t = t < 10 ? "0" + t : t)
    }, e.prototype.get_date = function(e) {
        var t, a = 864e5,
            o = new Date;
        o.getHours() < 6 && (o = new Date(o.getTime() - a));
        var r = o.getFullYear(),
            n = o.getMonth(),
            i = o.getDay() || 7;
        return 1 == e ? [t = this.now(), t] : 2 == e ? [t = this.now(new Date(o.getTime() - a)), t] : 3 == e ? [t = this.now(new Date(o.getTime() - a * (i - 1))), this.now(new Date(o.getTime() + a * (7 - i)))] : 4 == e ? [t = this.now(new Date(o.getTime() - a * (i - 1 + 7))), this.now(new Date(o.getTime() - a * i))] : 5 == e ? [t = this.now(new Date(r, n, 1)), this.now(new Date(r, n + 1, 0))] : 6 == e ? [t = this.now(new Date(r, n - 1, 1)), this.now(new Date(r, n, 0))] : void 0
    }, e.prototype.do_save = function() {
        this.gameIds = $.makeArray($(".checkbox_game:checked").map(function() {
            return this.value
        })).toString();
        var e = this.form[0].reportType.value,
            t = "&start=" + this.form[0].startDate.value + "&end=" + this.form[0].endDate.value + "&gameIds=" + this.gameIds;
        0 == e ? G.util.setHash("#!report.list?" + this.form.serialize() + t) : 3 == e ? G.util.setHash("#!report.myhold|list?" + this.form.serialize() + t) : 7 == e ? G.util.setHash("#!report.contribution?" + this.form.serialize() + t) : G.util.setHash("#!report.ledger?" + this.form.serialize() + t)
    }, e.prototype.get_data = function(e) {
        var t = this;
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Report/GetReportBetDetail",
            param: $.extend(this.param, e),
            bd: $("#tbody"),
            jsonSuccess: function(e) {
                t.pager.pagination({
                    data: {
                        pageIndex: e.Data.PageIndex,
                        pageCount: e.Data.PageCount,
                        recordCount: e.Data.RecordCount
                    }
                })
            }
        })
    }, e.prototype.get_summary_data = function(e) {
        e = $.extend({}, this.param, e);
        G.util.setHash("#!report.list?" + $.param(e))
    }, e.prototype.get_ledger_summary_data = function(e) {
        e = $.extend({}, this.param, e);
        G.util.setHash("#!report.ledger?" + $.param(e))
    }, e.prototype.get_myhold_summary_data = function(e) {
        e = $.extend({}, this.param, e);
        G.util.setHash("#!report.myhold|list?" + $.param(e))
    }, e.prototype.get_member_summary_data = function(e) {
        e = $.extend({}, this.param, e);
        G.util.setHash("#!report.member_summary?" + $.param(e))
    }, e.prototype.get_larger_summary_data = function(e) {
        e = $.extend({}, this.param, e);
        G.util.setHash("#!report.larger|ledger?" + $.param(e))
    }, e.prototype.get_contribution_data = function(e) {
        e = $.extend({}, this.param, e);
        G.util.setHash("#!report.contribution?" + $.param(e))
    }, e.prototype.get_game_checklist = function() {
        var t = this;
        loadModule({
            html: $("#tpl_gamechecklist").html(),
            json: "/Report/GetCompanyGames",
            bd: $("#gamechecklist"),
            jsonSuccess: function(e) {
                var o = {};
                return $.each(e.Data, function(e, t) {
                    var a = t;
                    2500 <= t.GameId && t.GameId <= 2600 ? a.gameGroup = 4 : 2 == t.BalanceGroup ? a.gameGroup = 3 : a.gameGroup = t.BalanceGroup, o[t.gameGroup] || (o[t.gameGroup] = []), o[t.gameGroup].push(t)
                }), e.Data = {}, e.Data.Group = o, e.Data.gameGroupName = ["", "高频彩游戏", "", "六合彩游戏", "七星彩游戏"], e
            },
            renderSuccess: function(e) {
                t.gameIds = "";
                var a = $("[gameGroup=1]");
                $.each(a, function(e, t) {
                    a[e].checked = !0
                });
                var o = $("[gameGroup=3]");
                $.each(o, function(e, t) {
                    o[e].checked = !0
                });
                var r = $("[gameGroup=4]");
                $.each(r, function(e, t) {
                    r[e].checked = !0
                }), 0 == o.length && 0 == r.length && 0 < a.length ? $(".reportType2").removeClass("hide") : $(".reportType2").addClass("hide"), 0 == a.length && 0 == r.length && 0 < o.length ? $(".reportType6").removeClass("hide") : $(".reportType6").addClass("hide"), 0 == a.length && 0 == o.length && 0 < r.length ? $(".reportType7").removeClass("hide") : $(".reportType7").addClass("hide"), 0 == r.length && (0 < o.length || 0 < a.length) ? $(".reportType3").removeClass("hide") : $(".reportType3").addClass("hide"), t.get_period()
            }
        })
    }, e.prototype.game_select_hf = function(a) {
        var o = $("[gameGroup=1]"),
            e = $("[gameGroup=3]:checked"),
            t = $("[gameGroup=4]:checked"),
            r = 0;
        $.each(o, function(e, t) {
            1 == a && r++, o[e].checked = a
        }), 0 < t.length && e.length < 1 && r < 1 ? $(".reportType7").removeClass("hide") : 0 < e.length && t.length < 1 && r < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < r && e.length < 1 && t.length < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < t.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide")
    }, e.prototype.game_select_six = function(a) {
        var o = $("[gameGroup=3]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=4]:checked"),
            r = 0;
        $.each(o, function(e, t) {
            1 == a && r++, o[e].checked = a
        }), 0 < t.length && r < 1 && e.length < 1 ? $(".reportType7").removeClass("hide") : 0 < r && t.length < 1 && e.length < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < e.length && r < 1 && t.length < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < t.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide")
    }, e.prototype.game_select_seven = function(a) {
        var o = $("[gameGroup=4]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=3]:checked"),
            r = 0;
        $.each(o, function(e, t) {
            1 == a && r++, o[e].checked = a
        }), 0 < r && t.length < 1 && e.length < 1 ? $(".reportType7").removeClass("hide") : 0 < t.length && r < 1 && e.length < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < e.length && t.length < 1 && r < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < r ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide")
    }, e.prototype.is_select_all = function() {
        var e = $("[gameGroup=1]"),
            t = $("[gameGroup=3]"),
            a = $("[gameGroup=4]"),
            o = $("[gameGroup=1]:checked").length,
            r = $("[gameGroup=3]:checked").length,
            n = $("[gameGroup=4]:checked").length;
        o != e.length ? ($("[balancegroup_all=1]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != o && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=1]").prop("checked", !1)), 0 == o && $("[balancegroup_all_none=1]").prop("checked", !0)) : $("[balancegroup_all=1]").prop("checked", !0), r != t.length ? ($("[balancegroup_all=3]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != r && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1)), 0 == r && $("[balancegroup_all_none=3]").prop("checked", !0)) : ($("[balancegroup_all=3]").prop("checked", !0), 0 != r && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1))), n != a.length ? ($("[balancegroup_all=4]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != n && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=4]").prop("checked", !1)), 0 == n && $("[balancegroup_all_none=4]").prop("checked", !0)) : ($("[balancegroup_all=4]").prop("checked", !0), 0 != n && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=4]").prop("checked", !1))), 0 < n && r < 1 && o < 1 ? $(".reportType7").removeClass("hide") : 0 < r && n < 1 && o < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < o && r < 1 && n < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < n ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.get_period()
    }, e.prototype.destroy = function() {
        $(".date_selector").css("display", "none")
    }, e.prototype.popUpOpenPackageDetail = function(e) {
        var t = "#" + encodeURIComponent("!betpackagelist?show=1&popup=1&print=1&" + $.param(e)),
            e = "top=nInt,left=nInt,width=nInt,height=nInt,location=yes,menubar=no,resizable=yes,status=no,toolbar=no," + $.map({
                width: 1440,
                innerWidth: 1440,
                height: 600,
                scrollbars: "yes"
            }, function(e, t) {
                return t + "=" + e
            }).join(",");
        window.sellWindow = null, window.sellWindow = window.open(t, "下注明细", e), window.sellWindow.moveTo(0, 0)
    }, e
});
RTSellReport = 4, RTSellLedger = 5, CTSellReportDefault = 20, CTSellReportOuter = 21, CTSellReportInner = 22, CTSellReportOuterDateSummary = 23, CTSellReportInnerMember = 24, CTSellReportInnerDateSummary = 25, CTSellLedgerDefault = 30, CTSellLedgerMain = 31, CTSellLedgerSub = 32, CTSellLedgerDateSummary = 33, define("Report/report.sell", ["jquery-calendar"], function() {
    function e(e) {
        this.d = $(e), this.json = e.json, this.param = this.json.Param
    }
    return e.prototype.init = function() {
        var t = this;
        $(".datepicker", this.d).calendar({
            done: function(e) {
                $("#periodNo").html('<option value="0">全部</option>'), t.get_period()
            }
        }).val(this.now()), this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                t.do_save(e)
            }
        }), this.d.on("click", ".fn-view-report", function() {
            t.viewreport(this)
        }), this.d.on("click", ".fn-view-report-date", function() {
            t.viewreportdate(this)
        }), this.d.on("click", ".fn-view-ledger", function() {
            t.view_ledger(this)
        }), this.reportresult = $("#reportresult").change(function() {
            t.get_data({
                reportResult: this.value
            })
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(e) {
                t.get_data({
                    pageindex: e
                })
            }
        }), this.get_period()
    }, e.prototype.get_period = function() {
        $("#periodNo").length && loadModule({
            html: $("#tpl_period").html(),
            json: "/Report/GetPeriodData",
            bd: $("#periodNo"),
            param: {
                Data: JSON.stringify({
                    startDate: this.form[0].startDate.value,
                    endDate: this.form[0].endDate.value
                })
            }
        })
    }, e.prototype.viewreport = function(e) {
        e = JSON.parse(e.getAttribute("param")), e = $.extend({}, this.param, e);
        e.childtype == CTSellReportOuter || e.childtype == CTSellReportInnerMember ? G.util.setHash("#!report_sell.date|list?" + $.param(e)) : e.childtype == CTSellReportInner && G.util.setHash("#!report_sell.list?" + $.param(e))
    }, e.prototype.viewreportdate = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            e = $.extend({}, this.param, t);
        e.startDate = t.reportday, e.endDate = t.reportday, G.util.setHash("#!report_sell.detail?" + $.param(e))
    }, e.prototype.view_ledger = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            e = $.extend({}, this.param, t);
        t.childtype == CTSellLedgerSub ? G.util.setHash("#!report_sell.date|list?" + $.param(e)) : G.util.setHash("#!report_sell.ledger?" + $.param(e))
    }, e.prototype.now = function() {
        var e = new Date,
            t = e.getFullYear(),
            r = (r = e.getMonth() + 1) < 10 ? "0" + r : r,
            e = e.getDate();
        return t + "-" + r + "-" + (e = e < 10 ? "0" + e : e)
    }, e.prototype.do_save = function() {
        this.form[0].reportType.value == RTSellReport ? G.util.setHash("#!report_sell.list?" + this.form.serialize()) : G.util.setHash("#!report_sell.ledger?" + this.form.serialize())
    }, e.prototype.get_data = function(e) {
        var t = this;
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Report/GetSellReportDetail",
            param: $.extend(this.param, e),
            bd: $("#tbody"),
            jsonSuccess: function(e) {
                t.pager.pagination({
                    data: {
                        pageIndex: e.Data.PageIndex,
                        pageCount: e.Data.PageCount,
                        recordCount: e.Data.RecordCount
                    }
                })
            }
        })
    }, e
});
define("Report/totalreport", ["jquery-calendar"], function() {
    function e(e) {
        this.d = $(e), this.id = e.id, this.json = e.json, this.param = this.json.Param, this.pagesize = null
    }
    return e.prototype.init = function() {
        var a = this;
        this.gameIds_hf = "", this.gameIds_six = "", this.parent_periodNo = this.param.periodNo, this.datepicker = $(".datepicker", this.d).calendar({
            done: function(e) {
                $("#periodNo").html('<option value="0">全部</option>'), a.get_period()
            }
        }).val(this.now()), this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                a.do_save(e)
            }
        }), null == this.param.gameIds && this.get_game_checklist(), this.game_list = $("#game_list").on("click", ".item", function() {
            "0" != this.getAttribute("id") && ($(this).addClass("active").siblings().removeClass("active"), "0" == a.parent_periodNo && (a.param.periodNo = "0"), a.get_data({
                pageindex: 1,
                pagesize: a.pagesize,
                gameId: this.id,
                periodNo: a.param.periodNo
            }))
        }), this.d.on("click", ".fn-view-report", function() {
            a.viewreport(this)
        }), this.d.on("click", ".fn-view-myhold", function() {
            a.viewmyhold(this)
        }), this.d.on("click", ".fn-view-ledger", function() {
            a.view_ledger(this)
        }), this.d.on("change", ".checkbox_game", function() {
            a.is_select_all()
        }), this.d.on("click", ".fn-date", function() {
            var t = this;
            a.datepicker.each(function(e) {
                this.value = a.get_date(t.name)[e]
            }), a.get_period()
        }), this.d.on("click", ".fn-view-serial", function() {
            $.dialog({
                title: "玩法明细",
                width: "650px",
                html: $("#tpl_serial").html(),
                json: "/Report/GetReportBetDetailSerial",
                param: $.extend(a.param, $.unparam(this.name))
            })
        }), this.d.on("click", ".fn-toggle-hide", function() {
            a.d.toggleClass(this.name)
        }), this.d.on("click", ".fn-path-back", function() {
            var e = $("a", this.parentNode);
            e.last().length ? (a.param.gameId = "", "0" == a.parent_periodNo && (a.param.periodNo = "0"), e.last().click()) : G.util.setHash("#!" + this.name)
        }), this.reportresult = $("#reportresult").change(function() {
            a.get_data({
                reportResult: this.value,
                pageindex: 1,
                pagesize: a.pagesize
            })
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize
            },
            done: function(e, t) {
                a.pagesize = t, a.get_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.summary_pager = $("#summary_pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize,
                pageIndex: this.json.Data.PageIndex
            },
            done: function(e, t) {
                a.pagesize = t, a.get_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.ledger_summary_pager = $("#ledger_summary_pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize,
                pageIndex: this.json.Data.PageIndex
            },
            done: function(e, t) {
                a.pagesize = t, a.get_ledger_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.member_summary_pager = $("#member_summary_pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize,
                pageIndex: this.json.Data.PageIndex
            },
            done: function(e, t) {
                a.pagesize = t, a.get_member_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.d.on("click", ".btn_select_all", function() {
            a.game_select_hf(!0), a.game_select_six(!0), a.get_period(), $(".btn_select_none").removeClass("btn"), $(".btn_select_all").addClass("btn"), $(".checkbox_all").prop("checked", !0), $(".checkbox_all_none").prop("checked", !1)
        }), this.d.on("click", ".btn_select_none", function() {
            a.game_select_hf(!1), a.game_select_six(!1), a.get_period(), $(".btn_select_none").addClass("btn"), $(".btn_select_all").removeClass("btn"), $(".checkbox_all").removeAttr("checked"), $(".checkbox_all_none").prop("checked", !0)
        }), this.d.on("click", "[balancegroup_all=1]", function() {
            this.checked && (a.game_select_hf(!0), a.get_period(), $("[balancegroup_all_none = 1]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=1]", function() {
            this.checked && (a.game_select_hf(!1), a.get_period(), $("[balancegroup_all = 1]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=3]", function() {
            this.checked && (a.game_select_six(!0), a.get_period(), $("[balancegroup_all_none = 3]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=3]", function() {
            this.checked && (a.game_select_six(!1), a.get_period(), $("[balancegroup_all = 3]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        })
    }, e.prototype.get_period = function() {
        var e = $("[gameGroup=1]:checked").length + $("[gameGroup=3]:checked").length,
            t = "";
        this.gameIds_hf = $.makeArray($("[gameGroup=1]:checked").map(function() {
            return this.value
        })).toString(), this.gameIds_six = $.makeArray($("[gameGroup=3]:checked").map(function() {
            return this.value
        })).toString(), t = "" != this.gameIds_hf && "" != this.gameIds_six ? this.gameIds_hf + "," + this.gameIds_six : "" != this.gameIds_hf && "" == this.gameIds_six ? this.gameIds_hf : this.gameIds_six, $("#periodNo").length && 1 == e ? loadModule({
            html: $("#tpl_period").html(),
            json: "/Report/GetPeriodData",
            bd: $("#periodNo"),
            param: {
                Data: JSON.stringify({
                    startDate: this.form[0].startDate.value,
                    endDate: this.form[0].endDate.value,
                    gameId: t
                })
            }
        }) : $("#periodNo").html('<option value="0">全部</option>')
    }, e.prototype.viewreport = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            a = $.extend({}, this.param, t);
        a.pageindex = 1, a.pagesize = 30, 0 == t.childtype || 1 == t.childtype || 2 == t.childtype ? G.util.setHash("#!total_report.list?" + $.param(a)) : 3 == t.childtype ? G.util.setHash("#!total_report.detail?" + $.param(a) + "&RecordCount=" + e.getAttribute("recordcount")) : 5 == t.childtype ? (a.startDate = t.reportday, a.endDate = t.reportday, G.util.setHash("#!total_report.detail?" + $.param(a))) : 4 == t.childtype && G.util.setHash("#!total_report.member_summary?" + $.param(a))
    }, e.prototype.view_ledger = function(e) {
        var t = JSON.parse(e.getAttribute("param"));
        this.param.pageindex = 1, this.param.pagesize = 30;
        e = $.extend({}, this.param, t);
        0 < t.betno ? G.util.setHash("#!total_report.detail?" + $.param(e)) : 0 < t.ledgerlargerid ? G.util.setHash("#!total_report.larger|ledger?" + $.param(e)) : 3 < t.marketcategoryid && G.util.setHash("#!total_report.ledger?" + $.param(e))
    }, e.prototype.viewmyhold = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            e = $.extend({}, this.param, t);
        0 == t.childtype || 1 == t.childtype ? G.util.setHash("#!total_report.myhold|list?" + $.param(e)) : 2 == t.childtype || 4 == t.childtype ? G.util.setHash("#!total_report.detail?" + $.param(e)) : 3 == t.childtype && G.util.setHash("#!total_report.member_summary?" + $.param(e))
    }, e.prototype.now = function(e) {
        var t = e || new Date;
        e == undefined && t.getHours() < 6 && (t = new Date(t.getTime() - 864e5));
        var a = t.getFullYear(),
            e = (e = t.getMonth() + 1) < 10 ? "0" + e : e,
            t = t.getDate();
        return a + "-" + e + "-" + (t = t < 10 ? "0" + t : t)
    }, e.prototype.get_date = function(e) {
        var t, a = 864e5,
            o = new Date;
        o.getHours() < 6 && (o = new Date(o.getTime() - a));
        var i = o.getFullYear(),
            r = o.getMonth(),
            n = o.getDay() || 7;
        return 1 == e ? [t = this.now(), t] : 2 == e ? [t = this.now(new Date(o.getTime() - a)), t] : 3 == e ? [t = this.now(new Date(o.getTime() - a * (n - 1))), this.now(new Date(o.getTime() + a * (7 - n)))] : 4 == e ? [t = this.now(new Date(o.getTime() - a * (n - 1 + 7))), this.now(new Date(o.getTime() - a * n))] : 5 == e ? [t = this.now(new Date(i, r, 1)), this.now(new Date(i, r + 1, 0))] : 6 == e ? [t = this.now(new Date(i, r - 1, 1)), this.now(new Date(i, r, 0))] : void 0
    }, e.prototype.do_save = function() {
        this.gameIds_hf = $.makeArray($("[gameGroup=1]:checked").map(function() {
            return this.value
        })).toString(), this.gameIds_six = $.makeArray($("[gameGroup=3]:checked").map(function() {
            return this.value
        })).toString();
        var e = $("[name='reportType']:checked", this.d).val();
        "" != this.gameIds_hf && "" != this.gameIds_six ? this.gameIds = this.gameIds_hf + "," + this.gameIds_six : "" != this.gameIds_hf && "" == this.gameIds_six ? this.gameIds = this.gameIds_hf : this.gameIds = this.gameIds_six;
        var t = "&start=" + this.form[0].startDate.value + "&end=" + this.form[0].endDate.value + "&gameIds=" + this.gameIds;
        0 == e ? G.util.setHash("#!total_report.list?" + this.form.serialize() + t) : 3 == e ? G.util.setHash("#!total_report.myhold|list?" + this.form.serialize() + t) : G.util.setHash("#!total_report.ledger?" + this.form.serialize() + t)
    }, e.prototype.get_data = function(e) {
        var t = this;
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Report/GetReportBetDetail",
            param: $.extend(this.param, e),
            bd: $("#tbody"),
            jsonSuccess: function(e) {
                t.pager.pagination({
                    data: {
                        pageIndex: e.Data.PageIndex,
                        pageCount: e.Data.PageCount,
                        recordCount: e.Data.RecordCount
                    }
                })
            }
        })
    }, e.prototype.get_summary_data = function(e) {
        e = $.extend({}, this.param, e);
        G.util.setHash("#!total_report.list?" + $.param(e))
    }, e.prototype.get_ledger_summary_data = function(e) {
        e = $.extend({}, this.param, e);
        G.util.setHash("#!total_report.ledger?" + $.param(e))
    }, e.prototype.get_member_summary_data = function(e) {
        e = $.extend({}, this.param, e);
        G.util.setHash("#!total_report.member_summary?" + $.param(e))
    }, e.prototype.get_game_checklist = function() {
        var t = this;
        loadModule({
            html: $("#tpl_gamechecklist").html(),
            json: "/Report/GetCompanyGames",
            bd: $("#gamechecklist"),
            jsonSuccess: function(e) {
                var o = {};
                return $.each(e.Data, function(e, t) {
                    var a = t;
                    2 == t.BalanceGroup ? a.gameGroup = 3 : a.gameGroup = t.BalanceGroup, o[t.gameGroup] || (o[t.gameGroup] = []), o[t.gameGroup].push(t)
                }), e.Data = {}, e.Data.Group = o, e.Data.gameGroupName = ["", "高频彩游戏", "", "六合彩游戏"], e
            },
            renderSuccess: function(e) {
                t.gameIds = "";
                var a = $("[gameGroup=1]");
                $.each(a, function(e, t) {
                    a[e].checked = !0
                });
                var o = $("[gameGroup=3]");
                $.each(o, function(e, t) {
                    o[e].checked = !0, 1 == o[e].checked && $(".reportType2").addClass("hide")
                }), t.get_period()
            }
        })
    }, e.prototype.game_select_hf = function(a) {
        var o = $("[gameGroup=1]");
        $.each(o, function(e, t) {
            o[e].checked = a
        })
    }, e.prototype.game_select_six = function(a) {
        var o = $("[gameGroup=3]");
        $.each(o, function(e, t) {
            o[e].checked = a, 1 == o[e].checked ? $(".reportType2").addClass("hide") : $(".reportType2").removeClass("hide")
        })
    }, e.prototype.is_select_all = function() {
        var e, t = 0,
            a = $("[gameGroup=1]"),
            o = $("[gameGroup=3]");
        (t = $("[gameGroup=1]:checked").length) != a.length ? ($("[balancegroup_all=1]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != t && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=1]").prop("checked", !1)), 0 == t && $("[balancegroup_all_none=1]").prop("checked", !0)) : $("[balancegroup_all=1]").prop("checked", !0), $.each(o, function(e, t) {
            1 == o[e].checked ? $(".reportType2").addClass("hide") : $(".reportType2").removeClass("hide")
        }), (e = $("[gameGroup=3]:checked").length) != o.length ? ($("[balancegroup_all=3]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != e && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1)), 0 == e && $("[balancegroup_all_none=3]").prop("checked", !0)) : ($("[balancegroup_all=3]").prop("checked", !0), 0 != e && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1))), this.get_period()
    }, e.prototype.destroy = function() {
        $(".date_selector").css("display", "none")
    }, e
});
define("PeriodStatus/view", [], function() {
    function e(e) {
        this.d = $(e)
    }
    return e.prototype.init = function() {
        var e = this;
        this.getPeriodStatus(), this.timer_periodstatus = setInterval(function() {
            e.getPeriodStatus()
        }, 6e4), this.quickopen = $("#quickopen").click(function() {
            $(this).hasClass("disabled") || e.doQuickOpen()
        }), this.quickclose = $("#quickclose").click(function() {
            $(this).hasClass("disabled") || e.doQuickClose()
        })
    }, e.prototype.getPeriodStatus = function() {
        var s = this;
        G.get({
            url: "/App/GetStatus",
            success: function(e) {
                $("#member-online-count").html(e.Data.MemberCount), e.Data.IsGameFastClosed ? (s.quickopen.removeClass("disabled"), s.quickclose.addClass("disabled")) : (s.quickopen.addClass("disabled"), s.quickclose.removeClass("disabled"))
            }
        })
    }, e.prototype.doQuickOpen = function() {
        var e = this;
        G.post({
            url: "/Period/FastOpen",
            async: !1,
            success: function() {
                G.util.emit("alert_from_iframe", "开盘成功!"), e.quickopen.addClass("disabled"), e.quickclose.removeClass("disabled"), doc.triggerHandler("refresh")
            }
        })
    }, e.prototype.doQuickClose = function() {
        var e = this;
        G.post({
            url: "/Period/FastClose",
            async: !1,
            success: function() {
                G.util.emit("alert_from_iframe", "关盘成功!"), e.quickopen.removeClass("disabled"), e.quickclose.addClass("disabled"), doc.triggerHandler("refresh")
            }
        })
    }, e
});
define("Result/result", ["jquery-calendar"], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype.init = function() {
        var i = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                i.do_search(t)
            }
        }), $(".datepicker", this.d).calendar().each(function() {
            this.value = this.value || G.util.now()
        })
    }, t.prototype.do_search = function() {
        G.util.setHash("#!result?" + this.form.serialize())
    }, t
});
define("Setting/basic", [], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype.init = function() {
        var s = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                s.do_save(t)
            }
        })
    }, t.prototype.do_save = function(s) {
        function e(t) {
            s.btn_submit.disabled = !0, G.post({
                url: "/SettingBasic/UpdateBasicSetting",
                data: {
                    Data: JSON.stringify({
                        PeriodCloseSeconds: s.PeriodCloseSeconds.value
                    }),
                    InfoS: t
                },
                fn: e,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(e)) : $.alert("修改成功!")
                },
                complete: function() {
                    s.btn_submit.disabled = !1
                }
            })
        }
        Global.UseSafePassword ? G.util.usesafepassword(e) : e()
    }, t
});
define("Setting/odds", [], function() {
    function t(t) {
        this.d = $(t), this.Data = t.json.Data
    }
    return t.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                a.do_save(t)
            }
        }), this.d.on("change", ":text,.data-IsAllowOverOdds", function() {
            a.update_origin(this)
        }), this.d.on("click", "#fn-check-allgame", function() {
            var t = $(this).prop("checked");
            $('[name="SyncGameIds"]').prop("checked", t)
        }), this.d.on("change", "[name=CompanyId]", function() {
            G.util.setHash("#!setting.odds|odds?link=odds&MemberId=" + this.value)
        })
    }, t.prototype.update_origin = function(t) {
        var a = JSON.parse(t.getAttribute("index"));
        "true" == $(t).attr("data-MaxOdds") ? this.Data.SettingOddsWaterRate[0][a[0]].MaxOdds = t.value : "true" == $(t).attr("data-BackendMaxOdds") ? this.Data.SettingOddsWaterRate[0][a[0]].BackendMaxOdds = t.value : $(t).hasClass("data-IsAllowOverOdds") ? this.Data.IsAllowOverOdds = "1" == t.value : this.Data.SettingOddsWaterRate[a[1]][a[0]][t.name] = t.value
    }, t.prototype.do_save = function(a) {
        var e, s = {},
            t = (e = [], $.each($('input[name="SyncGameIds"]:checked'), function(t, a) {
                e.push(a.value)
            }), e),
            d = [];

        function n(t) {
            a.btn_submit.disabled = !0, G.post({
                url: "/SettingOddsWater/UpdateSettingOdds",
                data: {
                    Data: JSON.stringify(s),
                    InfoS: t
                },
                fn: n,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(n)) : ($.alert("修改成功!"), G.util.reload())
                },
                complete: function() {
                    a.btn_submit.disabled = !1
                }
            })
        }
        $.each(this.Data.SettingOddsWaterRate, function(t, a) {
            $.each(a, function(t, a) {
                d.push(a)
            })
        }), $.extend(s, {
            SettingOddsWaterRate: d
        }, {
            SyncGameIds: t
        }), s.MemberId = this.Data.MemberId, s.IsAllowOverOdds = this.Data.IsAllowOverOdds, Global.UseSafePassword ? G.util.usesafepassword(n) : n()
    }, t
});
define("Setting/blank", [], function() {
    function i(i) {
        this.d = $(i)
    }
    return i.prototype.init = function() {
        $(".aside .item").first().find("a").click()
    }, i
});
define("Setting/betlimit", [], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                e.do_save(t)
            }
        }), this.d.on("change", "[name=CompanyId],[name=Competitions]", function() {
            var t = $("[name=CompanyId]").val(),
                e = $("[name=CompetitionId]").val();
            G.util.setHash("#!setting.betlimit?link=betlimit&MemberId=" + t + "&CompetitionId=" + e)
        }), this.d.on("click", "#fn-check-allgame", function() {
            var t = $(this).prop("checked");
            $('[name="SyncGameIds"]').prop("checked", t)
        })
    }, t.prototype.do_save = function(e) {
        var n = [],
            i = {};
        i.CompanyId = $("[name=CompanyId]").val(), i.CompetitionId = $("[name=CompetitionId]").val();
        var a, t = (a = [], $.each($('input[name="SyncGameIds"]:checked'), function(t, e) {
            a.push(e.value)
        }), a);

        function o(t) {
            e.btn_submit.disabled = !0, G.post({
                url: "/SettingBetLimit/UpdateSetting",
                data: {
                    Data: JSON.stringify(i),
                    InfoS: t
                },
                fn: o,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(o)) : $.alert("修改成功!")
                },
                complete: function() {
                    e.btn_submit.disabled = !1
                }
            })
        }
        $("tbody tr", this.d).each(function() {
            var t = {};
            $("input", this).each(function() {
                t[this.name] = this.value
            }), t.MarketTypeId != undefined && n.push(t)
        }), $.extend(i, {
            Setting: n
        }, {
            SyncGameIds: t
        }), Global.UseSafePassword ? G.util.usesafepassword(o) : o()
    }, t
});
define("Setting/oddsreduce", [], function() {
    function t(t) {
        this.d = $(t), this.id = t.id, this.json = t.json
    }
    return t.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d).each(function() {
            $(this).validate({
                submitHandler: function(t) {
                    var n = t.getAttribute("fn") || "do_save";
                    a[n](t)
                }
            })
        }), this.d.on("click", ".fn-add", function() {
            a.get_subcompany(1)
        }), this.d.on("click", ".fn-remove", function() {
            a.get_subcompany(0)
        }), this.d.on("click", ".fn-copy", function() {
            a.do_copy(this)
        }), this.d.on("click", "#fn-check-allgame", function() {
            var t = $(this).prop("checked");
            $('[name="SyncGameIds"]').prop("checked", t)
        }), this.SubCompanyId = $("[name=SubCompanyId]", this.d).on("change", function() {
            loadModule({
                html: $("#tpl_content").html(),
                json: "/SettingOddsReduce/GetSettingOddsReduce",
                param: {
                    SubCompanyId: this.value
                },
                bd: $("#tbody"),
                jsonSuccess: function(t) {
                    return G.format.oddsreduce(t)
                }
            })
        }), doc.bind("update_subcompany." + this.id, function(t, n, e) {
            a.update_subcompany(n, e)
        })
    }, t.prototype.update_subcompany = function(t, n) {
        var a = this;
        this.SubCompanyId.length && (1 === n ? this.json.Data.SubCompanys = this.json.Data.SubCompanys.concat(t) : $.each(t, function(t, e) {
            $.each(a.json.Data.SubCompanys, function(t, n) {
                if (n.MemberId == e.MemberId) return a.json.Data.SubCompanys.splice(t, 1), !1
            })
        }), loadModule({
            html: $("#tpl_subcompanylist").html(),
            jsondata: {
                Data: this.json.Data
            },
            bd: this.SubCompanyId
        }))
    }, t.prototype.get_subcompany = function(t) {
        var n = t ? "新增独立控赔公司" : "移除独立控赔公司",
            e = t ? "/SettingOddsReduce/GetNoIndividualOddsCompany" : "/SettingOddsReduce/GetIndividualOddsCompany";
        $.dialog({
            title: n,
            width: "750px",
            html: $("#tpl_subcompany").html(),
            json: e,
            param: {
                type: t
            }
        })
    }, t.prototype.do_save = function(n) {
        var e = {
            Main: [],
            Details: [],
            SubCompanyId: n.SubCompanyId == undefined ? 0 : n.SubCompanyId.value,
            IsRelativeDrop: n.IsRelativeDrop.checked ? 1 : 0,
            RelativeDropMultiple: n.RelativeDropMultiple.value
        };
        $("[data-marketcategoryid]", this.d).each(function() {
            var t = {};
            $("input", this).each(function() {
                t[this.name] = this.value
            }), e.Main.push(t)
        }), $("[data-typeid]", this.d).each(function() {
            var t = {};
            $("input", this).each(function() {
                t[this.name] = this.value
            }), e.Details.push(t)
        });
        var a, t = (a = [], $.each($('input[name="SyncGameIds"]:checked'), function(t, n) {
            a.push(n.value)
        }), a);

        function i(t) {
            n.btn_submit.disabled = !0, G.post({
                url: "/SettingOddsReduce/UpdateSettingOddsReduce",
                data: {
                    Data: JSON.stringify(e),
                    InfoS: t
                },
                fn: i,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(i)) : $.alert("修改成功!")
                },
                complete: function() {
                    n.btn_submit.disabled = !1
                }
            })
        }
        $.extend(e, {
            SyncGameIds: t
        }), Global.UseSafePassword ? G.util.usesafepassword(i) : i()
    }, t.prototype.do_copy = function(t) {
        var e = this,
            n = t.name.split(","),
            a = {};
        $(t).parents("tr").find(":text").each(function() {
            a[this.name] = this.value
        }), $("[data-typeid]", this.d).removeClass("changed"), $.each(n, function(t, n) {
            $("[data-typeid=" + n + "]", e.d).addClass("changed").each(function() {
                $(":text", this).each(function() {
                    this.value = a[this.name]
                })
            })
        })
    }, t
});
define("Setting/oddsdrop", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json
    }
    return t.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                e.do_save(t)
            }
        }), this.d.on("click", ".fn-add", function() {
            e.get_subcompany(1)
        }), this.d.on("click", ".fn-remove", function() {
            e.get_subcompany(0)
        }), this.SubCompanyId = $("[name=SubCompanyId]", this.d).on("change", function() {
            loadModule({
                html: $("#tpl_content").html(),
                json: "/SettingOddsReduce/GetSettingOddsAutoReduce",
                param: {
                    SubCompanyId: this.value
                },
                bd: $("#tbody")
            })
        }), doc.bind("update_subcompany." + this.id, function(t, a, n) {
            e.update_subcompany(a, n)
        })
    }, t.prototype.update_subcompany = function(t, a) {
        var e = this;
        this.json.Data.SubCompanyId.length && (1 == a ? this.json.Data.SubCompanys = this.json.Data.SubCompanys.concat(t) : $.each(t, function(t, n) {
            $.each(e.json.Data.SubCompanys, function(t, a) {
                if (a.MemberId === n.SubCompanyId) return e.json.Data.SubCompanys.splice(t, 1), !1
            })
        }), loadModule({
            html: $("#tpl_subcompanylist").html(),
            jsondata: {
                Data: this.json.Data
            },
            bd: this.SubCompanyId
        }))
    }, t.prototype.get_subcompany = function(t) {
        var a = t ? "新增独立控赔公司" : "移除独立控赔公司",
            n = t ? "/SettingOddsReduce/GetNoIndividualOddsCompany" : "/SettingOddsReduce/GetIndividualOddsCompany";
        $.dialog({
            title: a,
            width: "700px",
            html: $("#tpl_subcompany").html(),
            json: n,
            param: {
                type: t
            }
        })
    }, t.prototype.do_save = function(s) {
        var o = {
            TypeDatas: [],
            SubCompanyId: this.SubCompanyId.val()
        };

        function a(t) {
            s.btn_submit.disabled = !0, G.post({
                url: "/SettingOddsReduce/UpdateSettingOddsAutoReduce",
                data: {
                    Data: JSON.stringify(o),
                    InfoS: t
                },
                fn: a,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(a)) : $.alert("修改成功!")
                },
                complete: function() {
                    s.btn_submit.disabled = !1
                }
            })
        }
        $("[data-typedata]", this.d).each(function() {
            var t = $(this).data("typedata"),
                a = s["RelativeDropMultiple" + t],
                n = {
                    TypeId: t,
                    StatusRate: {
                        SettingStatus: $("[name=SettingStatus" + t + "]:checked", this.d).val(),
                        RelativeDropMultiple: a != undefined ? a.value : "0"
                    },
                    Details: []
                },
                e = {};
            $(".item", this).each(function() {
                e = {}, $("input", this).each(function() {
                    e[this.name] = this.value
                }), n.Details.push(e)
            }), o.TypeDatas.push(n)
        }), Global.UseSafePassword ? G.util.usesafepassword(a) : a()
    }, t
});
define("Setting/oddsreduce2", [], function() {
    function t(t) {
        this.d = $(t), this.id = t.id, this.json = t.json
    }
    return t.prototype.init = function() {
        var n = this;
        this.form = $("form", this.d).each(function() {
            $(this).validate({
                submitHandler: function(t) {
                    var e = t.getAttribute("fn") || "do_save";
                    n[e](t)
                }
            })
        }), this.d.on("click", ".fn-copy", function() {
            n.do_copy(this)
        }), this.d.on("click", "#fn-check-allgame", function() {
            var t = $(this).prop("checked");
            $('[name="SyncGameIds"]').prop("checked", t)
        })
    }, t.prototype.do_save = function(e) {
        var n = {
            Main: [],
            Details: [],
            IsEnabled: $("[name='IsEnabled']:checked", this.d).val()
        };
        $("[data-marketcategoryid]", this.d).each(function() {
            var t = {};
            $("input", this).each(function() {
                t[this.name] = this.value
            }), n.Main.push(t)
        }), $("[data-typeid]", this.d).each(function() {
            var t = {};
            $("input", this).each(function() {
                t[this.name] = this.value
            }), n.Details.push(t)
        });
        var a, t = (a = [], $.each($('input[name="SyncGameIds"]:checked'), function(t, e) {
            a.push(e.value)
        }), a);

        function i(t) {
            e.btn_submit.disabled = !0, G.post({
                url: "/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce",
                data: {
                    Data: JSON.stringify(n),
                    InfoS: t
                },
                fn: i,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(i)) : $.alert("修改成功!")
                },
                complete: function() {
                    e.btn_submit.disabled = !1
                }
            })
        }
        $.extend(n, {
            SyncGameIds: t
        }), Global.UseSafePassword ? G.util.usesafepassword(i) : i()
    }, t.prototype.do_copy = function(t) {
        var n = this,
            e = t.name.split(","),
            a = {};
        $(t).parents("tr").find(":text").each(function() {
            a[this.name] = this.value
        }), $("[data-typeid]", this.d).removeClass("changed"), $.each(e, function(t, e) {
            $("[data-typeid=" + e + "]", n.d).addClass("changed").each(function() {
                $(":text", this).each(function() {
                    this.value = a[this.name]
                })
            })
        })
    }, t
});
define("Setting/sell", [], function() {
    function t(t) {
        this.d = $(t), this.Data = t.json.Data
    }
    return t.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                a.do_save(t)
            }
        }), this.inputs = $(":text,:radio", this.d).on("change", function() {
            a.update_origin(this)
        }), this.d.on("click", ".fn-all-auto", function() {
            $("input[type=radio][value=0]").prop("checked", !0).change()
        }), this.d.on("click", ".fn-all-manual", function() {
            $("input[type=radio][value=1]").prop("checked", !0).change()
        })
    }, t.prototype.update_origin = function(t) {
        var a = "radio" == t.type ? t.name.replace(/\d+/, "") : t.name,
            e = t.getAttribute("index");
        this.Data.SettingSellData[e][a] = t.value
    }, t.prototype.do_save = function(a) {
        var e = this;

        function i(t) {
            a.btn_submit.disabled = !0, G.post({
                url: "/SettingSell/UpdateSettingSell",
                data: {
                    Data: JSON.stringify(e.Data),
                    InfoS: t
                },
                fn: i,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(i)) : 1 == t.Status ? $.alert('补货设定修改成功!<br/><p class="red">' + t.Data + "</p>") : $.alert("补货设定修改失败!" + t.Data)
                },
                complete: function() {
                    a.btn_submit.disabled = !1
                }
            })
        }
        Global.UseSafePassword ? G.util.usesafepassword(i) : i()
    }, t
});
define("Setting/other", [], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype.init = function() {
        var e = this;
        this.d.on("click", ".btn-pwd", function() {
            e.change_pwd(this)
        }), this.d.on("click", "#btn_submit", function() {
            e.form.valid() && e.edit_pwd(this)
        }), this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                e.do_save(t)
            }
        });
        var t = $("#CompanyReportQueryLimitDays,#MiddleReportQueryLimitDays");
        t.attr("range", "[1,45]"), t.attr("stepNotValid", "15"), t.selectExpand({
            start: 15,
            end: 45
        })
    }, t.prototype.change_pwd = function(t) {
        t = t.name;
        $.dialog({
            title: "修改" + (1 == t ? "账户管理安全密码" : "系统设定安全密码"),
            html: $("#tpl_pwd").html(),
            param: {
                Type: t
            }
        })
    }, t.prototype.edit_pwd = function(t) {
        var e = this,
            a = $.unparam($(e.form).serialize());
        a.info = callSecret(encodeURIComponent(a.NewPassword) + "," + encodeURIComponent(a.OldPassword)), $(t).prop("disabled", !0), G.post({
            url: "/SettingExtra/SetSafePassword",
            data: {
                Type: a.Type,
                Info: a.info
            },
            success: function(t) {
                $.alert("修改成功!"), $.close(e.INDEX)
            },
            complete: function() {
                $(t).prop("disabled", !1)
            }
        })
    }, t.prototype.do_save = function(e) {
        var a = $.unparam($(e).serialize());

        function i(t) {
            e.btn_submit.disabled = !0, G.post({
                url: "/SettingExtra/UpdateExtraSetting",
                data: {
                    Data: JSON.stringify(a),
                    InfoS: t
                },
                fn: i,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(i)) : $.alert("修改成功!")
                },
                complete: function() {
                    e.btn_submit.disabled = !1
                }
            })
        }
        Global.UseSafePassword ? G.util.usesafepassword(i) : i()
    }, t
});
define("Setting/subcompany", [], function() {
    function t(t) {
        this.d = $(t), this.id = t.id, this.json = t.json
    }
    return t.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d).each(function() {
            $(this).validate({
                submitHandler: function(t) {
                    var e = t.getAttribute("fn") || "do_save";
                    t.pageindex.value = 1, a[e](t)
                }
            })
        }), this.checkall = $(".check-all", this.d).click(function() {
            $(".check-item", a.d).prop("checked", this.checked)
        }), this.btn_confirm = $("#btn_confirm").click(function() {
            a.do_save_subcompany(this)
        }), this.page_companylist = $("#page_companylist").pagination({
            data: {
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, e) {
                a.get_pagedata(t, e)
            }
        })
    }, t.prototype.get_pagedata = function(t, e) {
        this.form[0].pageindex.value = t, this.form[0].pagesize.value = e, this.do_search()
    }, t.prototype.do_save_subcompany = function(e) {
        $(e).prop("disabled", !0);
        var a, i = this,
            n = [],
            o = this.json.Param.type ? "/SettingOddsReduce/AddIndividualOddsCompany" : "/SettingOddsReduce/DeleteIndividualOddsCompany",
            s = $(".check-item:checked", this.d).map(function(t) {
                return n.push({
                    MemberId: this.value,
                    Account: this.name
                }), this.value
            });
        (s = $.makeArray(s)).length ? (a = function(t) {
            G.post({
                url: o,
                data: {
                    ids: s.join(","),
                    InfoS: t
                },
                fn: a,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(a)) : ($.close(i.INDEX), $.alert("保存成功!"), doc.trigger("update_subcompany", [n, i.json.Param.type]))
                },
                complete: function() {
                    $(e).prop("disabled", !1)
                }
            })
        }, Global.UseSafePassword ? G.util.usesafepassword(a) : a()) : ($.alert("未选择任何项!"), $(e).prop("disabled", !1))
    }, t.prototype.do_search = function(t) {
        var e = this,
            a = this.json.Param.type ? "/SettingOddsReduce/GetNoIndividualOddsCompany" : "/SettingOddsReduce/GetIndividualOddsCompany",
            i = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_subcomplay_list").html(),
            json: a,
            bd: $("#bd_companylist"),
            param: i,
            jsonSuccess: function(t) {
                e.page_companylist.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        recordCount: t.Data.RecordCount
                    }
                })
            }
        })
    }, t
});
define("Setting/usesafepassword", [], function() {
    function t(t) {
        this.d = $(t), this.param = t.json.Param, $("[autofocus]", t).focus()
    }
    return t.prototype.init = function() {
        var o = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                o.do_save(t)
            }
        }), this.d.on("click", ".btn-cancel", function() {
            $.close(o.INDEX)
        })
    }, t.prototype.do_save = function(t) {
        this.param.fn(callSecret(encodeURIComponent(t.infos.value))), $.close(this.INDEX)
    }, t
});
define("SecurityInfo/security_info", [], function() {
    function i(i) {
        this.d = $(i)
    }
    return i.prototype.init = function() {
        var t = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(i) {
                t.do_save(i)
            }
        }), $(".fn-ip-bind-unbind", this.d).click(function() {
            $.dialog({
                title: "绑订/解绑",
                width: 550,
                top: 150,
                html: $("#tpl_ip_bind_unbind").html(),
                json: "/Member/GetMemberBindingIp/"
            })
        }), $(".fn-otp-bind", this.d).click(function() {
            G.util.emit("binding_otp")
        }), $(".fn-delete-bind-ip", this.d).click(function() {
            var i = $(this).data("ip");
            i ? (G.util.emit("delete_binding_ip", {
                BindingIp: i
            }), $.close(t.INDEX), G.util.reload()) : $('input[name="' + $(this).data("input") + '"]', t.d).val("")
        })
    }, i.prototype.do_save = function(i) {
        var t = this.form.serializeArray().map(function(i) {
            return i.value
        });
        0 === t.reduce(function(i, t) {
            return i + t.length
        }, 0) ? $.alert("請填寫IP") : (G.util.emit("binding_ip", {
            BindingIps: t.filter(function(i) {
                return 0 < i.trim().length
            }).toString()
        }), $.close(this.INDEX), G.util.reload())
    }, i
});
define("Stat/detail", [], function() {
    function t(t) {
        this.d = $(t), this.data = t.json.Data
    }
    return t.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                e.doSave(t)
            }
        }), this.tbody = $("#tbody"), this.tpl_list = $("#tpl_list").html(), this.tpl_edit_sell = $("#tpl_edit_sell").html(), this.form = $("form", this.d), this.MarketCategoryIds = $("#MarketCategoryIds", this.form), this.PeriodId = $("#PeriodId", this.form), this.marketTypeId = $("#MarketTypeId", this.form).val(), this.form.on("change", "#MarketCategoryIds, #PeriodId", function() {
            loadModule({
                bd: e.tbody,
                html: e.tpl_list,
                json: "/Stat/SellDetailInitial",
                param: {
                    marketTypeIds: e.marketTypeId,
                    marketCategoryIds: e.MarketCategoryIds.val() || "",
                    periodNo: e.PeriodId.val(),
                    refresh: 1
                }
            })
        }), this.d.on("click", ".fn-cancel", function() {
            e.do_restore_cancel(this)
        }), this.d.on("click", ".fn-edit", function() {
            e.do_edit(this)
        })
    }, t.prototype.do_restore_cancel = function(t) {
        var e = "0" != t.getAttribute("value") ? "/Stat/RestoreCompanyOuterBet" : "/Stat/CancelCompanyOuterBet";
        G.post({
            url: e,
            data: {
                BetId: t.name,
                PeriodNo: this.data.Datas[$(t).data().index].PeriodNo
            },
            success: function() {
                $.alert("操作成功!"), G.util.reload()
            }
        })
    }, t.prototype.do_edit = function(t) {
        $.dialog({
            html: $("#tpl_edit_sell").html(),
            param: this.data.Datas[$(t).data().index]
        })
    }, t.prototype.doSave = function(t) {
        var e = this,
            i = $(t).serialize();
        t.btnSubmit.prop("disabled", !0), G.post({
            url: "/Stat/ReSetOutgoingData/",
            data: i,
            success: function(t) {
                1 === t.Status && ($.close(e.INDEX), G.util.reload(), $.alert("修改成功!"))
            },
            complete: function() {
                t.btnSubmit.prop("disabled", !1)
            },
            business: function(t) {
                $.alert(t), G.util.reload()
            }
        })
    }, t
});
define("Stat/editsell", [], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype.init = function() {
        var e = this;
        $("[name=BetMoney]", this.d).focus(), this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                e.do_save(t)
            }
        }), this.d.on("click", ".fn-close", function() {
            $.close(e.INDEX)
        })
    }, t.prototype.do_save = function(t) {
        var e = this,
            i = $.unparam($(t).serialize());
        t.btn_confirm_edit_sell.disabled = !0, G.post({
            url: "/Stat/UpdateCompanyOuterBet",
            data: {
                BetData: JSON.stringify(i)
            },
            success: function() {
                $.alert("修改成功!"), G.util.reload(), $.close(e.INDEX)
            },
            complete: function() {
                t.btn_confirm_edit_sell.disabled = !1
            }
        })
    }, t
});
define("Stat/handicap-time", [], function() {
    function i(i) {
        this.d = $(i), this.audiotype = G.audio, this.remindtime = G.remindtime;
        try {
            this.audio = window.Audio ? new Audio : null
        } catch (t) {
            this.audio = null
        }
        null == this.audio && $(".bd-sound").html(""), this.parent = this.d.data("parent"), this.timer = null, this.timer_loop = null, this.timespan = i.getAttribute("timespan") ? +i.getAttribute("timespan") : 10, this.CloseTime = 0, this.DrawTime = 0, this.data = i.json.Data, this.json = i.json
    }
    return i.prototype.init = function() {
        var e = this;
        this.second = $("#second"), this.$CloseTime = $("#CloseTime"), this.$DrawTime = $("#DrawTime"), this.sel_timespan = $("#sel_timespan").on("change", function() {
            "-1" === this.value ? $(".liability-refresh").hide() : $(".liability-refresh").show(), e.timespan = +this.value, "monitor" === e.parent ? G.monitor_timespan = e.timespan : "liability" === e.parent && (G.liability_timespan = e.timespan), e.loop()
        }).val(this.timespan), "-1" === $("#sel_timespan").val() && $(".liability-refresh").hide(), this.d.on("click", function(i) {
            i.stopPropagation()
        }), this.$remindtime = $("#remindtime").on("change", function() {
            e.remindtime = this.value
        }).val(G.remindtime), this.d.on("click", ".fn-opensound", function() {
            e.doAudioSetting(this)
        }), this.sound = $("#sound"), this.sound.on("click", ".fn-close", function() {
            e.close()
        }), this.sound.on("click", ".ico-audio", function() {
            e.playAudio(this.getAttribute("value"))
        }), this.sound.on("click", ".fn-update", function() {
            G.audio = e.audiotype, G.util.setCookie("audio", G.audio), G.remindtime = e.remindtime, G.util.setCookie("remindtime", G.remindtime), e.close()
        }), this.$audio = $("input:radio", this.sound).each(function() {
            this.value == G.audio && (this.checked = !0), $(this).on("change", function() {
                e.audiotype = this.value
            })
        }), doc.on("updateTimespan.handicaptime", function(i, t) {
            e.timespan = t, e.loop()
        }), doc.on("updateOpenTime.handicaptime", function(i, t) {}), doc.on("loop.handicaptime", function(i, t) {
            e.loop(t || 0)
        }), doc.on("stopPolling.handicaptime", function() {
            e.stop_polling = !0, clearTimeout(e.timer_loop)
        }), this.json.Data.is_sell_detail || this.getPeriodInfo(this.data), this.loop()
    }, i.prototype.loop = function(i) {
        var t, e;
        this.stop_polling || (t = this, e = i != undefined ? i : this.timespan, this.timer_loop && clearTimeout(this.timer_loop), t.second.html(-1 == e ? "" : e), 0 == e ? (doc.triggerHandler("refresh"), e = this.timespan, this.loop(e)) : this.timer_loop = setTimeout(function() {
            e--, t.loop(e)
        }, 1e3))
    }, i.prototype.doAudioSetting = function(i) {
        $(i).offset();
        this.sound.removeClass("hide")
    }, i.prototype.getPeriodInfo = function(i) {
        var t = this;
        this.CloseTime = parseInt(i.CurrentPeriod.CloseCountDown), this.DrawTime = parseInt(i.CurrentPeriod.DrawCountDown), this.CloseTime < 0 ? t.$CloseTime.html("已封盘") : t.$CloseTime.html(G.util.formatSecond(this.CloseTime, 2)), 0 <= this.DrawTime && t.$DrawTime.html(G.util.formatSecond(this.DrawTime, 3600 <= this.DrawTime ? 1 : 2)), t.looptime()
    }, i.prototype.looptime = function() {
        var i = this;
        this.timer && clearInterval(this.timer), this.stop_polling || (this.timer = setInterval(function() {
            0 < i.CloseTime && i.CloseTime--, 0 < i.DrawTime && i.DrawTime--, i.CloseTime < 0 ? (i.$CloseTime.html("已封盘"), doc.triggerHandler("updatestatus")) : i.$CloseTime.html(G.util.formatSecond(i.CloseTime, 2)), i.CloseTime == G.remindtime && i.playAudio(G.audio), 0 <= i.DrawTime ? i.$DrawTime.html(G.util.formatSecond(i.DrawTime, 3600 <= i.DrawTime ? 1 : 2)) : i.$DrawTime.html("")
        }, 1e3))
    }, i.prototype.playAudio = function(i) {
        this.audio && 0 != i && (this.audio.pause(), this.audio.src = "/Images/Default/alert_audio_" + i + ".mp3", this.audio.play())
    }, i.prototype.close = function() {
        this.sound.addClass("hide")
    }, i.prototype.destroy = function() {
        this.stop_polling = !0, this.timer && clearInterval(this.timer), this.timer_loop && clearTimeout(this.timer_loop)
    }, i
});
define("Stat/stat", [], function() {
    function t(t) {
        this.d = $(t), this.oddsDelta = G.oddsDelta || .005, this.data = t.json.Data, this.param = t.json.Param, this.PeriodId = this.data.CurrentPeriodNo, this.status = this.data.CurrentPeriod.IsOpened, this.is_allow_sell = this.data.IsAllowSell
    }
    return t.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                e.doSave(t)
            }
        }), this.betno = {}, this.tbody = $("#bd_stat_body"), this.tpl_list = $("#tpl_list").html(), this.bd_package_handicap_info = $("#bd_package_handicap_info"), this.tpl_package_handicap_info = $("#tpl_package_handicap_info").html(), this.bd_company_list = $("#bd_company_list"), this.tpl_company_list = $("#tpl_company_list").html(), this.bd_doubledragondata = $("#bd_doubledragondata"), this.tpl_doubledragondata = $("#tpl_doubledragondata").html(), this.bd_fantandata = $("#bd_fantandata"), this.tpl_fantandata = $("#tpl_fantandata").html(), this.bd_zonehedata = $("#bd_zonehedata"), this.tpl_zonehedata = $("#tpl_zonehedata").html(), this.odds_step = $("#odds_step").on("change", function() {
            e.oddsDelta = +this.value, G.oddsDelta = e.oddsDelta
        }).val(G.oddsDelta || this.oddsDelta), this.odds_step_val = +G.odds_step, this.subCompanyId = $("#subCompanyId").val(), this.summoney = $(".summoney", this.d), this.bd_periodinfo = $("#bd_periodinfo"), this.tpl_periodinfo = $("#tpl_periodinfo").html(), this.form = $("form", this.d), this.handicap = $("[name=handicapId]", this.form), this.d.on("click", ".subnav .item", function() {
            var t = $(this).data("href");
            e.subCompanyId ? G.util.setHash(t + "&subCompanyId=" + e.subCompanyId) : G.util.setHash(t)
        }), this.form.on("change", "select,:radio", function() {
            return "sel_timespan" === this.id ? (e.timespan = Number(this.value), void doc.triggerHandler("updateTimespan", [e.timespan])) : "subCompanyId" === this.id ? (e.subCompanyId = this.value, G.util.global_prop({
                key: "subcompanyid",
                val: this.value
            }), e.doRefreshPage({
                subCompanyId: e.subCompanyId
            }), !1) : void("marketTypeIds" !== this.name && e.refresh())
        }), this.d.on("change", ":radio[name=marketTypeIds]", function() {
            e.param.marketTypeIds = this.value, doc.triggerHandler("loop")
        }), this.d.on("click", ".fn-itemodds", function() {
            e.doChangeOdds(this)
        }), this.d.on("click", ".fn-refresh", function() {
            doc.triggerHandler("loop")
        }), this.d.on("click", ".fn-view", function() {
            e.doViewDetail(this)
        }), doc.on("refresh.liability", function() {
            e.refresh()
        }), this.d.on("click", ".fn-sell", function() {
            e.doSellBet(this)
        }), this.d.on("click", ".fn-company-sell", function() {
            return ("0" === e.subCompanyId || "undefined" == typeof e.subCompanyId) && void e.doCompanySellBet(this)
        }), this.d.on("click", ".fn-sell-detail", function() {
            var t = e.d[0].json.Data;
            G.util.setHash("#!stat.detail?&TodayProfit=" + t.TodayProfit + "&DrawPeriodId=" + t.LastDrawPeriodNo + "&PeriodNo=" + t.CurrentPeriodNo + "&MarketTypeIds=" + e.param.marketTypeIds)
        }), $("tr[class=betnos]", this.d).each(function(t) {
            var a = $(this);
            e.betno[this.id] = a.attr("oddsValue")
        })
    }, t.prototype.doSellBet = function(t) {
        this.is_allow_sell && (t = {
            betNo: (t = t.parentNode.parentNode).id || t.getAttribute("_id"),
            handicapId: this.handicap.val(),
            link: this.param.link,
            betChildIds: t.getAttribute("betchildids"),
            caller: 2,
            periodNo: this.PeriodId,
            handicapIds: this.data.HandicapIds
        }, $.dialog({
            title: "后台补货",
            width: 500,
            module: "monitor",
            html: "sellbet",
            json: "sellbet",
            param: t
        }))
    }, t.prototype.doCompanySellBet = function(t) {
        var a;
        this.is_allow_sell && (t = {
            betNo: (a = t.parentNode.parentNode).id || a.getAttribute("_id"),
            handicapId: this.handicap.val(),
            subCompanyId: this.subCompanyId,
            link: this.param.link,
            betChildIds: a.getAttribute("betchildids"),
            caller: 2,
            SellMoney: t.innerHTML
        }, $.dialog({
            title: "后台补货",
            module: "monitor",
            html: "companysellbet",
            json: "companysellbet",
            param: t
        }))
    }, t.prototype.doViewDetail = function(t) {
        t = {
            betNo: t.parentNode.parentNode.id,
            pagesize: 20,
            action: "stat.detail",
            subCompanyId: this.subCompanyId,
            betChildIds: t.parentNode.parentNode.getAttribute("betchildids")
        };
        $.dialog({
            title: "注单列表",
            width: 1080,
            module: "monitor",
            html: "detail",
            json: "detail",
            param: t
        })
    }, t.prototype.doChangeOdds = function(t) {
        var a, e;
        this.status && (a = this, e = t.parentNode.getAttribute("betno"), t = {
            oddsDelta: 1 == t.name ? this.oddsDelta : -1 * this.oddsDelta,
            subCompanyId: this.subCompanyId,
            periodNo: this.PeriodId
        }, e != undefined ? t.betNos = JSON.stringify([e]) : t.betNos = JSON.stringify(this.BETNOS), G.post({
            url: "/Monitor/UpdateOdds",
            data: t,
            success: function() {
                a.refresh()
            }
        }))
    }, t.prototype.refresh = function() {
        var a = this,
            t = this.form.serialize() + "&refresh=1";
        G.get({
            scope: this,
            url: "/Stat/GetBetData",
            data: t,
            success: function(t) {
                a.PeriodId && a.d && (a.PeriodId != t.Data.CurrentPeriodNo ? 0 == a.PeriodId || 0 == t.Data.CurrentPeriodNo ? G.util.reload() : (a.render(t), document.getElementById("PeriodId").innerHTML = t.Data.CurrentPeriodNo, a.PeriodId = t.Data.CurrentPeriodNo) : a.render(t), a.d[0].json = G.format.stat(t), document.getElementById("TodayProfit").innerHTML = G.util.format_profit_color(t.Data.TodayProfit))
            }
        })
    }, t.prototype.render = function(t) {
        var a = !1;
        t.Data.Status = t.Data.CurrentPeriod.IsOpened, this.data.CurrentPeriodNo != t.Data.CurrentPeriodNo && 1 == t.Data.CurrentPeriod.PeriodStatus || this.data.LastDrawPeriodNo != t.Data.LastDrawPeriodNo ? (this.doRefreshPage(), this.data.CurrentPeriodNo = t.Data.CurrentPeriodNo, this.data.LastDrawPeriodNo = t.Data.LastDrawPeriodNo, a = !0) : doc.triggerHandler("updateOpenTime", [t.Data]), a || (this.updatePeriodInfo(t), a = !1), this.setStatus(t.Data.CurrentPeriod.IsOpened), this.updateSumMoney(t), loadModule({
            html: this.tpl_list,
            jsondata: t,
            param: this.param,
            bd: this.tbody
        }), this.markChangedOdds(t)
    }, t.prototype.updatePeriodInfo = function(t) {
        t.defaultTimespan = this.timespan, loadModule({
            html: "/Htmls/Stat/periodinfo.html",
            bd: this.bd_periodinfo,
            jsondata: t,
            param: this.param
        })
    }, t.prototype.setStatus = function(t) {
        this.status != t && (this.status = t, this.d[t ? "removeClass" : "addClass"]("handicap-closed"))
    }, t.prototype.updateSumMoney = function(t) {
        var a = t.Data.SumMoney;
        this.summoney.each(function(t) {
            this.innerHTML = G.util.format_thousands(G.util.evenRound(a[t]))
        })
    }, t.prototype.markChangedOdds = function(t) {
        var e, d;
        this.data ? (d = 0, (e = this).PeriodId != t.Data.CurrentPeriodNo && (this.betno = {}), $.each(t.Data.Datas, function(t, a) {
            e.betno[a.BetNo] && e.betno[a.BetNo] != a.Odds && ($("#" + a.BetNo).addClass("flag-oddschange"), d++), e.betno[a.BetNo] = a.Odds
        }), d && this.status && this.d.addClass("oddschange").delay(5e3).queue(function() {
            e.d.removeClass("oddschange").dequeue()
        })) : G.util.reload()
    }, t.prototype.doRefreshPage = function(t) {
        var a = this,
            t = $.extend(this.param, t || {});
        G.get({
            url: "/Stat/GetBetData",
            data: t,
            success: function(t) {
                a.doUpdateDoubleDragonData(t), a.doUpdatePackageHandicapInfo(t), a.doUpdateCompanyList(t), a.render(t)
            }
        })
    }, t.prototype.doUpdateDoubleDragonData = function(t) {
        loadModule({
            html: this.tpl_doubledragondata,
            bd: this.bd_doubledragondata,
            jsondata: t,
            param: this.param
        })
    }, t.prototype.doUpdateFantanData = function(t) {
        loadModule({
            html: this.tpl_fantandata,
            bd: this.bd_fantandata,
            jsondata: t,
            param: this.param
        })
    }, t.prototype.doUpdatePackageHandicapInfo = function(t) {
        loadModule({
            html: this.tpl_package_handicap_info,
            bd: this.bd_package_handicap_info,
            jsondata: t,
            param: this.param
        })
    }, t.prototype.doUpdateCompanyList = function(t) {
        this.tpl_company_list && loadModule({
            html: this.tpl_company_list,
            bd: this.bd_company_list,
            jsondata: t,
            param: this.param
        })
    }, t
});