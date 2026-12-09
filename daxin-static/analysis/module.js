define("Account/hold_money_disocunt", ["jquery-ui"], function() {
    function t(t) {
        this.d = $(t), this.json = t.json, this.param = t.json.Param
    }
    return t.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                e.do_save(t)
            }
        }), this.tpl_list = $("#tpl_list", this.d).html(), this.tbody = $("#tbody", this.d), this.d.on("input", ".positive", function(t) {
            var e = this.value;
            e = (e = e.replace(/\D/g, "")).replace(/^0+(?=\d)/, ""), this.value = e
        }), this.d.on("focusin", ".MarketTypeId", function(t) {
            var e = $("#pre_set", this.d).prop("checked"),
                a = $("#pre_money", this.d).val();
            e && a && (this.value = a)
        }), this.d.on("change", ".fn-change-game", function() {
            e.get_data()
        }), this.get_data()
    }, t.prototype.get_data = function() {
        var e = this,
            t = {
                MemberId: $("#MemberId").val(),
                GameId: $("#GameId").val() || e.get_default_game_id()
            };
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Member/GetHoldMoneyDiscount",
            param: t,
            bd: $("#tbody"),
            jsonSuccess: function(t) {
                e.render_games(t.Data.Games)
            }
        })
    }, t.prototype.get_default_game_id = function() {
        return $("#ifr_main", window.top.document)[0].contentWindow.Global.GameId
    }, t.prototype.render_games = function(t) {
        var e = $("#GameId", this.d),
            a = e.val() || this.get_default_game_id(),
            o = "";
        $.each(t, function(t, e) {
            o += '<option value="' + e.GameId + '"' + (a && a == e.GameId ? " selected" : "") + ">" + e.GameName + "</option>"
        }), e.html(o)
    }, t.prototype.do_save = function() {
        var e = this,
            a = [];
        $.each($(".MarketTypeId"), function(t, e) {
            a.push({
                MarketTypeId: $(this).data("market-type-id"),
                DiscountRate: parseInt($(this).val())
            })
        });
        var o = {
            MemberId: $("#MemberId").val(),
            GameId: $("#GameId").val(),
            Data: a
        };

        function i(t) {
            $(":submit", e.form).prop("disabled", !0), G.post({
                url: "/Member/UpdateHoldMoneyDiscount",
                data: {
                    Data: JSON.stringify(o),
                    InfoS: t
                },
                fn: i,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(i)) : $.alert("保存成功!", function(t) {
                        $.close(t), $.close(e.INDEX)
                    })
                },
                complete: function() {
                    $(":submit", e.form).prop("disabled", !1)
                }
            })
        }
        Global.UseSafePassword ? G.util.usesafepassword(i) : i()
    }, t
});
define("Account/select_parent", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json
    }
    return t.prototype.init = function() {
        var a = this;
        this.ifr_main = $("#ifr_main"), this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                a.do_search(t)
            }
        }), $(this.form[0].MemberLevel).change(function() {
            a.do_search()
        }), this.paging = $(".paging", this.d).pagination({
            data: {
                pageIndex: this.json.Data.PageIndex,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Param.pagesize
            },
            done: function(t, e) {
                a.get_pagedata(t, e)
            }
        }), this.d.on("click", ".fn-addsub", function() {
            return a.setRouter(this), !1
        })
    }, t.prototype.get_pagedata = function(t, e) {
        var a = this;
        this.form[0].pagesize.value = e || this.form[0].pagesize.value;
        e = $.unparam(this.form.serialize());
        e.pageindex = t, e.create_level = this.json.Param.create_level, loadModule({
            html: $("#tpl_list").html(),
            json: "/Member/GetLowerMember",
            bd: $("#tbody"),
            param: e,
            jsonSuccess: function(t) {
                a.paging.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        recordCount: t.Data.RecordCount
                    }
                })
            }
        })
    }, t.prototype.do_search = function(t) {
        this.get_pagedata(1)
    }, t.prototype.setRouter = function(t) {
        this.ifr_main.attr("src") && (G.util.setHash(""), this.hash = t.name, t.name && G.util.emit("change_hash", "#!" + t.name))
    }, t
});
define("Account/submembers.log", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json
    }
    return t.prototype.init = function() {
        var o = this;
        this.form = $("form", this.d), this.pager = $("#pager", this.d).pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, a) {
                o.form[0].pageindex.value = t, o.form[0].pagesize.value = a, o.get_data()
            }
        })
    }, t.prototype.get_data = function() {
        var a = this,
            t = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list2").html(),
            json: "/Operator/GetLoginLog/",
            param: t,
            bd: $("#tbody", this.d),
            jsonSuccess: function(t) {
                a.pager.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        pageCount: t.Data.PageCount,
                        recordCount: t.Data.RecordCount
                    }
                })
            }
        })
    }, t
});
define("Account/submembers", [], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype.init = function() {
        this.d.on("click", ".fn-log", function(t) {
            var e = $(this).data("memberid");
            $.dialog({
                title: "日志",
                width: "600px",
                html: "/Htmls/Account/submembers-log.html",
                json: "/Operator/GetLoginLog",
                param: {
                    MemberId: e
                }
            })
        }), this.d.on("click", ".fn-reset_binding_otp", function(t) {
            var e = "确定解绑OTP " + $(this).data("levelname") + "管理员：" + $(this).data("account") + " 吗？",
                n = $(this).data("memberid");

            function o(t) {
                G.post({
                    url: "/Operator/ResetMemberBindingOtp",
                    data: {
                        MemberId: n,
                        InfoS: t
                    },
                    fn: o,
                    success: function(t) {
                        7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(o)) : $.alert("操作成功", function(t) {
                            $.close(t), $("#td_" + n).html("-")
                        })
                    }
                })
            }
            $.confirm(e, function(t) {
                Global.UseSafePassword ? G.util.usesafepassword(o) : o(), $.close(t)
            })
        })
    }, t
});
define("BindOTP/add_bindotp", [], function() {
    function i(i) {
        this.d = $(i)
    }
    return i.prototype = {
        init: function() {
            var t = this;
            this.form = $("form", this.d), this.form.validate({
                submitHandler: function(i) {
                    t.do_save(i)
                }
            }), $("#GaOtpCode").focus(), this.d.on("click", "#giveup", function() {
                $.close(t.INDEX)
            })
        },
        do_save: function(i) {
            var t = this,
                o = $.unparam(this.form.serialize());
            G.post({
                url: "/Member/BindGaOtpCode",
                data: o,
                success: function(i) {
                    $.close(t.INDEX), $.alert("保存成功"), G.util.emit("reload_game")
                }
            })
        }
    }, i
});
define("Followbet/add_followbet", [], function() {
    function e(e) {
        this.d = $(e), this.id = e.id, this.json = e.json
    }
    return e.prototype.init = function() {
        var o = this;
        this.form = $("form", this.d), this.form.validate({
            rules: this.setRules(),
            submitHandler: function(e) {
                var t = e.getAttribute("fn") || "doSave";
                o[t](e)
            }
        }), this.FollowBetTargetIds = $("#FollowBetTargetIds"), this.TargetMemberNames = $("#TargetMemberNames"), this.d.on("click", ".fn-list", function() {
            $.dialog({
                title: "选择账号",
                width: "800px",
                html: $("#tpl_members").html(),
                jsondata: {
                    Data: o.json.Data.Targets
                }
            })
        }), this.GameIds = $("[name=GameIds]", this.form), this.selectAllLotteries = $(".fn-select-all"), this.d.on("click", ".fn-select-all", function() {
            o.GameIds.prop("checked", $(this).prop("checked"))
        }), this.GameIds.on("click", function() {
            o.selectAllLotteries.prop("checked", o.GameIds.filter(":checked").length === o.GameIds.length)
        }), this.d.on("blur", '[_name="SafeCode"]', function() {
            var e = $(this).parent().siblings().find('[_name="SystemName"]');
            this.value || e.val("")
        }), "member_list" == this.id && (this.do_render_member(), this.d.on("change", "[name=memberlevel]", function() {
            o.do_render_member()
        }), this.d.on("click", "#all_members label input[type=checkbox]", function() {
            var e = this.name.split("_");
            o.json.Data[e[0]][e[1]].Selected = this.checked
        }), this.btn_confirm_member = $("#btn_confirm_member", this.d).on("click", function() {
            o.do_save_target_members()
        }))
    }, e.prototype.setRules = function() {
        for (var e, o = {}, n = ["SafeCode", "Account", "DispatchRate"], a = 0; a < 5; a++)
            for (e = 0; e < 3; e++) ! function(t) {
                o[n[e] + a] = {
                    required: function(e) {
                        return 0 !== t(e.parentNode.parentNode).find("input").filter(function() {
                            return "" !== this.value
                        }).length
                    }
                }
            }($);
        return o
    }, e.prototype.doSave = function(e) {
        var t = this.beforeSend();
        if (!t) return !1;
        var o = 0 == t.FollowBetSettingId ? "/FollowBet/AddFollowBetSetting" : "/FollowBet/UpdateFollowBetSetting",
            n = e;
        G.post({
            url: o,
            data: {
                Data: JSON.stringify(t)
            },
            success: function(e) {
                $.alert(e.Data + "保存成功", function() {
                    history.back()
                })
            },
            complete: function() {
                $(n).find(".follow_bet_members input").removeAttr("disabled"), $(n).find("input[type=submit]").prop("disabled", !1)
            }
        })
    }, e.prototype.beforeSend = function() {
        var e, t = [],
            o = {};
        if ("" === $("#FollowBetTargetIds").val()) return $.alert("请选择帐号"), !1;
        if ($('input[name="GameIds"]:checked').length < 1) return $.alert("请选择游戏"), !1;
        if ("" === $("#FollowBetRate").val()) return $.alert("必须输入跟投比例"), !1;
        var n = 0,
            a = !1;
        return $("#tbody tr", this.d).each(function(e) {
            return o = {}, $("input", this).each(function() {
                o[this.getAttribute("_name")] = this.value
            }), "" === o.SafeCode && "" === o.Account || ("" !== o.SafeCode && "" !== o.Account && "" === o.Password && "不修改请留空" !== $("input[name=Password" + e + "]").attr("placeholder") ? ($.alert("投注会员 " + o.Account + " 密码不得为空"), $("input[name=Password" + e + "]").focus(), !(a = !0)) : "" === o.DispatchRate ? ($.alert("投注会员 " + o.Account + " 分配比例不得为空"), !(a = !0)) : (n += parseFloat(o.DispatchRate), o.Info = callSecret(encodeURIComponent(o.Account) + "," + encodeURIComponent(o.Password) + "," + encodeURIComponent(o.SafeCode)), delete o.Account, delete o.Password, "" !== o.SafeCode && (delete o.SafeCode, t.push(o)), !0))
        }), !a && (t.length < 1 ? ($.alert("请添加投注会员"), !1) : 100 !== n ? ($.alert("投注会员分配比例总和不等于100"), !1) : (this.form.find(".follow_bet_members input").attr("disabled", "disabled"), this.form.find("input[type=submit]").prop("disabled", !0), this.form.find("#FollowBetName").val($.trim(this.form.find("#FollowBetName").val())), (e = $.unparam(this.form.serialize())).FollowBetTargetIds = e.FollowBetTargetIds.split(","), e.FollowBetMembers = t, e.GameIds = [], this.GameIds.filter(":checked").each(function() {
            e.GameIds.push(this.value)
        }), e.client = "fz-co-web/1.10.1", e))
    }, e.prototype.do_save_target_members = function() {
        var o = [],
            n = [];
        $.each(this.json.Data, function(e, t) {
            $.each(t, function(e, t) {
                t.Selected && (o.push(t.MemberId), n.push(t.Account + '<span class="red">' + t.MemberStatus + "</span>"))
            })
        }), this.FollowBetTargetIds.val(o.join(",")), this.TargetMemberNames.html(n.join(", ")), $.close(this.INDEX)
    }, e.prototype.do_render_member = function() {
        var e = this.form[0].memberlevel.value,
            o = $.trim(this.form[0].account.value),
            n = [];
        this.json.Data[e] && (n = JSON.parse(JSON.stringify(this.json.Data[e])));
        var a = 0;
        $.each(n, function(e, t) {
            a++, (-1 == t.Account.indexOf(o) || 150 < a) && (delete n[e], a--)
        }), loadModule({
            html: $("#tpl_members_item").html(),
            json: {
                Data: n
            },
            bd: $("#tbody_all_members"),
            param: {
                MemberLevel: e,
                OverMaxCount: 150 <= a
            }
        })
    }, e
});
define("Followbet/followbet", [], function() {
    function t(t) {
        this.d = $(t), this.id = t.id, this.timespan = 30, this.isRefreshing = !1
    }
    return t.prototype.init = function() {
        var s = this;
        this.tbody = $("#tbody"), this.tpl_list = $("#tpl_list").html(), this.second = $("#second"), this.d.on("click", ".fn-refresh", function() {
            return !s.isRefreshing && void s.loop(0)
        }), this.d.on("click", ".fn-delete", function() {
            if (s.isRefreshing) return !1;
            var i = $(this),
                o = i.parent().attr("id"),
                t = 1 === i.data("status") ? "此跟投项已启用，确定要删除吗？" : "确定删除此跟投项？";
            $.confirm(t, function() {
                clearTimeout(s.timer_loop), i.prop("disabled", !0).addClass("gray"), s.isDeleting = !0, G.post({
                    url: "/FollowBet/DeleteFollowBetSetting/",
                    data: {
                        followBetSettingId: o
                    },
                    success: function(t) {
                        var e;
                        1 === t.Status ? e = $.alert("操作成功", function() {
                            setTimeout(function() {
                                s.refreshAfterDelete(o, 5)
                            }, 300), $.close(e)
                        }) : (s.isDeleting = !1, i.prop("disabled", !1).removeClass("gray"), s.loop(s.timespan))
                    },
                    error: function() {
                        s.isDeleting = !1, i.prop("disabled", !1).removeClass("gray"), s.loop(s.timespan)
                    }
                })
            })
        }), this.d.on("click", ".fn-add", function() {
            return !s.isRefreshing && (5 == $("tr", s.tbody).length ? ($.alert("跟投配置最多增加五条"), !1) : void 0)
        }), this.d.on("click", ".fn-switch", function() {
            if (s.isRefreshing) return !1;
            var t = 0 == this.name ? "跟投软件是作为用户的辅助工具，使用过程中<span class='red'>有一定的不可预估风险</span>，不能保证用户的注单是能够百分百成功下注，请您知悉！如出现跟投异常情况，并对此给您造成的损失<span class='red'>不予负责</span>。<div class='mt10 red'>启用前的注单不于再跟</div><div class='mt10'>同意此协议，启用将立即开始投注，是否确定启用？</div>" : "已经产生的投注不撤销，是否确定停止？",
                e = this;
            "disabled" != $(this).attr("disabled") && $.confirm(t, function() {
                s.doStartStop(e)
            })
        }), this.d.on("click", ".fn-forcestop", function() {
            if (s.isRefreshing) return !1;
            var t = this;
            "disabled" != $(this).attr("disabled") && $.confirm("已经产生的投注不撤销，是否确定停止？", function() {
                s.doForceStop(t)
            })
        }), doc.on("stopPolling", function() {
            s.stop_polling = !0
        }), this.loop()
    }, t.prototype.loop = function(t) {
        if (clearTimeout(this.timer_loop), STOP_POLLING) return !1;
        var e = this,
            i = t != undefined ? t : this.timespan;
        e.second.val("刷新 " + i), 0 == i ? (e.refresh(), i = this.timespan, this.loop(i)) : this.timer_loop = setTimeout(function() {
            i--, e.loop(i)
        }, 1e3)
    }, t.prototype.refresh = function(e) {
        if (e = e || {}, this.isDeleting && !e.force || this.isRefreshing) return !1;
        var i = this;
        return this.isRefreshing = !0, loadModule({
            html: this.tpl_list,
            json: G.map.followbet.list[1],
            bd: this.tbody,
            jsonSuccess: function(t) {
                return i.isRefreshing = !1, e.onSuccess && e.onSuccess(t), t
            },
            jsonError: function() {
                i.isRefreshing = !1, e.onError && e.onError()
            }
        }), !0
    }, t.prototype.refreshAfterDelete = function(s, n) {
        var r = this;
        if (n <= 0) return this.isDeleting = !1, void this.loop(this.timespan);
        this.refresh({
            force: !0,
            onSuccess: function(t) {
                for (var e = t && t.Data && t.Data.Details || [], i = !1, o = 0; o < e.length; o++)
                    if (String(e[o].FollowBetSettingId) === String(s)) {
                        i = !0;
                        break
                    } i ? setTimeout(function() {
                    r.refreshAfterDelete(s, n - 1)
                }, 300) : (r.isDeleting = !1, r.loop(r.timespan))
            },
            onError: function() {
                r.isDeleting = !1, r.loop(r.timespan)
            }
        }) || setTimeout(function() {
            r.refreshAfterDelete(s, n)
        }, 200)
    }, t.prototype.doStartStop = function(t) {
        var e = this,
            i = {
                followBetSettingId: t.parentNode.id,
                followBetStatus: 0 == t.name ? 1 : 0
            };
        $(t).prop("disabled", !0).addClass("gray"), $(t).prop("disabled", !0).text("作业中"), G.post({
            url: "/FollowBet/ChangeStatus",
            data: i,
            success: function(t) {
                $.alert(t.Data), e.loop(0)
            }
        })
    }, t.prototype.doForceStop = function(t) {
        var e = this,
            i = {
                followBetSettingId: t.parentNode.id,
                followBetStatus: 0
            };
        $(t).prop("disabled", !0).addClass("gray"), $(t).prop("disabled", !0).text("作业中"), G.post({
            url: "/FollowBet/ChangeStatus",
            data: i,
            success: function(t) {
                $.alert(t.Data), e.loop(0)
            }
        })
    }, t.prototype.destroy = function() {
        this.timer_loop && clearTimeout(this.timer_loop)
    }, t
});
define("Followbet/log", ["jquery-calendar"], function() {
    function t(t) {
        this.d = $(t), this.json = t.json
    }
    return t.prototype.init = function() {
        var o = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function() {
                o.form[0].pageindex.value = 1, o.get_data()
            }
        }), this.LogDate = $("#LogDate").calendar().val(this.json.Data.LogDate), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, a) {
                o.form[0].pageindex.value = t, o.form[0].pagesize.value = a, o.get_data()
            }
        })
    }, t.prototype.get_data = function() {
        var a = this,
            t = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/FollowBet/GetFollowBetLog",
            param: t,
            bd: $("#tbody"),
            jsonSuccess: function(t) {
                a.pager.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        pageCount: t.Data.PageCount,
                        recordCount: t.Data.RecordCount
                    }
                })
            }
        })
    }, t
});
define("GameSort/gamesort", ["sortable"], function(e) {
    function t(e) {
        this.d = $(e), this.json = e.json
    }
    return t.prototype.init = function() {
        var t = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                t.do_save(e)
            }
        }), this.d.on("click", ".fn-moveup", function() {
            var e = $(this).parents(".game-item-div");
            0 != e.index() && (e.fadeOut().fadeIn(), e.prev().before(e))
        }), this.d.on("click", ".fn-movedown", function() {
            var e = $(this).parents(".game-item-div"),
                t = $(".fn-movedown").length;
            e.index() != t - 1 && (e.fadeOut().fadeIn(), e.next().after(e))
        }), this.d.on("click", ".fn-moveup,.fn-movedown", function(e) {
            return e.stopPropagation(), e.preventDefault(), !1
        }), this.d.on("click", ".fn-reset", function() {
            $.confirm("确定要重置?", function() {
                t.UnMemberGameSort()
            })
        }), this.d.on("click", ".fn-close", function() {
            $.close(t.INDEX)
        }), new e(document.getElementById("sortable"), {
            animation: 150
        })
    }, t.prototype.do_save = function(e) {
        if ($(".games-cb:checkbox:checked").length < 1) return $.alert("至少选择一个游戏"), !1;
        var o = [];
        $.each($(".games-cb"), function(e, t) {
            var n = {};
            n.GameId = $(t).attr("GameId"), n.Sort = e + 1, n.IsDisplay = $(t).prop("checked"), o.push(n)
        }), G.post({
            url: "/Games/SetMemberGameSort",
            data: {
                GameSort: JSON.stringify(o)
            },
            success: function(e) {
                location.reload()
            }
        })
    }, t.prototype.UnMemberGameSort = function() {
        G.post({
            url: "/Games/UnMemberGameSort",
            success: function(e) {
                location.reload()
            }
        })
    }, t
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
undefineddefine("Common/usesafepassword", [], function() {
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
        var o = this,
            n = encodeURIComponent(t.infos.value);
        G.get({
            url: "/Member/GetSafeCodeNonce",
            success: function(t) {
                t = t && 1 === t.Status && t.Data ? t.Data : "";
                o.param.fn(callSecret(n + (t ? ",N:" + t : ""))), $.close(o.INDEX)
            }
        })
    }, t
});
define("Member/ActualHoldRate", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json, this.param = t.json.Param
    }
    return t.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                a.do_save(t)
            }
        }), this.d.on("keydown", ":text", function(t) {
            var a = t.keyCode;
            return (!t.shiftKey && (47 < a && a < 58 || 95 < a && a < 106 || 46 == a || 8 == a || 9 == a || 13 == a || 37 == a || 39 == a) || 229 == a || 231 == a) && ("" != t.target.value || 48 != a && 96 != a)
        })
    }, t.prototype.do_save = function(a) {
        var e = this,
            o = {},
            s = [],
            t = $(".ActualHoldRate");

        function i(t) {
            a.btn_submit.disabled = !0, G.post({
                url: "/Member/UpdateActualHoldRate/",
                data: {
                    Data: JSON.stringify(o),
                    InfoS: t
                },
                fn: i,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(i)) : ($.close(e.INDEX), $.alert("保存成功"))
                },
                complete: function() {
                    a.btn_submit.disabled = !1
                }
            })
        }
        o.MemberId = this.param.memberid, $.each(t, function(t, a) {
            s.push({
                BalanceGroup: $(a).attr("BalanceGroup"),
                CompetitionId: $(a).attr("CompetitionId"),
                ActualHoldRate: $(a).val()
            })
        }), o.ActualHoldRateSetting = s, Global.UseSafePassword ? G.util.usesafepassword(i) : i()
    }, t
});
define("Member/login", [], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype = {
        init: function() {
            var a = this;
            document.forms[0].account.focus(), $(document.forms[0]).validate({
                submitHandler: function(t) {
                    a.do_save(t)
                }
            }), this.d.on("click", "#imgCaptcha", function() {
                a.get_captcha()
            }), this.checkCaptcha()
        },
        beforeSend: function(t, a) {
            var e = {},
                n = $('input[name="account"]').val(),
                c = $('input[name="password"]').val(),
                o = $('input[name="captcha"]').val();
            return a = a || "", e.Info = callSecret(encodeURIComponent(n) + "," + encodeURIComponent(c) + (a ? ",N:" + a : "")), e.captcha = o, e.Token = G.util.getQueryString("Token"), e
        },
        do_save: function(a) {
            var e = this,
                n = function(t) {
                    t = e.beforeSend(a, t || "");
                    G.get({
                        url: "/Member/DoLogin",
                        data: t,
                        bussiness: function(t) {
                            a.password.value = "", $.alert(t)
                        },
                        success: function(t) {
                            location.href = SESSIONID + "/App/Index"
                        }
                    })
                };
            G.get({
                url: "/Member/GetLoginNonce",
                success: function(t) {
                    n(t && 1 === t.Status && t.Data ? t.Data : "")
                },
                error: function() {
                    n("")
                }
            })
        },
        get_captcha: function() {
            $("#captcha").val(""), $("#imgCaptcha").removeClass("hide"), $.ajax({
                url: SESSIONID + "/Member/GetCaptcha",
                type: "get",
                dataType: "json",
                success: function(t) {
                    1 === t.Status ? $("#imgCaptcha").attr("src", "https://f1.safelogin.cc/Captcha/GetCaptcha?AppId=AppSSC&Token=" + t.Data) : alert(t.Data)
                }
            })
        },
        checkCaptcha: function() {
            $(".captchaContent").hasClass("hide") || $("#imgCaptcha").click()
        }
    }, t
});
define("Member/OddsGapSetting", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json, this.param = t.json.Param
    }
    return t.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                a.do_save(t)
            }
        }), this.d.on("change", ".fn-change-game", function() {
            var t = $(this).val();
            a.get_data(t)
        }), this.d.on("click", ".group-hd", function() {
            $(this).nextUntil("tr.group-hd").toggleClass("hide")
        })
    }, t.prototype.get_data = function(t) {
        loadModule({
            html: $("#tpl_odds_gap_setting_list").html(),
            json: "/Member/GetOddsGapSetting/",
            param: {
                MemberId: this.param.memberid,
                GameId: t
            },
            bd: $("#tbody", this.d)
        })
    }, t.prototype.do_save = function(a) {
        var e = this,
            s = {},
            i = [],
            t = $(".gap1");

        function n(t) {
            a.btn_submit.disabled = !0, G.post({
                url: "/Member/UpdateOddsGapSetting/",
                data: {
                    Data: JSON.stringify(s),
                    InfoS: t
                },
                fn: n,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(n)) : $.alert("保存成功")
                },
                complete: function() {
                    a.btn_submit.disabled = !1, e.get_data(s.GameId)
                }
            })
        }
        s.MemberId = this.param.memberid, s.GameId = $(".fn-change-game").val(), $.each(t, function(t, a) {
            i.push({
                MarketTypeId: $(a).attr("markettypeid"),
                Gap1: $(a).val(),
                Gap2: $("#" + $(a).attr("id").replace("gap1", "gap2")).val()
            })
        }), s.OddsGapSetting = i, Global.UseSafePassword ? G.util.usesafepassword(n) : n()
    }, t
});
define("Member/customAccount", [], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype = {
        init: function() {
            var e = this;
            this.form = $("form", this.d), this.form.validate({
                submitHandler: function(t) {
                    e.do_save(t)
                }
            })
        },
        beforeSend: function(t) {
            var e = {},
                n = $("#custom_account").val(),
                o = $("#old_password").val(),
                c = $("#new_pwd").val();
            return e.Info = callSecret(encodeURIComponent(n) + "," + encodeURIComponent(c) + "," + encodeURIComponent(o)), e
        },
        do_save: function(t) {
            var e = this,
                t = this.beforeSend(t);
            G.post({
                url: "/Member/SetCustomAccount",
                data: t,
                success: function(t) {
                    1 == t.Status && (e.d.data().mustchange ? location.href = SESSIONID + "/App/Index" : (e.form[0].reset(), $.alert("自定义帐号成功")))
                }
            })
        }
    }, t
});
define("Member/savedraw", [], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(t) {
                e.do_save(t)
            }
        }), this.amount = $(".amount", this.d), $("input[name = 'amount']").keyup(function(t) {
            1 < t.target.value.length && (t.target.value = e.check_input(t)), e.show_chinese_digits(t)
        }), this.d.on("click", ".save_drawtype", function() {
            var t = $(this).val();
            e.balanceLimitChange(t)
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
        var e = t.target.value.length;
        return 1 < e && !/^[1-9][0-9]+$/gi.test(t.target.value) ? t.target.value.substr(1, e) : t.target.value
    }, t.prototype.balanceLimitChange = function(t) {
        var a = "1" == t ? "不得大于上级金额" : "不得大于本级金额";
        $("1" == t ? ".parentBalance" : ".balance").each(function() {
            var t = $(this).attr("balance"),
                e = $(this).attr("balancegroup");
            $("#" + e + "_amount").attr("max", t).attr("rangeMsg", a)
        })
    }, t.prototype.do_save = function(e) {
        var t, a = this,
            i = $.unparam(this.form.serialize()),
            n = [];
        this.amount.each(function() {
            t = {
                Amount: this.value,
                BalanceGroup: parseInt(this.id)
            }, n.push(t)
        }), i.AmountList = n;
        var s = $.grep(i.AmountList, function(t, e) {
            return 0 < t.Amount
        });

        function o(t) {
            e.btn_savedraw.disabled = !0, G.post({
                url: "/Member/DoSaveDraw",
                data: {
                    Data: JSON.stringify(i),
                    InfoS: t
                },
                fn: o,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(o)) : ($.close(a.INDEX), $.alert("保存成功"), G.util.emit("reload_game"))
                },
                complete: function() {
                    e.btn_savedraw.disabled = !1
                }
            })
        }
        s && 0 !== s.length ? Global.UseSafePassword ? G.util.usesafepassword(o) : o() : $.alert("金额至少有一个大于0")
    }, t
});
define("Member/BindOtp", [], function() {
    function o(o) {
        this.d = $(o)
    }
    return o.prototype = {
        init: function() {
            var t = this;
            this.form = $("form", this.d), this.form.validate({
                submitHandler: function(o) {
                    t.do_save(o)
                }
            }), this.d.on("click", "#giveup", function(o) {
                t.giveup(o)
            }), 0 == IsBound && this.getQrCode()
        },
        getQrCode: function() {
            $("#google2faKey").val(""), G.get({
                url: "/Member/GetGaQrCode",
                success: function(o) {
                    1 === o.Status && ($("#google2fa-qrcode").attr("src", o.Data.QrCodeUrl), $("#google2faKey").val(o.Data.ManualEntryKey))
                }
            })
        },
        giveup: function(o) {
            var t = {
                btn: ["继续绑定", "暂不绑订"]
            };
            $.confirm("您明白及同意，取消双重身分验证，会使您暴露在账户及密码被盗的危险中", t, function(o) {
                $.close(o)
            }, function() {
                $.confirm("如需重新设置，请至(安全设置)页面进行绑定", t, function(o) {
                    $.close(o)
                }, function(o) {
                    $.close(o), G.post({
                        url: "/Member/SkipOtp",
                        success: function(o) {
                            location.href = SESSIONID + "/App/Index"
                        }
                    })
                })
            })
        },
        do_save: function(o) {
            var t = $.unparam(this.form.serialize());
            G.post({
                url: "/Member/DoGaOtpLogin",
                data: t,
                success: function(o) {
                    location.href = SESSIONID + "/App/Index"
                }
            })
        }
    }, o
});
define("Member/password", [], function() {
    function e(e) {
        this.d = $(e)
    }
    return e.prototype = {
        init: function() {
            var t = this;
            this.form = $("form", this.d), this.form.validate({
                submitHandler: function(e) {
                    t.do_save(e)
                }
            }), this.d.on("click", "#btn_extend", function() {
                $("#btn_extend").prop("disabled", !0), G.get({
                    url: "/Member/ExtendPassword",
                    success: function(e) {
                        $("#btn_extend").prop("disabled", !1), 1 == e.Status ? location.href = SESSIONID + "/App/Index" : ($(":password").val(""), alert(e.Data))
                    },
                    complete: function() {
                        $("#btn_extend").prop("disabled", !1)
                    }
                })
            })
        },
        beforeSend: function(e) {
            var t = {},
                n = $("#old_password").val(),
                o = $("#new_pwd").val();
            return t.Info = callSecret(encodeURIComponent(n) + "," + encodeURIComponent(o)), t
        },
        do_save: function(e) {
            var t = this,
                e = this.beforeSend(e);
            G.post({
                url: "/Member/ChangePassword",
                data: e,
                success: function(e) {
                    1 == e.Status && (t.d.data().mustchange ? location.href = SESSIONID + "/App/Index" : (t.form[0].reset(), $.alert("密码修改成功")))
                }
            })
        }
    }, e
});
define("Operator/operator.add", [], function() {
    function e(e) {
        this.d = $(e), this.json = e.json
    }
    return e.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d).each(function(e, t) {
            $(this).validate({
                submitHandler: function(e) {
                    a.do_save(e)
                }
            })
        }), this.item_group = $(".item-group", this.d), this.item_game = $(".item-game", this.d)
    }, e.prototype.do_save = function(e) {
        var t, a, o = this.item_group.filter(":checked");
        0 == o.length ? $.alert("未选择任何管理员组") : ((t = $.unparam($(e).serialize())).Remark = e.Remark.value, t.GroupId = $.makeArray(o).map(function(e) {
            return e.value
        }), o = this.item_game.filter(":checked"), t.GameId = $.makeArray(o).map(function(e) {
            return e.value
        }), t.Info = callSecret(encodeURIComponent(t.Account) + "," + encodeURIComponent(t.LoginPwd)), delete t.Account, delete t.LoginPwd, delete t.RePwd, a = function(e) {
            G.post({
                url: "/Operator/CreateOperator",
                data: {
                    Data: JSON.stringify(t),
                    InfoS: e
                },
                fn: a,
                success: function(e) {
                    7 == e.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(a)) : $.alert("保存成功", function(e) {
                        $.close(e), history.back()
                    })
                }
            })
        }, Global.UseSafePassword ? G.util.usesafepassword(a) : a())
    }, e
});
define("Operator/operator.edit", [], function() {
    function e(e) {
        this.d = $(e), this.json = e.json
    }
    return e.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d).each(function(e, t) {
            $(this).validate({
                submitHandler: function() {
                    a[t.getAttribute("fn")](t)
                }
            })
        }), this.item_group = $(".item-group", this.d), this.item_game = $(".item-game", this.d)
    }, e.prototype.edit_info = function(e) {
        var t = $.unparam($(e).serialize());
        t.Remark = e.Remark.value;
        var a = function(e) {
            G.post({
                url: "/Operator/UpdateOperator",
                data: {
                    Data: JSON.stringify(t),
                    InfoS: e
                },
                fn: a,
                success: function(e) {
                    7 == e.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(a)) : $.alert("保存成功")
                }
            })
        };
        Global.UseSafePassword ? G.util.usesafepassword(a) : a()
    }, e.prototype.edit_pwd = function(t) {
        var a = $.unparam($(t).serialize());

        function r(e) {
            G.post({
                url: "/Operator/UpdateOperatorPassword",
                data: {
                    Data: JSON.stringify(a),
                    InfoS: e
                },
                fn: r,
                success: function(e) {
                    7 == e.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(r)) : ($.alert("保存成功"), t.reset())
                }
            })
        }
        a.Info = callSecret(encodeURIComponent(a.MemberId) + "," + encodeURIComponent(a.LoginPwd)), delete a.MemberId, delete a.LoginPwd, delete a.RePwd, Global.UseSafePassword ? G.util.usesafepassword(r) : r()
    }, e.prototype.edit_group = function(e) {
        var t, a, r = this.item_group.filter(":checked");
        0 == r.length ? $.alert("未选择任何管理员组") : ((t = $.unparam($(e).serialize())).GroupId = $.makeArray(r).map(function(e) {
            return e.value
        }), r = this.item_game.filter(":checked"), t.GameId = $.makeArray(r).map(function(e) {
            return e.value
        }), a = function(e) {
            G.post({
                url: "/Operator/UpdateOperatorGroupMapping",
                data: {
                    Data: JSON.stringify(t),
                    InfoS: e
                },
                fn: a,
                success: function(e) {
                    7 == e.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(a)) : $.alert("保存成功")
                }
            })
        }, Global.UseSafePassword ? G.util.usesafepassword(a) : a())
    }, e
});
define("Operator/operator.companydata", [], function() {
    function a(a) {
        this.d = $(a), this.json = a.json
    }
    return a.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function() {
                e.form[0].pageindex.value = 1, e.get_data()
            }
        }), this.d.on("click", "#fn-companyid_submit", function() {
            e.update_data()
        }), this.pager = $("#pager", this.d).pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(a, t) {
                e.form[0].pageindex.value = a, e.form[0].pagesize.value = t, e.get_data()
            }
        })
    }, a.prototype.get_data = function() {
        var t = this,
            a = $.unparam(this.form.serialize()),
            e = $("#tpl_list_companydata").html(),
            o = $("#tbody", t.d);
        loadModule({
            html: e,
            json: "/Operator/GetOperatorCompanyData/",
            param: a,
            bd: o,
            jsonSuccess: function(a) {
                t.pager.pagination({
                    data: {
                        pageIndex: a.Data.PageIndex,
                        pageCount: a.Data.PageCount,
                        recordCount: a.Data.RecordCount
                    }
                })
            }
        })
    }, a.prototype.update_data = function() {
        var t = {};

        function e(a) {
            G.post({
                url: "/Operator/UpdateOperatorCompanyMapping/",
                data: {
                    Data: JSON.stringify(t),
                    InfoS: a
                },
                fn: e,
                success: function(a) {
                    7 == a.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(e)) : 1 == a.Status && (G.util.reload(), $.alert("保存成功"))
                }
            })
        }
        t.MemberId = $("[name='MemberId']").val(), t.SelectedCompanyId = $.makeArray($(".companyids:checked", this.d).map(function() {
            return this.value
        })), t.UnSelectedCompanyId = $.makeArray($(".companyids:not(:checked)", this.d).map(function() {
            return this.value
        })), Global.UseSafePassword ? G.util.usesafepassword(e) : e()
    }, a
});
define("Operator/operator.log", [], function() {
    function t(t) {
        this.d = $(t), this.id = t.id, this.json = t.json
    }
    return t.prototype.init = function() {
        var o = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function() {
                o.form[0].pageindex.value = 1, o.get_data()
            }
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, a) {
                o.form[0].pageindex.value = t, o.form[0].pagesize.value = a, o.get_data()
            }
        }), this.d.on("click", ".fn-back", function() {
            history.back()
        })
    }, t.prototype.get_data = function() {
        var a = this,
            t = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Operator/GetLoginLog/",
            param: t,
            bd: $("#tbody"),
            jsonSuccess: function(t) {
                a.pager.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        pageCount: t.Data.PageCount,
                        recordCount: t.Data.RecordCount
                    }
                })
            }
        })
    }, t
});
define("Operator/operator.list", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json
    }

    function o() {
        $(".listop").each(function() {
            var a = $(this).find("a");
            a.each(function(t) {
                t !== a.length - 1 && $(this).after(" |")
            })
        })
    }
    return t.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function() {
                e.form[0].pageindex.value = 1, e.get_data()
            }
        }), this.d.on("click", ".fn-disabled", function() {
            e.do_disabled(this)
        }), this.d.on("click", ".fn-unlock", function() {
            e.do_unlock(this)
        }), this.d.on("click", ".fn-isbindingip", function() {
            doc.triggerHandler("reset_binding_ip", {
                MemberId: $(this).data("memberid"),
                LevelName: "管理员",
                Account: $(this).data("account"),
                Operator: !0
            })
        }), this.d.on("click", ".btn_reset_binding_otp", function() {
            doc.triggerHandler("reset_binding_otp", {
                MemberId: $(this).data("memberid"),
                LevelName: "管理员",
                Account: $(this).data("account"),
                Operator: !0
            })
        }), this.d.on("click", ".fn-iscustomaccount", function() {
            doc.triggerHandler("iscustomaccount", $(this).data())
        }), this.d.on("click", ".fn-iscandelete", function() {
            doc.triggerHandler("iscandelete", $(this).data())
        }), this.d.on("click", ".fn-viewcompany", function() {
            var t = {};
            t.MemberId = $(this).data("memberid"), $.dialog({
                title: "选择公司",
                html: "/Htmls/Operator/list-companydata.html",
                json: "/Operator/GetOperatorCompanyData/",
                param: t,
                maxWidth: 600
            })
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, a) {
                e.form[0].pageindex.value = t, e.form[0].pagesize.value = a, e.get_data()
            }
        }), o()
    }, t.prototype.do_disabled = function(t) {
        var a = this,
            e = $(t).data(),
            o = 0 == e.state ? "/Operator/DisableOperator" : "/Operator/EnableOperator",
            n = function(t) {
                e.Infos = t, G.post({
                    url: o,
                    data: e,
                    fn: n,
                    success: function(t) {
                        7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(n)) : $.alert("操作成功", function(t) {
                            $.close(t), a.get_data()
                        })
                    }
                })
            };
        Global.UseSafePassword ? G.util.usesafepassword(n) : n()
    }, t.prototype.do_unlock = function(t) {
        var a, e = this,
            o = $(t).data();
        0 != o.state && (a = function(t) {
            o.Infos = t, G.post({
                url: "/Operator/UnlockOperator",
                data: o,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(a)) : $.alert("操作成功", function(t) {
                        $.close(t), e.get_data()
                    })
                }
            })
        }, Global.UseSafePassword ? G.util.usesafepassword(a) : a())
    }, t.prototype.get_data = function() {
        var a = this,
            t = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Operator/GetOperatorList",
            param: t,
            bd: $("#tbody"),
            jsonSuccess: function(t) {
                a.pager.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        pageCount: t.Data.PageCount,
                        recordCount: t.Data.RecordCount
                    }
                })
            },
            renderSuccess: function(t) {
                o()
            }
        })
    }, t
});
define("Notice/edit", [], function() {
    function e(e) {
        this.d = $(e), this.json = e.json
    }
    return e.prototype.init = function() {
        var c = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                c.do_save(e)
            }
        }), this.all_members_checkbox = $("#all_members :checkbox"), this.d.on("click", ".check-all", function() {
            c.all_members_checkbox.prop("checked", this.checked)
        }), this.d.on("click", "#all_members :checkbox", function() {
            var e = $("#all_members :checkbox:checked").length;
            $(".check-all").prop("checked", c.all_members_checkbox.length == e)
        }), this.all_companys_checkbox = $("#all_companys :checkbox"), this.d.on("click", ".check-all-company", function() {
            c.all_companys_checkbox.prop("checked", this.checked)
        }), this.d.on("click", "#all_companys :checkbox", function() {
            var e = $("#all_companys :checkbox:checked").length;
            $(".check-all-company").prop("checked", c.all_companys_checkbox.length == e)
        })
    }, e.prototype.do_save = function(e) {
        var c = this,
            o = $.unparam($(e).serialize());
        o.NoticeContent = e.NoticeContent.value, o.CompanyIds = $.map($(".company-item:checked"), function(e) {
            return +e.value
        }).join(",");
        var t = o.NoticeId ? "/Notice/UpdateNoticeData" : "/Notice/CreateNoticeData";

        function a(e) {
            G.post({
                url: t,
                data: {
                    data: JSON.stringify(o),
                    InfoS: e
                },
                fn: a,
                success: function(e) {
                    7 == e.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(a)) : $.alert("保存成功", function(e) {
                        $.close(e), $.close(c.INDEX), doc.triggerHandler("refresh")
                    })
                }
            })
        }
        Global.UseSafePassword ? G.util.usesafepassword(a) : a()
    }, e
});
define("Notice/list", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json, this.param = this.json.Param
    }
    return t.prototype.init = function() {
        var a = this;
        this.d.on("click", ".fn-add", function() {
            a.add_notice()
        }), this.d.on("click", ".fn-copy", function() {
            a.do_edit(this, "copy")
        }), this.d.on("click", ".fn-edit", function() {
            a.do_edit(this)
        }), this.d.on("click", ".fn-remove", function() {
            a.do_remove(this)
        }), this.d.on("change", "#CompanyId", function() {
            a.get_data()
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, o) {
                $.extend(a.param, {
                    pageindex: t,
                    pagesize: o
                }), a.get_data()
            }
        }), doc.bind("refresh.notice", function() {
            a.get_data()
        })
    }, t.prototype.get_data = function() {
        var o = this;
        this.param.CompanyId = $("#CompanyId").val(), loadModule({
            html: $("#tpl_list").html(),
            json: "/Notice/GetNoticeList/",
            param: this.param,
            bd: $("#tbody"),
            jsonSuccess: function(t) {
                o.pager.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        pageCount: t.Data.PageCount,
                        recordCount: t.Data.RecordCount
                    }
                })
            }
        })
    }, t.prototype.do_edit = function(t, o) {
        var a = o ? "拷贝新建公告" : "编辑公告";
        $.dialog({
            title: a,
            width: "650px",
            html: $("#tpl_notice_model").html(),
            json: "/Notice/GetNoticeData/",
            param: $.extend($(t).data(), {
                IsCopy: o
            })
        })
    }, t.prototype.do_remove = function(a) {
        var e = this;
        $.confirm("确定删除该项吗？", function(t) {
            function o(t) {
                G.post({
                    url: "/Notice/DeleteNoticeData/",
                    data: $.extend($(a).data(), {
                        InfoS: t
                    }),
                    fn: o,
                    success: function(t) {
                        7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(o)) : $.alert("删除成功", function(t) {
                            $.close(t), e.get_data()
                        })
                    }
                })
            }
            $.close(t), Global.UseSafePassword ? G.util.usesafepassword(o) : o()
        })
    }, t.prototype.add_notice = function() {
        $.dialog({
            json: 0 === Global.Level ? "/Notice/GetCompanies/" : "",
            title: "新增公告",
            width: "650px",
            html: $("#tpl_notice_model").html()
        })
    }, t
});
define("OperatorGroup/operatorgroup.edit", [], function() {
    function e(e) {
        this.d = $(e), this.json = e.json, this.groupid = this.json.Data.GroupId
    }
    return e.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d).each(function(e, t) {
            $(this).validate({
                submitHandler: function(e) {
                    a.do_save(e)
                }
            })
        }), this.d.on("click", ".fn-check-all", function() {
            var e = $(this).attr("type");
            $(":checkbox", $("#bd_permission_" + e)).prop("checked", 1 == this.name)
        }), doc.bind("pageready", function(e, t) {
            a.getPermission()
        }), this.getPermission()
    }, e.prototype.getPermission = function() {
        var t = this;
        G.post({
            url: "/Operator/GetPrivilegeList",
            data: {
                groupid: this.groupid
            },
            success: function(e) {
                e = t.format(e), loadModule({
                    html: $("#tpl_list").html(),
                    param: {
                        Data: e.Data.Common,
                        Type: "common"
                    },
                    bd: $("#bd_permission_common")
                })
            }
        })
    }, e.prototype.format = function(e) {
        var a, t = e.Data.Privileges,
            r = {},
            o = $("#lottery_list .item[domain].active").attr("gameid");
        return $.each(t, function(e, t) {
            if (2500 <= o && o < 2600) {
                if (Object.keys(t).forEach(function(e) {
                        "string" == typeof t[e] && (0 == Global.Level && (t[e] = t[e].replace("即时注单", "总控盘"), t[e] = t[e].replace("盈亏统计", "总虚盘"), t[e] = t[e].replace("注单数据", "总货明细"), t[e] = t[e].replace("操盘记录", "日志")), 1 == Global.Level && (t[e] = t[e].replace("即时注单", "实盘"), t[e] = t[e].replace("盈亏统计", "虚盘"), t[e] = t[e].replace("注单数据", "总货明细"), t[e] = t[e].replace("包牌即时注单", "包牌实盘"), t[e] = t[e].replace("操盘记录", "日志")), 1 < Global.Level && (t[e] = t[e].replace("即时注单", "拦货盘"), t[e] = t[e].replace("操盘记录", "日志"), t[e] = t[e].replace("注单数据", "总货明细")))
                    }), 0 == Global.Level && "总控盘(快速调赔)" == t.Name) return;
                if (1 == Global.Level) {
                    if ("跟投" == t.CategoryName) return;
                    if ("实盘(快速调赔)" == t.Name || "大项分类帐" == t.Name) return
                }
                if (2 <= Global.Level && ("盈亏统计" == t.CategoryName || "调赔记录" == t.CategoryName)) return
            }
            a = t.CategoryName, r[a] ? r[a].list.push(t) : r[a] = {
                name: t.CategoryName,
                list: [t]
            }
        }), delete e.Data.Privileges, e.Data.Common = r, $.each(e.Data.Common, function(e, t) {
            t.list.sort(function(e, t) {
                return e.ShowOrder - t.ShowOrder
            })
        }), e
    }, e.prototype.do_save = function(e) {
        var t = $.unparam($(e).serialize());
        t.Remark = e.Remark.value;
        var a = t.GroupId ? "/Operator/UpdateOperatorGroup" : "/Operator/CreateOperatorGroup",
            r = [];
        $.each(e.PrivilegeId, function() {
            this.checked && r.push(this.value)
        }), t.PrivilegeId = r;
        var o = function(e) {
            G.post({
                url: a,
                data: {
                    Data: JSON.stringify(t),
                    InfoS: e
                },
                fn: o,
                success: function(e) {
                    7 == e.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(o)) : $.alert("保存成功", function(e) {
                        $.close(e), t.GroupId || history.back()
                    })
                }
            })
        };
        Global.UseSafePassword ? G.util.usesafepassword(o) : o()
    }, e
});
define("OperatorGroup/operatorgroup.list", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json
    }

    function e() {
        $(".listop").each(function() {
            var o = $(this).find("a");
            o.each(function(t) {
                t !== o.length - 1 && $(this).after(" |")
            })
        })
    }
    return t.prototype.init = function() {
        var a = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function() {
                a.form[0].pageindex.value = 1, a.get_data()
            }
        }), this.d.on("click", ".fn-remove", function() {
            a.do_remove(this)
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, o) {
                a.form[0].pageindex.value = t, a.form[0].pagesize.value = o, a.get_data()
            }
        }), e()
    }, t.prototype.do_remove = function(a) {
        var e = this;
        $.confirm("确定删除该项吗?", function(t) {
            function o(t) {
                G.post({
                    url: "/Operator/DeleteOperatorGroup",
                    data: {
                        GroupId: a.name,
                        InfoS: t
                    },
                    fn: o,
                    success: function(t) {
                        7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(o)) : ($.alert("删除成功"), e.get_data())
                    }
                })
            }
            Global.UseSafePassword ? G.util.usesafepassword(o) : o()
        })
    }, t.prototype.get_data = function() {
        var o = this,
            t = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Operator/GetOperatorGroupList",
            param: t,
            bd: $("#tbody"),
            jsonSuccess: function(t) {
                o.pager.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        pageCount: t.Data.PageCount,
                        recordCount: t.Data.RecordCount
                    }
                })
            },
            renderSuccess: function(t) {
                e()
            }
        })
    }, t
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
RTSellReport = 4, RTSellLedger = 5, CTSellReportDefault = 20, CTSellReportOuter = 21, CTSellReportInner = 22, CTSellReportOuterDateSummary = 23, CTSellReportInnerMember = 24, CTSellReportInnerDateSummary = 25, CTSellLedgerDefault = 30, CTSellLedgerMain = 31, CTSellLedgerSub = 32, CTSellLedgerDateSummary = 33, define("Report/report.sell", ["jquery-calendar"], function() {
    function e(e) {
        this.d = $(e), this.json = e.json, this.param = this.json.Param, this.pagesize = null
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
        }), this.d.on("click", ".hover tr", function() {
            $(this).toggleClass("checked")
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
        $("[name='reportType']:checked", this.d).val() == RTSellReport ? G.util.setHash("#!report_sell.list?" + this.form.serialize()) : G.util.setHash("#!report_sell.ledger?" + this.form.serialize())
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
        var o = this;
        this.gameIds_hf = "", this.gameIds_six = "", this.parent_periodNo = this.param.periodNo, this.datepicker = $(".datepicker", this.d).calendar({
            done: function(e) {
                $("#periodNo").html('<option value="0">全部</option>'), o.get_period()
            }
        }).val(this.now()), this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                o.do_save(e)
            }
        }), null == this.param.gameIds && this.get_game_checklist(), this.game_list = $("#game_list").on("click", ".item", function() {
            "0" != this.getAttribute("id") && ($(this).addClass("active").siblings().removeClass("active"), "0" == o.parent_periodNo && (o.param.periodNo = "0"), o.get_data({
                pageindex: 1,
                pagesize: o.pagesize,
                gameId: this.id,
                periodNo: o.param.periodNo
            }))
        }), this.d.on("click", ".fn-view-report", function() {
            o.viewreport(this)
        }), this.d.on("click", ".fn-view-myhold", function() {
            o.viewmyhold(this)
        }), this.d.on("click", ".fn-view-ledger", function() {
            o.view_ledger(this)
        }), this.d.on("change", ".checkbox_game", function() {
            o.is_select_all()
        }), this.d.on("click", ".fn-date", function() {
            var t = this;
            o.datepicker.each(function(e) {
                this.value = o.get_date(t.name)[e]
            }), o.get_period()
        }), this.d.on("click", ".fn-view-serial", function() {
            $.dialog({
                title: "玩法明细",
                width: "650px",
                html: $("#tpl_serial").html(),
                json: "/Report/GetReportBetDetailSerial",
                param: $.extend(o.param, $.unparam(this.name))
            })
        }), this.d.on("click", ".fn-view-serial-marksix", function() {
            var e = JSON.parse(JSON.stringify(o.param)),
                t = o.json,
                a = $(this).data("index");
            $.dialog({
                title: "玩法明细",
                width: "1400px",
                html: $("#tpl_serial_marksix").html(),
                json: "/Report/GetReportBetDetailSerial",
                param: $.extend(e, $.unparam(this.name)),
                jsonSuccess: function(n) {
                    return n.Data.LevelHigh = t.Data.LevelHigh, n.Data.LevelLow = t.Data.LevelLow, n.Data.HandicapId = t.Data.DataList[a].HandicapId, n.Data.MemberWaterRate = t.Data.DataList[a].MemberWaterRate, n.Data.SettleStatus = t.Data.DataList[a].SettleStatus, n.Data.IsCancel = t.Data.DataList[a].IsCancel, $.each(n.Data.ChildDatas, function(e, t) {
                        t.Parent = [], 2122 != n.Data.BetNo && 2132 != n.Data.BetNo || (t.FinalOddsIdx = 1);
                        for (e = 9; 0 < e; e--) {
                            var a = "";
                            0 == t["Lv" + e + "Id"] ? a = "-" : (a = 2 == t.FinalOddsIdx ? t["Lv" + e + "Odds2"] : t["Lv" + e + "Odds1"], 0 < t.Odds2 && (2122 == n.Data.BetNo || 2132 == n.Data.BetNo) && (a += "<br/>" + t["Lv" + e + "Odds2"])), t.Parent.push(a)
                        }
                        var o = 2 == t.FinalOddsIdx ? t.CompanyOdds2 : t.CompanyOdds1,
                            r = 2 == t.FinalOddsIdx ? t.BackendMaxOdds2 : t.BackendMaxOdds1;
                        t.Parent.push(o + (0 < t.Odds2 && (2122 == n.Data.BetNo || 2132 == n.Data.BetNo) ? "<br/>" + t.CompanyOdds2 : "")), t.Parent.push(r + (0 < t.Odds2 && (2122 == n.Data.BetNo || 2132 == n.Data.BetNo) ? "<br/>" + t.BackendMaxOdds2 : ""))
                    }), n
                }
            })
        }), this.d.on("click", ".fn-toggle-hide", function() {
            o.d.toggleClass(this.name)
        }), this.d.on("click", ".fn-path-back", function() {
            var e = $("a", this.parentNode);
            e.last().length ? (o.param.gameId = "", "0" == o.parent_periodNo && (o.param.periodNo = "0"), delete o.param.reportResult, delete o.param.betway, e.last().click()) : G.util.setHash("#!" + this.name)
        }), this.d.on("click", ".hover tr", function() {
            $(this).toggleClass("checked")
        }), this.d.on("change", ".fn-changeResultType", function() {
            var e = {},
                t = $("#reportresult", this.d).val();
            t && (e.reportResult = t);
            t = $("#betway", this.d).val();
            t && (e.betway = t), e.pageindex = 1, e.pagesize = o.pagesize, o.get_data(e)
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize
            },
            done: function(e, t) {
                o.pagesize = t, o.get_data({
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
                o.pagesize = t, o.get_summary_data({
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
                o.pagesize = t, o.get_ledger_summary_data({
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
                o.pagesize = t, o.get_member_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.d.on("click", ".btn_select_all", function() {
            o.game_select_hf(!0), o.game_select_six(!0), o.game_select_seven(!0), o.game_select_competition(!0), o.game_bingo(!0), o.get_period(), $(".btn_select_none").removeClass("btn"), $(".btn_select_all").addClass("btn"), $(".checkbox_all").prop("checked", !0), $(".checkbox_all_none").prop("checked", !1)
        }), this.d.on("click", ".btn_select_none", function() {
            o.game_select_hf(!1), o.game_select_six(!1), o.game_select_seven(!1), o.game_select_competition(!1), o.game_bingo(!1), o.get_period(), $(".btn_select_none").addClass("btn"), $(".btn_select_all").removeClass("btn"), $(".checkbox_all").removeAttr("checked"), $(".checkbox_all_none").prop("checked", !0)
        }), this.d.on("click", "[balancegroup_all=1]", function() {
            this.checked && (o.game_select_hf(!0), o.get_period(), $("[balancegroup_all_none=1]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=1]", function() {
            this.checked && (o.game_select_hf(!1), o.get_period(), $("[balancegroup_all=1]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=3]", function() {
            this.checked && (o.game_select_six(!0), o.get_period(), $("[balancegroup_all_none=3]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=3]", function() {
            this.checked && (o.game_select_six(!1), o.get_period(), $("[balancegroup_all=3]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=4]", function() {
            this.checked && (o.game_select_seven(!0), o.get_period(), $("[balancegroup_all_none=4]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=4]", function() {
            this.checked && (o.game_select_seven(!1), o.get_period(), $("[balancegroup_all=4]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=7]", function() {
            this.checked && (o.game_select_competition(!0), o.get_period(), $("[balancegroup_all_none=7]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=7]", function() {
            this.checked && (o.game_select_competition(!1), o.get_period(), $("[balancegroup_all=7]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=8]", function() {
            this.checked && (o.game_bingo(!0), o.get_period(), $("[balancegroup_all_none=8]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=8]", function() {
            this.checked && (o.game_bingo(!1), o.get_period(), $("[balancegroup_all=8]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        })
    }, e.prototype.get_period = function() {
        var e = $("[gameGroup=1]:checked").length + $("[gameGroup=3]:checked").length + $("[gameGroup=4]:checked").length + $("[gameGroup=7]:checked").length + $("[gameGroup=8]:checked").length,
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
            },
            jsonSuccess: function(e) {
                $(".tr_periodNo .name").html(2600 <= t && t < 2700 ? "赛事" : "期数")
            }
        }) : $("#periodNo").html('<option value="0">全部</option>')
    }, e.prototype.viewreport = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            a = $.extend({}, this.param, t);
        a.pageindex = 1, a.pagesize = a.pagesize || 100, delete a.gameId, 0 == t.childtype || 1 == t.childtype || 2 == t.childtype || 4 == t.childtype ? G.util.setHash("#!total_report.list?" + $.param(a)) : 3 == t.childtype ? G.util.setHash("#!total_report.detail?" + $.param(a) + "&RecordCount=" + e.getAttribute("recordcount")) : 5 == t.childtype ? (a.startDate = t.reportday, a.endDate = t.reportday, G.util.setHash("#!total_report.detail?" + $.param(a))) : 6 == t.childtype && G.util.setHash("#!total_report.member_summary?" + $.param(a))
    }, e.prototype.view_ledger = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            e = $.extend({}, this.param, t);
        e.pageindex = 1, e.pagesize = e.pagesize || 100, 0 < t.betno ? G.util.setHash("#!total_report.detail?" + $.param(e)) : 0 < t.ledgerlargerid ? G.util.setHash("#!total_report.larger|ledger?" + $.param(e)) : 0 < t.marketcategoryid && G.util.setHash("#!total_report.ledger?" + $.param(e))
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
        var r = o.getFullYear(),
            n = o.getMonth(),
            l = o.getDay() || 7;
        return 1 == e ? [t = this.now(), t] : 2 == e ? [t = this.now(new Date(o.getTime() - a)), t] : 3 == e ? [t = this.now(new Date(o.getTime() - a * (l - 1))), this.now(new Date(o.getTime() + a * (7 - l)))] : 4 == e ? [t = this.now(new Date(o.getTime() - a * (l - 1 + 7))), this.now(new Date(o.getTime() - a * l))] : 5 == e ? [t = this.now(new Date(r, n, 1)), this.now(new Date(r, n + 1, 0))] : 6 == e ? [t = this.now(new Date(r, n - 1, 1)), this.now(new Date(r, n, 0))] : void 0
    }, e.prototype.do_save = function() {
        this.gameIds = $.makeArray($(".checkbox_game:checked").map(function() {
            return this.value
        })).toString();
        var e = $(this.form).find(":visible").serialize(),
            t = +$("[name='reportType']:checked", this.d).val();
        e += "&start=" + this.form[0].startDate.value + "&end=" + this.form[0].endDate.value + "&gameIds=" + this.gameIds, 0 == t ? G.util.setHash("#!total_report.list?" + this.form.serialize() + e) : 3 == t ? G.util.setHash("#!total_report.myhold|list?" + this.form.serialize() + e) : G.util.setHash("#!total_report.ledger?" + this.form.serialize() + e)
    }, e.prototype.get_data = function(e) {
        var t = this,
            a = $("#game_list").find(".item.active").attr("id");
        !e.gameId && a && (e.gameId = a), loadModule({
            html: $("#tpl_list").html(),
            json: "/Report/GetReportBetDetail",
            param: $.extend(this.param, e),
            bd: $("#tbody"),
            jsonSuccess: function(e) {
                t.json.Data = e.Data, t.pager.pagination({
                    data: {
                        pageIndex: e.Data.PageIndex,
                        pageCount: e.Data.PageCount,
                        recordCount: e.Data.RecordCount
                    }
                }), $("#period_th").html(2600 <= e.Data.CurrentGameId && e.Data.CurrentGameId < 2700 ? "赛事" : "期数")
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
                    2500 <= t.GameId && t.GameId < 2600 ? a.gameGroup = 4 : 2 == t.BalanceGroup ? a.gameGroup = 3 : a.gameGroup = t.BalanceGroup, o[t.gameGroup] || (o[t.gameGroup] = []), o[t.gameGroup].push(t)
                }), e.Data = {}, e.Data.Group = o, e.Data.gameGroupName = {
                    1: "高频彩游戏",
                    3: "六合彩游戏",
                    4: "七星彩游戏",
                    7: "对战彩游戏",
                    8: "宾果彩游戏"
                }, e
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
                });
                var r = $("[gameGroup=4]");
                $.each(r, function(e, t) {
                    r[e].checked = !0
                });
                var n = $("[gameGroup=7]");
                $.each(n, function(e, t) {
                    n[e].checked = !0
                });
                var l = $("[gameGroup=8]");
                $.each(l, function(e, t) {
                    l[e].checked = !0
                }), 0 == o.length && 0 == r.length && 0 == n.length && (0 < a.length || 0 < l.length) ? $(".reportType2").removeClass("hide") : $(".reportType2").addClass("hide"), 0 == a.length && 0 == l.length && 0 == r.length && 0 == n.length && 0 < o.length ? $(".reportType6").removeClass("hide") : $(".reportType6").addClass("hide"), 0 == a.length && 0 == l.length && 0 == o.length && 0 == n.length && 0 < r.length ? $(".reportType7").removeClass("hide") : $(".reportType7").addClass("hide"), 0 == r.length && (0 < o.length || 0 < a.length || 0 < l.length || 0 < n.length) ? $(".reportType3").removeClass("hide") : $(".reportType3").addClass("hide"), t.is_select_all(), t.get_period()
            }
        })
    }, e.prototype.game_select_hf = function(a) {
        var o = $("[gameGroup=1]"),
            e = $("[gameGroup=3]:checked"),
            t = $("[gameGroup=4]:checked"),
            r = $("[gameGroup=7]:checked"),
            n = $("[gameGroup=8]:checked"),
            l = 0;
        $.each(o, function(e, t) {
            1 == a && l++, o[e].checked = a
        }), 0 < t.length && e.length < 1 && l < 1 && r < 1 && n < 1 ? $(".reportType7").removeClass("hide") : 0 < e.length && t.length < 1 && l < 1 && r < 1 && n < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : (0 < l || 0 < n) && e.length < 1 && t.length < 1 && r < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < t.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_select_six = function(a) {
        var o = $("[gameGroup=3]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=4]:checked"),
            r = $("[gameGroup=7]:checked"),
            n = $("[gameGroup=8]:checked"),
            l = 0;
        $.each(o, function(e, t) {
            1 == a && l++, o[e].checked = a
        }), 0 < t.length && l.length < 1 && e < 1 && r < 1 && n < 1 ? $(".reportType7").removeClass("hide") : 0 < l.length && t.length < 1 && e < 1 && r < 1 && n < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : (0 < e || 0 < n) && l.length < 1 && t.length < 1 && r < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < t.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_select_seven = function(a) {
        var o = $("[gameGroup=4]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=3]:checked"),
            r = $("[gameGroup=7]:checked"),
            n = $("[gameGroup=8]:checked"),
            l = 0;
        $.each(o, function(e, t) {
            1 == a && l++, o[e].checked = a
        }), 0 < l.length && t.length < 1 && e < 1 && r < 1 && n < 1 ? $(".reportType7").removeClass("hide") : 0 < t.length && l.length < 1 && e < 1 && r < 1 && n < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : (0 < e || 0 < n) && t.length < 1 && l.length < 1 && r < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < l ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_select_competition = function(a) {
        var o = $("[gameGroup=7]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=3]:checked"),
            r = $("[gameGroup=4]:checked"),
            n = $("[gameGroup=8]:checked"),
            l = 0;
        $.each(o, function(e, t) {
            1 == a && l++, o[e].checked = a
        }), 0 < r.length && t.length < 1 && e < 1 && l < 1 && n < 1 ? $(".reportType7").removeClass("hide") : 0 < t.length && r.length < 1 && e < 1 && l < 1 && n < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : (0 < e || 0 < n) && t.length < 1 && r.length < 1 && l < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < r.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_bingo = function(a) {
        var o = $("[gameGroup=8]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=3]:checked"),
            r = $("[gameGroup=4]:checked"),
            n = $("[gameGroup=7]:checked"),
            l = 0;
        $.each(o, function(e, t) {
            1 == a && l++, o[e].checked = a
        }), 0 < r.length && t.length < 1 && e < 1 && n < 1 && l < 1 ? $(".reportType7").removeClass("hide") : 0 < t.length && r.length < 1 && e < 1 && n < 1 && l < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : (0 < e || 0 < l) && t.length < 1 && r.length < 1 && n < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < r.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.is_select_all = function() {
        var e = $("[gameGroup=1]"),
            t = $("[gameGroup=3]"),
            a = $("[gameGroup=4]"),
            o = $("[gameGroup=7]"),
            r = $("[gameGroup=8]"),
            n = e.length + t.length + a.length + o.length + r.length,
            l = $("[gameGroup=1]:checked").length,
            s = $("[gameGroup=3]:checked").length,
            p = $("[gameGroup=4]:checked").length,
            i = $("[gameGroup=7]:checked").length,
            d = $("[gameGroup=8]:checked").length,
            c = l + s + p + i + d,
            h = +$("[name='reportType']:checked", this.d).val();
        l != e.length ? ($("[balancegroup_all=1]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != l && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=1]").prop("checked", !1)), 0 == l && $("[balancegroup_all_none=1]").prop("checked", !0)) : $("[balancegroup_all=1]").prop("checked", !0), s != t.length ? ($("[balancegroup_all=3]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != s && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1)), 0 == s && $("[balancegroup_all_none=3]").prop("checked", !0)) : ($("[balancegroup_all=3]").prop("checked", !0), 0 != s && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1))), p != a.length ? ($("[balancegroup_all=4]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != p && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=4]").prop("checked", !1)), 0 == p && $("[balancegroup_all_none=4]").prop("checked", !0)) : ($("[balancegroup_all=4]").prop("checked", !0), 0 != p && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=4]").prop("checked", !1))), i != o.length ? ($("[balancegroup_all=7]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != i && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=7]").prop("checked", !1)), 0 == i && $("[balancegroup_all_none=7]").prop("checked", !0)) : ($("[balancegroup_all=7]").prop("checked", !0), 0 != i && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=7]").prop("checked", !1))), d != r.length ? ($("[balancegroup_all=8]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != d && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=8]").prop("checked", !1)), 0 == d && $("[balancegroup_all_none=8]").prop("checked", !0)) : $("[balancegroup_all=8]").prop("checked", !0), 0 < p && s < 1 && l < 1 && i < 1 && d < 1 ? $(".reportType7").removeClass("hide") : 0 < s && p < 1 && l < 1 && i < 1 && d < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : (0 < l || 0 < d) && s < 1 && p < 1 && i < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < p ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), 0 < s && 0 == p && 0 == l && 0 == d && 0 == i && 0 == d || 10 != h || $("input[name=reportType][value=0]").prop("checked", !0), n === c && $(".btn_select_all").addClass("btn"), 0 === c && $(".btn_select_none").addClass("btn"), this.get_period()
    }, e.prototype.destroy = function() {
        $(".date_selector").css("display", "none")
    }, e
});
undefinedRTSellReport = 4, RTSellLedger = 5, CTSellReportDefault = 20, CTSellReportOuter = 21, CTSellReportInner = 22, CTSellReportOuterDateSummary = 23, CTSellReportInnerMember = 24, CTSellReportInnerDateSummary = 25, CTSellLedgerDefault = 30, CTSellLedgerMain = 31, CTSellLedgerSub = 32, CTSellLedgerDateSummary = 33, define("ProfitReport/report.sell", ["jquery-calendar"], function() {
    function e(e) {
        this.d = $(e), this.json = e.json, this.param = this.json.Param, this.pagesize = null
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
        }), this.d.on("click", ".hover tr", function() {
            $(this).toggleClass("checked")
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
        $("[name='reportType']:checked", this.d).val() == RTSellReport ? G.util.setHash("#!report_sell.list?" + this.form.serialize()) : G.util.setHash("#!report_sell.ledger?" + this.form.serialize())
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
undefineddefine("ProfitReport/packagelist", [], function() {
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
define("ProfitReport/totalreport", ["jquery-calendar"], function() {
    function e(e) {
        this.d = $(e), this.id = e.id, this.json = e.json, this.param = this.json.Param, this.pagesize = null
    }
    return e.prototype.init = function() {
        var o = this;
        this.gameIds_hf = "", this.gameIds_six = "", this.parent_periodNo = this.param.periodNo, this.datepicker = $(".datepicker", this.d).calendar({
            done: function(e) {
                $("#periodNo").html('<option value="0">全部</option>'), o.get_period()
            }
        }).val(this.now()), this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                o.do_save(e)
            }
        }), null == this.param.gameIds && this.get_game_checklist(), this.game_list = $("#game_list").on("click", ".item", function() {
            "0" != this.getAttribute("id") && ($(this).addClass("active").siblings().removeClass("active"), "0" == o.parent_periodNo && (o.param.periodNo = "0"), o.get_data({
                pageindex: 1,
                pagesize: o.pagesize,
                gameId: this.id,
                periodNo: o.param.periodNo
            }))
        }), this.d.on("click", ".fn-view-report", function() {
            o.viewreport(this)
        }), this.d.on("click", ".fn-view-myhold", function() {
            o.viewmyhold(this)
        }), this.d.on("click", ".fn-view-ledger", function() {
            o.view_ledger(this)
        }), this.d.on("change", ".checkbox_game", function() {
            o.is_select_all()
        }), this.d.on("click", ".fn-date", function() {
            var t = this;
            o.datepicker.each(function(e) {
                this.value = o.get_date(t.name)[e]
            }), o.get_period()
        }), this.d.on("click", ".fn-view-serial", function() {
            $.dialog({
                title: "玩法明细",
                width: "650px",
                html: $("#tpl_serial").html(),
                json: "/Report/GetReportBetDetailSerial",
                param: $.extend(o.param, $.unparam(this.name))
            })
        }), this.d.on("click", ".fn-view-serial-marksix", function() {
            var e = JSON.parse(JSON.stringify(o.param)),
                t = o.json,
                a = $(this).data("index");
            $.dialog({
                title: "玩法明细",
                width: "1400px",
                html: $("#tpl_serial_marksix").html(),
                json: "/Report/GetReportBetDetailSerial",
                param: $.extend(e, $.unparam(this.name)),
                jsonSuccess: function(n) {
                    return n.Data.LevelHigh = t.Data.LevelHigh, n.Data.LevelLow = t.Data.LevelLow, n.Data.HandicapId = t.Data.DataList[a].HandicapId, n.Data.MemberWaterRate = t.Data.DataList[a].MemberWaterRate, n.Data.SettleStatus = t.Data.DataList[a].SettleStatus, n.Data.IsCancel = t.Data.DataList[a].IsCancel, $.each(n.Data.ChildDatas, function(e, t) {
                        t.Parent = [], 2122 != n.Data.BetNo && 2132 != n.Data.BetNo || (t.FinalOddsIdx = 1);
                        for (e = 9; 0 < e; e--) {
                            var a = "";
                            0 == t["Lv" + e + "Id"] ? a = "-" : (a = 2 == t.FinalOddsIdx ? t["Lv" + e + "Odds2"] : t["Lv" + e + "Odds1"], 0 < t.Odds2 && (2122 == n.Data.BetNo || 2132 == n.Data.BetNo) && (a += "<br/>" + t["Lv" + e + "Odds2"])), t.Parent.push(a)
                        }
                        var o = 2 == t.FinalOddsIdx ? t.CompanyOdds2 : t.CompanyOdds1,
                            r = 2 == t.FinalOddsIdx ? t.BackendMaxOdds2 : t.BackendMaxOdds1;
                        t.Parent.push(o + (0 < t.Odds2 && (2122 == n.Data.BetNo || 2132 == n.Data.BetNo) ? "<br/>" + t.CompanyOdds2 : "")), t.Parent.push(r + (0 < t.Odds2 && (2122 == n.Data.BetNo || 2132 == n.Data.BetNo) ? "<br/>" + t.BackendMaxOdds2 : ""))
                    }), n
                }
            })
        }), this.d.on("click", ".fn-toggle-hide", function() {
            o.d.toggleClass(this.name)
        }), this.d.on("click", ".fn-path-back", function() {
            var e = $("a", this.parentNode);
            e.last().length ? (o.param.gameId = "", "0" == o.parent_periodNo && (o.param.periodNo = "0"), delete o.param.reportResult, delete o.param.betway, e.last().click()) : G.util.setHash("#!" + this.name)
        }), this.d.on("click", ".hover tr", function() {
            $(this).toggleClass("checked")
        }), this.d.on("change", ".fn-changeResultType", function() {
            var e = {},
                t = $("#reportresult", this.d).val();
            t && (e.reportResult = t);
            t = $("#betway", this.d).val();
            t && (e.betway = t), e.pageindex = 1, e.pagesize = o.pagesize, o.get_data(e)
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize
            },
            done: function(e, t) {
                o.pagesize = t, o.get_data({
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
                o.pagesize = t, o.get_summary_data({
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
                o.pagesize = t, o.get_ledger_summary_data({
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
                o.pagesize = t, o.get_member_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.d.on("click", ".btn_select_all", function() {
            o.game_select_hf(!0), o.game_select_six(!0), o.game_select_seven(!0), o.game_select_competition(!0), o.get_period(), $(".btn_select_none").removeClass("btn"), $(".btn_select_all").addClass("btn"), $(".checkbox_all").prop("checked", !0), $(".checkbox_all_none").prop("checked", !1)
        }), this.d.on("click", ".btn_select_none", function() {
            o.game_select_hf(!1), o.game_select_six(!1), o.game_select_seven(!1), o.game_select_competition(!1), o.get_period(), $(".btn_select_none").addClass("btn"), $(".btn_select_all").removeClass("btn"), $(".checkbox_all").removeAttr("checked"), $(".checkbox_all_none").prop("checked", !0)
        }), this.d.on("click", "[balancegroup_all=1]", function() {
            this.checked && (o.game_select_hf(!0), o.get_period(), $("[balancegroup_all_none = 1]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=1]", function() {
            this.checked && (o.game_select_hf(!1), o.get_period(), $("[balancegroup_all = 1]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=3]", function() {
            this.checked && (o.game_select_six(!0), o.get_period(), $("[balancegroup_all_none = 3]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=3]", function() {
            this.checked && (o.game_select_six(!1), o.get_period(), $("[balancegroup_all = 3]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=4]", function() {
            this.checked && (o.game_select_seven(!0), o.get_period(), $("[balancegroup_all_none = 4]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=4]", function() {
            this.checked && (o.game_select_seven(!1), o.get_period(), $("[balancegroup_all = 4]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=7]", function() {
            this.checked && (o.game_select_competition(!0), o.get_period(), $("[balancegroup_all_none = 7]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=7]", function() {
            this.checked && (o.game_select_competition(!1), o.get_period(), $("[balancegroup_all = 7]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        })
    }, e.prototype.get_period = function() {
        var e = $("[gameGroup=1]:checked").length + $("[gameGroup=3]:checked").length + $("[gameGroup=4]:checked").length + $("[gameGroup=7]:checked").length,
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
        a.pageindex = 1, a.pagesize = a.pagesize || 100, 0 == t.childtype || 1 == t.childtype || 2 == t.childtype || 4 == t.childtype ? G.util.setHash("#!total_report.list?" + $.param(a)) : 3 == t.childtype ? G.util.setHash("#!total_report.detail?" + $.param(a) + "&RecordCount=" + e.getAttribute("recordcount")) : 5 == t.childtype ? (a.startDate = t.reportday, a.endDate = t.reportday, G.util.setHash("#!total_report.detail?" + $.param(a))) : 6 == t.childtype && G.util.setHash("#!total_report.member_summary?" + $.param(a))
    }, e.prototype.view_ledger = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            e = $.extend({}, this.param, t);
        e.pageindex = 1, e.pagesize = e.pagesize || 100, 0 < t.betno ? G.util.setHash("#!total_report.detail?" + $.param(e)) : 0 < t.ledgerlargerid ? G.util.setHash("#!total_report.larger|ledger?" + $.param(e)) : 0 < t.marketcategoryid && G.util.setHash("#!total_report.ledger?" + $.param(e))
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
        var r = o.getFullYear(),
            n = o.getMonth(),
            s = o.getDay() || 7;
        return 1 == e ? [t = this.now(), t] : 2 == e ? [t = this.now(new Date(o.getTime() - a)), t] : 3 == e ? [t = this.now(new Date(o.getTime() - a * (s - 1))), this.now(new Date(o.getTime() + a * (7 - s)))] : 4 == e ? [t = this.now(new Date(o.getTime() - a * (s - 1 + 7))), this.now(new Date(o.getTime() - a * s))] : 5 == e ? [t = this.now(new Date(r, n, 1)), this.now(new Date(r, n + 1, 0))] : 6 == e ? [t = this.now(new Date(r, n - 1, 1)), this.now(new Date(r, n, 0))] : void 0
    }, e.prototype.do_save = function() {
        this.gameIds = $.makeArray($(".checkbox_game:checked").map(function() {
            return this.value
        })).toString();
        var e = $(this.form).find(":visible").serialize(),
            t = +$("[name='reportType']:checked", this.d).val();
        e += "&start=" + this.form[0].startDate.value + "&end=" + this.form[0].endDate.value + "&gameIds=" + this.gameIds, 0 == t ? G.util.setHash("#!total_report.list?" + this.form.serialize() + e) : 3 == t ? G.util.setHash("#!total_report.myhold|list?" + this.form.serialize() + e) : G.util.setHash("#!total_report.ledger?" + this.form.serialize() + e)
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
                    2500 <= t.GameId && t.GameId < 2600 ? a.gameGroup = 4 : 2 == t.BalanceGroup ? a.gameGroup = 3 : a.gameGroup = t.BalanceGroup, o[t.gameGroup] || (o[t.gameGroup] = []), o[t.gameGroup].push(t)
                }), e.Data = {}, e.Data.Group = o, e.Data.gameGroupName = {
                    1: "高频彩游戏",
                    3: "六合彩游戏",
                    4: "七星彩游戏",
                    7: "对战彩游戏"
                }, e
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
                });
                var r = $("[gameGroup=4]");
                $.each(r, function(e, t) {
                    r[e].checked = !0
                });
                var n = $("[gameGroup=7]");
                $.each(n, function(e, t) {
                    n[e].checked = !0
                }), 0 == a.length && 0 == r.length && 0 == n.length && 0 < o.length ? $(".reportType6").removeClass("hide") : $(".reportType6").addClass("hide"), 0 == a.length && 0 == o.length && 0 == n.length && 0 < r.length ? $(".reportType7").removeClass("hide") : $(".reportType7").addClass("hide"), 0 == r.length && (0 < o.length || 0 < a.length || 0 < n.length) ? $(".reportType3").removeClass("hide") : $(".reportType3").addClass("hide"), t.is_select_all(), t.get_period()
            }
        })
    }, e.prototype.game_select_hf = function(a) {
        var o = $("[gameGroup=1]"),
            e = $("[gameGroup=3]:checked"),
            t = $("[gameGroup=4]:checked"),
            r = $("[gameGroup=7]:checked"),
            n = 0;
        $.each(o, function(e, t) {
            1 == a && n++, o[e].checked = a
        }), 0 < t.length && e.length < 1 && n < 1 && r < 1 ? $(".reportType7").removeClass("hide") : 0 < e.length && t.length < 1 && n < 1 && r < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < n && e.length < 1 && t.length < 1 && r < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < t.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_select_six = function(a) {
        var o = $("[gameGroup=3]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=4]:checked"),
            r = $("[gameGroup=7]:checked"),
            n = 0;
        $.each(o, function(e, t) {
            1 == a && n++, o[e].checked = a
        }), 0 < t.length && n < 1 && e.length < 1 && r.length < 1 ? $(".reportType7").removeClass("hide") : 0 < n && t.length < 1 && e.length < 1 && r.length < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < e.length && n < 1 && t.length < 1 && r.length < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < t.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_select_seven = function(a) {
        var o = $("[gameGroup=4]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=3]:checked"),
            r = $("[gameGroup=7]:checked"),
            n = 0;
        $.each(o, function(e, t) {
            1 == a && n++, o[e].checked = a
        }), 0 < n && t.length < 1 && e.length < 1 && r.length < 1 ? $(".reportType7").removeClass("hide") : 0 < t.length && n < 1 && e.length < 1 && r.length < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < e.length && t.length < 1 && n < 1 && r.length < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < n ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_select_competition = function(a) {
        var o = $("[gameGroup=7]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=3]:checked"),
            r = $("[gameGroup=4]:checked"),
            n = 0;
        $.each(o, function(e, t) {
            1 == a && n++, o[e].checked = a
        }), 0 < r.length && t < 1 && e.length < 1 && n.length < 1 ? $(".reportType7").removeClass("hide") : 0 < t && r.length < 1 && e.length < 1 && n.length < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < e.length && t < 1 && r.length < 1 && n.length < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < r.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.is_select_all = function() {
        var e = $("[gameGroup=1]"),
            t = $("[gameGroup=3]"),
            a = $("[gameGroup=4]"),
            o = $("[gameGroup=7]"),
            r = e.length + t.length + a.length + o.length,
            n = $("[gameGroup=1]:checked").length,
            s = $("[gameGroup=3]:checked").length,
            l = $("[gameGroup=4]:checked").length,
            i = $("[gameGroup=7]:checked").length,
            p = n + s + l + i,
            d = +$("[name='reportType']:checked", this.d).val();
        n != e.length ? ($("[balancegroup_all=1]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != n && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=1]").prop("checked", !1)), 0 == n && $("[balancegroup_all_none=1]").prop("checked", !0)) : $("[balancegroup_all=1]").prop("checked", !0), s != t.length ? ($("[balancegroup_all=3]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != s && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1)), 0 == s && $("[balancegroup_all_none=3]").prop("checked", !0)) : ($("[balancegroup_all=3]").prop("checked", !0), 0 != s && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1))), l != a.length ? ($("[balancegroup_all=4]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != l && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=4]").prop("checked", !1)), 0 == l && $("[balancegroup_all_none=4]").prop("checked", !0)) : ($("[balancegroup_all=4]").prop("checked", !0), 0 != l && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=4]").prop("checked", !1))), i != o.length ? ($("[balancegroup_all=7]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != i && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=7]").prop("checked", !1)), 0 == i && $("[balancegroup_all_none=7]").prop("checked", !0)) : ($("[balancegroup_all=7]").prop("checked", !0), 0 != i && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=7]").prop("checked", !1))), 0 < l && s < 1 && n < 1 && i < 1 ? $(".reportType7").removeClass("hide") : 0 < s && l < 1 && n < 1 && i < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < n && s < 1 && l < 1 && i < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < l ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), 0 < s && 0 == l && 0 == n && 0 == i || 10 != d || $("input[name=reportType][value=0]").prop("checked", !0), r === p && $(".btn_select_all").addClass("btn"), 0 === p && $(".btn_select_none").addClass("btn"), this.get_period()
    }, e.prototype.destroy = function() {
        $(".date_selector").css("display", "none")
    }, e
});
define("SystemLog/log", ["jquery-calendar"], function() {
    function t(t) {
        this.d = $(t), this.id = t.id, this.json = t.json, this.action = {
            notice: "/SystemLog/GetNoticeLogs",
            memberlogin: "/Member/GetLoginLog",
            membermanage: "/Member/GetManageLog"
        }
    }
    return t.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function() {
                e.form[0].pageindex.value = 1, e.get_data()
            }
        }), this.datepicker = $(".datepicker", this.d).calendar({
            done: function(t) {}
        }).val(G.util.now()), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, a) {
                e.form[0].pageindex.value = t, e.form[0].pagesize.value = a, e.get_data()
            }
        }), this.d.on("click", ".fn-back", function() {
            G.util.setHash(""), G.util.emit("change_hash", "account")
        })
    }, t.prototype.get_data = function() {
        var a = this,
            t = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: this.action[this.id],
            param: t,
            bd: $("#tbody"),
            jsonSuccess: function(t) {
                a.pager.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        pageCount: t.Data.PageCount,
                        recordCount: t.Data.RecordCount
                    }
                })
            }
        })
    }, t
});
define("SubCompany/add", [], function() {
    function t(t) {
        this.d = $(t), this.param = t.json.Param
    }
    return t.prototype.init = function() {
        var t = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function() {
                t.do_save()
            }
        }), this.SafeCodeType = $(".SafeCodeType", this.d)
    }, t.prototype.do_save = function(t) {
        var a = this,
            e = $.unparam(this.form.serialize()),
            s = [];

        function o(t) {
            G.post({
                url: "/SubCompany/CreateSubCompany",
                data: {
                    Data: JSON.stringify(e),
                    InfoS: t
                },
                fn: o,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(o)) : ($.close(a.INDEX), $.alert("添加成功", function(t) {
                        $.close(t), doc.triggerHandler("refresh")
                    }))
                }
            })
        }
        this.SafeCodeType.each(function() {
            this.checked && s.push(this.value)
        }), e.SafeCodeType = "3", Global.UseSafePassword ? G.util.usesafepassword(o) : o()
    }, t.prototype.add_subcompany = function(t) {
        $.dialog({
            title: "新增一级代理设置",
            html: $("#tpl_add_subcompany").html(),
            param: $.unparam(t.getAttribute("param"))
        }), $.close(this.INDEX)
    }, t
});
define("SubCompany/select", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json
    }
    return t.prototype.init = function() {
        var n = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function() {
                n.form[0].pageindex.value = 1, n.get_data()
            }
        }), this.d.on("click", ".fn-select", function() {
            n.add_subcompany(this)
        }), this.pager = $("#pager2").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, a) {
                n.form[0].pageindex.value = t, n.form[0].pagesize.value = a, n.get_data()
            }
        })
    }, t.prototype.get_data = function() {
        var a = this,
            t = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list2").html(),
            json: "/SubCompany/GetNoSettingSubCompanies",
            param: t,
            bd: $("#tbody2"),
            jsonSuccess: function(t) {
                a.pager.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        pageCount: t.Data.PageCount,
                        recordCount: t.Data.RecordCount
                    }
                })
            }
        })
    }, t.prototype.add_subcompany = function(t) {
        $.dialog({
            title: "新增一级代理设置",
            html: $("#tpl_add_subcompany").html(),
            param: $.unparam(t.getAttribute("param"))
        }), $.close(this.INDEX)
    }, t
});
define("SubCompany/list", [], function() {
    function t(t) {
        this.d = $(t), this.json = t.json
    }
    return t.prototype.init = function() {
        var e = this;
        this.form = $("form", this.d), this.form.each(function() {
            $(this).validate({
                submitHandler: function() {
                    e.form[0].pageindex.value = 1, e.get_data()
                }
            })
        }), this.d.on("click", ".fn-add", function() {
            e.select_subcompany()
        }), this.d.on("click", ".fn-edit", function() {
            e.do_edit(this)
        }), this.d.on("click", ".fn-remove", function() {
            e.do_remove(this)
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function(t, a) {
                e.form[0].pageindex.value = t, e.form[0].pagesize.value = a, e.get_data()
            }
        }), doc.bind("refresh.subcompany", function() {
            e.get_data()
        })
    }, t.prototype.select_subcompany = function() {
        $.dialog({
            title: "选择一级代理",
            width: "600px",
            html: $("#tpl_subcompany").html(),
            json: "/SubCompany/GetNoSettingSubCompanies"
        })
    }, t.prototype.get_data = function() {
        var a = this,
            t = $.unparam(this.form.eq(0).serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/SubCompany/GetSubCompanyList",
            param: t,
            bd: $("#tbody"),
            jsonSuccess: function(t) {
                a.pager.pagination({
                    data: {
                        pageIndex: t.Data.PageIndex,
                        pageCount: t.Data.PageCount,
                        recordCount: t.Data.RecordCount
                    }
                })
            }
        })
    }, t.prototype.do_edit = function(t) {
        var a, e;

        function o(t) {
            G.post({
                url: "/SubCompany/UpdateSubCompany",
                data: {
                    data: JSON.stringify(a),
                    InfoS: t
                },
                fn: o,
                success: function(t) {
                    7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(o)) : $.alert("保存成功")
                }
            })
        }
        $("#form2").valid() && (t = $(t).parents("tr"), a = {}, e = [], $("input", t).each(function() {
            a[this.name] = this.value
        }), $(".SafeCodeType", t).each(function() {
            this.checked && e.push(this.value)
        }), a.SafeCodeType = "3", Global.UseSafePassword ? G.util.usesafepassword(o) : o())
    }, t.prototype.do_remove = function(t) {
        var t = $(t).parents("tr"),
            e = {};
        $("input", t).each(function() {
            e[this.name] = this.value
        }), $.confirm("确定删除该项吗?", function(t) {
            function a(t) {
                G.post({
                    url: "/SubCompany/Delete",
                    data: {
                        id: e.Id,
                        InfoS: t
                    },
                    fn: a,
                    success: function(t) {
                        7 == t.Status ? (Global.UseSafePassword = !0, G.util.usesafepassword(a)) : (doc.triggerHandler("refresh"), $.alert("删除成功"))
                    }
                })
            }
            $.close(t), Global.UseSafePassword ? G.util.usesafepassword(a) : a()
        })
    }, t
});
define("SaveDrawLog/list", ["jquery-calendar"], function() {
    function t(t) {
        this.d = $(t)
    }
    return t.prototype.init = function() {
        var t = this;
        this.form = $("form", this.d), this.form.validate({
            submitHandler: function() {
                t.get_data()
            }
        }), this.datepicker = $(".datepicker", this.d).calendar().val(G.util.now()), this.get_data()
    }, t.prototype.get_data = function() {
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Member/GetSaveDrawLog",
            param: {
                Data: JSON.stringify($.unparam(this.form.serialize()))
            },
            bd: $("#tbody")
        })
    }, t
});
define("TradingBackendReport/packagelist", [], function() {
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
undefinedRTSellReport = 4, RTSellLedger = 5, CTSellReportDefault = 20, CTSellReportOuter = 21, CTSellReportInner = 22, CTSellReportOuterDateSummary = 23, CTSellReportInnerMember = 24, CTSellReportInnerDateSummary = 25, CTSellLedgerDefault = 30, CTSellLedgerMain = 31, CTSellLedgerSub = 32, CTSellLedgerDateSummary = 33, define("TradingBackendReport/report.sell", ["jquery-calendar"], function() {
    function e(e) {
        this.d = $(e), this.json = e.json, this.param = this.json.Param, this.pagesize = null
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
        }), this.d.on("click", ".hover tr", function() {
            $(this).toggleClass("checked")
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
        $("[name='reportType']:checked", this.d).val() == RTSellReport ? G.util.setHash("#!report_sell.list?" + this.form.serialize()) : G.util.setHash("#!report_sell.ledger?" + this.form.serialize())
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
define("TradingBackendReport/totalreport", ["jquery-calendar"], function() {
    function e(e) {
        this.d = $(e), this.id = e.id, this.json = e.json, this.param = this.json.Param, this.pagesize = null
    }
    return e.prototype.init = function() {
        var o = this;
        this.gameIds_hf = "", this.gameIds_six = "", this.parent_periodNo = this.param.periodNo, this.datepicker = $(".datepicker", this.d).calendar({
            done: function(e) {
                $("#periodNo").html('<option value="0">全部</option>'), o.get_period()
            }
        }).val(this.now()), this.form = $("form", this.d), this.form.validate({
            submitHandler: function(e) {
                o.do_save(e)
            }
        }), null == this.param.gameIds && this.get_game_checklist(), this.game_list = $("#game_list").on("click", ".item", function() {
            "0" != this.getAttribute("id") && ($(this).addClass("active").siblings().removeClass("active"), "0" == o.parent_periodNo && (o.param.periodNo = "0"), o.get_data({
                pageindex: 1,
                pagesize: o.pagesize,
                gameId: this.id,
                periodNo: o.param.periodNo
            }))
        }), this.d.on("click", ".fn-view-report", function() {
            o.viewreport(this)
        }), this.d.on("click", ".fn-view-myhold", function() {
            o.viewmyhold(this)
        }), this.d.on("click", ".fn-view-ledger", function() {
            o.view_ledger(this)
        }), this.d.on("change", ".checkbox_game", function() {
            o.is_select_all()
        }), this.d.on("click", ".fn-date", function() {
            var t = this;
            o.datepicker.each(function(e) {
                this.value = o.get_date(t.name)[e]
            }), o.get_period()
        }), this.d.on("click", ".fn-view-serial", function() {
            $.dialog({
                title: "玩法明细",
                width: "650px",
                html: $("#tpl_serial").html(),
                json: "/Report/GetReportBetDetailSerial",
                param: $.extend(o.param, $.unparam(this.name))
            })
        }), this.d.on("click", ".fn-view-serial-marksix", function() {
            var e = JSON.parse(JSON.stringify(o.param)),
                t = o.json,
                a = $(this).data("index");
            $.dialog({
                title: "玩法明细",
                width: "1400px",
                html: $("#tpl_serial_marksix").html(),
                json: "/Report/GetReportBetDetailSerial",
                param: $.extend(e, $.unparam(this.name)),
                jsonSuccess: function(n) {
                    return n.Data.LevelHigh = t.Data.LevelHigh, n.Data.LevelLow = t.Data.LevelLow, n.Data.HandicapId = t.Data.DataList[a].HandicapId, n.Data.MemberWaterRate = t.Data.DataList[a].MemberWaterRate, n.Data.SettleStatus = t.Data.DataList[a].SettleStatus, n.Data.IsCancel = t.Data.DataList[a].IsCancel, $.each(n.Data.ChildDatas, function(e, t) {
                        t.Parent = [], 2122 != n.Data.BetNo && 2132 != n.Data.BetNo || (t.FinalOddsIdx = 1);
                        for (e = 9; 0 < e; e--) {
                            var a = "";
                            0 == t["Lv" + e + "Id"] ? a = "-" : (a = 2 == t.FinalOddsIdx ? t["Lv" + e + "Odds2"] : t["Lv" + e + "Odds1"], 0 < t.Odds2 && (2122 == n.Data.BetNo || 2132 == n.Data.BetNo) && (a += "<br/>" + t["Lv" + e + "Odds2"])), t.Parent.push(a)
                        }
                        var o = 2 == t.FinalOddsIdx ? t.CompanyOdds2 : t.CompanyOdds1,
                            r = 2 == t.FinalOddsIdx ? t.BackendMaxOdds2 : t.BackendMaxOdds1;
                        t.Parent.push(o + (0 < t.Odds2 && (2122 == n.Data.BetNo || 2132 == n.Data.BetNo) ? "<br/>" + t.CompanyOdds2 : "")), t.Parent.push(r + (0 < t.Odds2 && (2122 == n.Data.BetNo || 2132 == n.Data.BetNo) ? "<br/>" + t.BackendMaxOdds2 : ""))
                    }), n
                }
            })
        }), this.d.on("click", ".fn-toggle-hide", function() {
            o.d.toggleClass(this.name)
        }), this.d.on("click", ".fn-path-back", function() {
            var e = $("a", this.parentNode);
            e.last().length ? (o.param.gameId = "", "0" == o.parent_periodNo && (o.param.periodNo = "0"), delete o.param.reportResult, delete o.param.betway, e.last().click()) : G.util.setHash("#!" + this.name)
        }), this.d.on("click", ".hover tr", function() {
            $(this).toggleClass("checked")
        }), this.d.on("change", ".fn-changeResultType", function() {
            var e = {},
                t = $("#reportresult", this.d).val();
            t && (e.reportResult = t);
            t = $("#betway", this.d).val();
            t && (e.betway = t), e.pageindex = 1, e.pagesize = o.pagesize, o.get_data(e)
        }), this.pager = $("#pager").pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Data.PageSize
            },
            done: function(e, t) {
                o.pagesize = t, o.get_data({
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
                o.pagesize = t, o.get_summary_data({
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
                o.pagesize = t, o.get_ledger_summary_data({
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
                o.pagesize = t, o.get_member_summary_data({
                    pageindex: e,
                    pagesize: t
                })
            }
        }), this.d.on("click", ".btn_select_all", function() {
            o.game_select_hf(!0), o.game_select_six(!0), o.game_select_seven(!0), o.game_select_competition(!0), o.get_period(), $(".btn_select_none").removeClass("btn"), $(".btn_select_all").addClass("btn"), $(".checkbox_all").prop("checked", !0), $(".checkbox_all_none").prop("checked", !1)
        }), this.d.on("click", ".btn_select_none", function() {
            o.game_select_hf(!1), o.game_select_six(!1), o.game_select_seven(!1), o.game_select_competition(!1), o.get_period(), $(".btn_select_none").addClass("btn"), $(".btn_select_all").removeClass("btn"), $(".checkbox_all").removeAttr("checked"), $(".checkbox_all_none").prop("checked", !0)
        }), this.d.on("click", "[balancegroup_all=1]", function() {
            this.checked && (o.game_select_hf(!0), o.get_period(), $("[balancegroup_all_none = 1]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=1]", function() {
            this.checked && (o.game_select_hf(!1), o.get_period(), $("[balancegroup_all = 1]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=3]", function() {
            this.checked && (o.game_select_six(!0), o.get_period(), $("[balancegroup_all_none = 3]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=3]", function() {
            this.checked && (o.game_select_six(!1), o.get_period(), $("[balancegroup_all = 3]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=4]", function() {
            this.checked && (o.game_select_seven(!0), o.get_period(), $("[balancegroup_all_none = 4]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=4]", function() {
            this.checked && (o.game_select_seven(!1), o.get_period(), $("[balancegroup_all = 4]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all=7]", function() {
            this.checked && (o.game_select_competition(!0), o.get_period(), $("[balancegroup_all_none = 7]").prop("checked", !1), $(".btn_select_none").removeClass("btn"))
        }), this.d.on("click", "[balancegroup_all_none=7]", function() {
            this.checked && (o.game_select_competition(!1), o.get_period(), $("[balancegroup_all = 7]").prop("checked", !1), $(".btn_select_all").removeClass("btn"))
        })
    }, e.prototype.get_period = function() {
        var e = $("[gameGroup=1]:checked").length + $("[gameGroup=3]:checked").length + $("[gameGroup=4]:checked").length + $("[gameGroup=7]:checked").length,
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
        a.pageindex = 1, a.pagesize = a.pagesize || 100, 0 == t.childtype || 1 == t.childtype || 2 == t.childtype || 4 == t.childtype ? G.util.setHash("#!total_report.list?" + $.param(a)) : 3 == t.childtype ? G.util.setHash("#!total_report.detail?" + $.param(a) + "&RecordCount=" + e.getAttribute("recordcount")) : 5 == t.childtype ? (a.startDate = t.reportday, a.endDate = t.reportday, G.util.setHash("#!total_report.detail?" + $.param(a))) : 6 == t.childtype && G.util.setHash("#!total_report.member_summary?" + $.param(a))
    }, e.prototype.view_ledger = function(e) {
        var t = JSON.parse(e.getAttribute("param")),
            e = $.extend({}, this.param, t);
        e.pageindex = 1, e.pagesize = e.pagesize || 100, 0 < t.betno ? G.util.setHash("#!total_report.detail?" + $.param(e)) : 0 < t.ledgerlargerid ? G.util.setHash("#!total_report.larger|ledger?" + $.param(e)) : 0 < t.marketcategoryid && G.util.setHash("#!total_report.ledger?" + $.param(e))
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
        var r = o.getFullYear(),
            n = o.getMonth(),
            s = o.getDay() || 7;
        return 1 == e ? [t = this.now(), t] : 2 == e ? [t = this.now(new Date(o.getTime() - a)), t] : 3 == e ? [t = this.now(new Date(o.getTime() - a * (s - 1))), this.now(new Date(o.getTime() + a * (7 - s)))] : 4 == e ? [t = this.now(new Date(o.getTime() - a * (s - 1 + 7))), this.now(new Date(o.getTime() - a * s))] : 5 == e ? [t = this.now(new Date(r, n, 1)), this.now(new Date(r, n + 1, 0))] : 6 == e ? [t = this.now(new Date(r, n - 1, 1)), this.now(new Date(r, n, 0))] : void 0
    }, e.prototype.do_save = function() {
        this.gameIds = $.makeArray($(".checkbox_game:checked").map(function() {
            return this.value
        })).toString();
        var e = $(this.form).find(":visible").serialize(),
            t = +$("[name='reportType']:checked", this.d).val();
        e += "&start=" + this.form[0].startDate.value + "&end=" + this.form[0].endDate.value + "&gameIds=" + this.gameIds, 0 == t ? G.util.setHash("#!total_report.list?" + this.form.serialize() + e) : 3 == t ? G.util.setHash("#!total_report.myhold|list?" + this.form.serialize() + e) : G.util.setHash("#!total_report.ledger?" + this.form.serialize() + e)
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
                    2500 <= t.GameId && t.GameId < 2600 ? a.gameGroup = 4 : 2 == t.BalanceGroup ? a.gameGroup = 3 : a.gameGroup = t.BalanceGroup, o[t.gameGroup] || (o[t.gameGroup] = []), o[t.gameGroup].push(t)
                }), e.Data = {}, e.Data.Group = o, e.Data.gameGroupName = {
                    1: "高频彩游戏",
                    3: "六合彩游戏",
                    4: "七星彩游戏",
                    7: "对战彩游戏"
                }, e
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
                });
                var r = $("[gameGroup=4]");
                $.each(r, function(e, t) {
                    r[e].checked = !0
                });
                var n = $("[gameGroup=7]");
                $.each(n, function(e, t) {
                    n[e].checked = !0
                }), 0 == a.length && 0 == r.length && 0 == n.length && 0 < o.length ? $(".reportType6").removeClass("hide") : $(".reportType6").addClass("hide"), 0 == a.length && 0 == o.length && 0 == n.length && 0 < r.length ? $(".reportType7").removeClass("hide") : $(".reportType7").addClass("hide"), 0 == r.length && (0 < o.length || 0 < a.length || 0 < n.length) ? $(".reportType3").removeClass("hide") : $(".reportType3").addClass("hide"), t.is_select_all(), t.get_period()
            }
        })
    }, e.prototype.game_select_hf = function(a) {
        var o = $("[gameGroup=1]"),
            e = $("[gameGroup=3]:checked"),
            t = $("[gameGroup=4]:checked"),
            r = $("[gameGroup=7]:checked"),
            n = 0;
        $.each(o, function(e, t) {
            1 == a && n++, o[e].checked = a
        }), 0 < t.length && e.length < 1 && n < 1 && r < 1 ? $(".reportType7").removeClass("hide") : 0 < e.length && t.length < 1 && n < 1 && r < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < n && e.length < 1 && t.length < 1 && r < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < t.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_select_six = function(a) {
        var o = $("[gameGroup=3]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=4]:checked"),
            r = $("[gameGroup=7]:checked"),
            n = 0;
        $.each(o, function(e, t) {
            1 == a && n++, o[e].checked = a
        }), 0 < t.length && n < 1 && e.length < 1 && r.length < 1 ? $(".reportType7").removeClass("hide") : 0 < n && t.length < 1 && e.length < 1 && r.length < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < e.length && n < 1 && t.length < 1 && r.length < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < t.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_select_seven = function(a) {
        var o = $("[gameGroup=4]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=3]:checked"),
            r = $("[gameGroup=7]:checked"),
            n = 0;
        $.each(o, function(e, t) {
            1 == a && n++, o[e].checked = a
        }), 0 < n && t.length < 1 && e.length < 1 && r.length < 1 ? $(".reportType7").removeClass("hide") : 0 < t.length && n < 1 && e.length < 1 && r.length < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < e.length && t.length < 1 && n < 1 && r.length < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < n ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.game_select_competition = function(a) {
        var o = $("[gameGroup=7]"),
            e = $("[gameGroup=1]:checked"),
            t = $("[gameGroup=3]:checked"),
            r = $("[gameGroup=4]:checked"),
            n = 0;
        $.each(o, function(e, t) {
            1 == a && n++, o[e].checked = a
        }), 0 < r.length && t < 1 && e.length < 1 && n.length < 1 ? $(".reportType7").removeClass("hide") : 0 < t && r.length < 1 && e.length < 1 && n.length < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < e.length && t < 1 && r.length < 1 && n.length < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < r.length ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), this.is_select_all()
    }, e.prototype.is_select_all = function() {
        var e = $("[gameGroup=1]"),
            t = $("[gameGroup=3]"),
            a = $("[gameGroup=4]"),
            o = $("[gameGroup=7]"),
            r = e.length + t.length + a.length + o.length,
            n = $("[gameGroup=1]:checked").length,
            s = $("[gameGroup=3]:checked").length,
            l = $("[gameGroup=4]:checked").length,
            i = $("[gameGroup=7]:checked").length,
            p = n + s + l + i,
            d = +$("[name='reportType']:checked", this.d).val();
        n != e.length ? ($("[balancegroup_all=1]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != n && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=1]").prop("checked", !1)), 0 == n && $("[balancegroup_all_none=1]").prop("checked", !0)) : $("[balancegroup_all=1]").prop("checked", !0), s != t.length ? ($("[balancegroup_all=3]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != s && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1)), 0 == s && $("[balancegroup_all_none=3]").prop("checked", !0)) : ($("[balancegroup_all=3]").prop("checked", !0), 0 != s && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=3]").prop("checked", !1))), l != a.length ? ($("[balancegroup_all=4]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != l && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=4]").prop("checked", !1)), 0 == l && $("[balancegroup_all_none=4]").prop("checked", !0)) : ($("[balancegroup_all=4]").prop("checked", !0), 0 != l && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=4]").prop("checked", !1))), i != o.length ? ($("[balancegroup_all=7]").removeAttr("checked"), $(".btn_select_all").removeClass("btn"), 0 != i && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=7]").prop("checked", !1)), 0 == i && $("[balancegroup_all_none=7]").prop("checked", !0)) : ($("[balancegroup_all=7]").prop("checked", !0), 0 != i && ($(".btn_select_none").removeClass("btn"), $("[balancegroup_all_none=7]").prop("checked", !1))), 0 < l && s < 1 && n < 1 && i < 1 ? $(".reportType7").removeClass("hide") : 0 < s && l < 1 && n < 1 && i < 1 ? ($(".reportType6").removeClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")) : 0 < n && s < 1 && l < 1 && i < 1 ? ($(".reportType2").removeClass("hide"), $(".reportType6").addClass("hide")) : ($(".reportType6").addClass("hide"), $(".reportType2").addClass("hide"), $(".reportType7").addClass("hide")), 0 < l ? $(".reportType3").addClass("hide") : $(".reportType3").removeClass("hide"), 0 < s && 0 == l && 0 == n && 0 == i || 10 != d || $("input[name=reportType][value=0]").prop("checked", !0), r === p && $(".btn_select_all").addClass("btn"), 0 === p && $(".btn_select_none").addClass("btn"), this.get_period()
    }, e.prototype.destroy = function() {
        $(".date_selector").css("display", "none")
    }, e
});