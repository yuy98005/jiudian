define([], function() {

    function Header(d) {
        this.d = $(d);
        this.hash = "";
        this.nav_name = "";
    }

    Header.prototype = {
        init: function() {
            var _this = this;
            $(".logo").html(COMPANY_NAME);
            this.bd_oddschange = $("#bd_oddschange").click(function() {
                _this.showOddsChangeDetail();
            });
            this.main = $("#main");
            this.ifr_main = $("#ifr_main");
            this.ifr_period_status = $("#ifr_period_status");
            this.NoticeTime = "";
            this.logout_timer = null;
            this.logout_timespan = 180 * 60; // 180 mins
            this.page_loading = $("#page_loading");
            this.more_game_name = $("#more_game_name");
            this.protocol = location.protocol.indexOf("https") == -1 ? 1 : 2;

            this.d.on("click", "#nav a", function() {
                _this.setRouter(this);
                return false;
            });

            this.d.on("click", ".fn-game-sort", function() {
                $.dialog({
                    title: "选择显示游戏",
                    width: "300px",
                    html: $("#tpl_game_sort").html(),
                    param: {
                        ENABLE_GAMES: Global.ENABLE_GAMES
                    }
                });
            });

            $("#btn_logout").click(function() {
                _this.do_logout();
                return false;
            });

            $(".fn-netspeed").click(function() {
                _this.open_nettest();
                return false;
            });

            this.lotterys = $("#lottery_list .item[domain]").click(function() {
                _this.change_lottery(this);
                return false;
            });

            this.active_game = this.lotterys.eq(0).addClass("active");

            this.active_gameid = this.active_game.attr("gameid");

            this.gameIdHeadNum = this.active_gameid.substr(0, 2);;

            this.menu_display(); //依照彩種、登入者層級，隱藏or顯示功能列

            this.mq = $("#mq");

            this.more_notice = $("#fn_more_notice").click(function() {
                _this.show_more_notice();
            });

            this.ifr_main.attr("src", this.active_game.attr("domain") + "&p=" + this.protocol);

            this.d.on("click", ".fn-customer", function() {
                var url = this.getAttribute("_href");
                var windowName = "Instance" + new Date().getTime();
                var features = {
                    width: 600,
                    height: 600,
                    scrollbars: 'yes'
                };
                // Reset for cross browsers
                var resetWindowOpen = "top=0,left=0,location=yes,menubar=no,status=no,toolbar=no,";
                var windowFeatures = resetWindowOpen + $.map(features, function(val, key) {
                    return key + '=' + val;
                }).join(',');
                window.open(url, windowName, windowFeatures);
            });

            $(window).on("click keydown", function() {
                _this.logout_countdown();
            });

            doc.bind("logout", function() {
                _this.logout();
            });

            doc.bind("hidemenu", function(e, name) {
                $("#nav span[name=" + name + "]").hide();
            });

            doc.bind("pageready", function(e, url) {
                _this.ifr_period_status.attr("src", url.replace("App/Index", "App/Status"));
                $("#lottery_list .item.active").attr("SessionID", _this.ifr_main[0].contentWindow.SID);
                _this.toggle_loading(false);
            });

            doc.bind("add_member", function(e, data) {
                G.util.setHash("#!account.parent!parent?MemberLevel=" + data.parent_level + "&create_level=" + data.MemberLevel + "&pagesize=20&gameid=" + data.gameid);
            });

            doc.bind("edit_member", function(e, data) {
                G.util.setHash("#!account.edit_member?memberid=" + data.memberid + "&account=" + data.account + "&nickname=" + data.nickname + "&MemberLevel=" + data.MemberLevel + "&moneytype=" + data.moneytype + "&gameid=" + data.gameid);
            });

            //登录日志
            doc.bind("log_memberlogin", function(e, data) {
                G.util.setHash("#!log.memberlogin?memberid=" + data.memberid + "&account=" + data.account + "&nickname=" + data.nickname + "&gameid=" + data.gameid);
            });

            //管理日志
            doc.bind("log_membermanage", function(e, data) {
                G.util.setHash("#!log.membermanage?memberid=" + data.memberid + "&account=" + data.account + "&nickname=" + data.nickname);
            });

            //綁定IP
            doc.bind("binding_ip", function(e, data) {
                G.post({
                    url: "/Member/AddMemberBindingIps",
                    data: {
                        BindingIps: data.BindingIps
                    },
                    success: function() {
                        $.alert("保存成功", function(index) {
                            G.util.emit("location_reload");
                            $.close(index);
                        });
                    },
                    complete: function() {}
                });
            });

            //刪除IP
            doc.bind("delete_binding_ip", function(e, data) {
                G.post({
                    url: "/Member/DeleteMemberBindingIp",
                    data: {
                        BindingIp: data.BindingIp
                    },
                    success: function() {
                        $.alert("保存成功", function(index) {
                            G.util.emit("location_reload");
                            $.close(index);
                        });
                    },
                    complete: function() {}
                });
            });

            //重置IP
            doc.bind("reset_binding_ip", function(e, data) {
                var _str = "确定重置IP " + data.LevelName + "：" + data.Account + " 吗？";
                var _url = data.Operator ? "/Operator/ResetMemberBindingIp" : "/Member/ResetMemberBindingIp";

                function _save(safe_password) {
                    G.post({
                        url: _url,
                        data: {
                            MemberId: data.MemberId,
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            } else {
                                if (data.Operator) {
                                    G.util.reload();
                                } else {
                                    G.util.emit("reload");
                                }
                            }
                        }

                    });
                }

                $.confirm(_str, function(index) {
                    if (Global.UseSafePassword) {
                        G.util.usesafepassword(_save);
                    } else {
                        _save();
                    }
                    $.close(index);
                });

            });

            //解綁OTP
            doc.bind("reset_binding_otp", function(e, data) {
                var _str = "确定解绑OTP " + data.LevelName + "：" + data.Account + " 吗？";
                var _url = data.Operator ? "/Operator/ResetMemberBindingOtp" : "/Member/ResetMemberBindingOtp";

                function _save(safe_password) {
                    G.post({
                        url: _url,
                        data: {
                            MemberId: data.MemberId,
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            } else {
                                if (data.Operator) {
                                    G.util.reload();
                                } else {
                                    G.util.emit("reload");
                                }
                            }
                        }

                    });
                }

                $.confirm(_str, function(index) {
                    if (Global.UseSafePassword) {
                        G.util.usesafepassword(_save);
                    } else {
                        _save();
                    }
                    $.close(index);
                });

            });

            //綁定OTP
            doc.bind("binding_otp", function(e, data) {
                $.dialog({
                    title: "谷歌验证",
                    width: "600px",
                    html: "/Htmls/BindOTP/bindOTP.html",
                    json: "/Member/GetGaQrCode"
                });
            });

            //重置IP
            doc.bind("change_joint_odds", function(e, data) {

                function _save(safe_password) {
                    G.post({
                        url: "/Member/ChangeJointOdds",
                        data: {
                            MemberId: data.MemberId,
                            IsEnabled: data.Enabled,
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            }
                        }
                    });
                }

                if (Global.UseSafePassword) {
                    G.util.usesafepassword(_save);
                } else {
                    _save();
                }

            });

            ///停用/启用
            doc.bind("isdisabled_member", function(e, data) {
                var _str = data.State ? "停用" : "启用";
                var _url = data.State ? "/Member/DisableMember" : "/Member/ResumeDisabledMember";

                function _save(safe_password) {
                    G.post({
                        url: _url,
                        data: {
                            MemberId: data.MemberId,
                            GameId: data.GameId,
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            } else {
                                G.util.emit("reload");
                            }

                        }
                    });
                }

                $.confirm("确定 " + _str + " 吗？", function(index) {
                    if (Global.UseSafePassword) {
                        G.util.usesafepassword(_save);
                    } else {
                        _save();
                    }
                    $.close(index);
                });
            });

            ///停押/恢复
            doc.bind("ispaused_member", function(e, data) {
                var _str = data.State ? "停押" : "恢复";
                var _url = data.State ? "/Member/PauseMember" : "/Member/ResumePausedMember";

                function _save(safe_password) {
                    G.post({
                        url: _url,
                        data: {
                            MemberId: data.MemberId,
                            GameId: data.GameId,
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            } else {
                                G.util.emit("reload");
                            }
                        }
                    });
                }

                $.confirm("确定 " + _str + " 吗？", function(index) {
                    if (Global.UseSafePassword) {
                        G.util.usesafepassword(_save);
                    } else {
                        _save();
                    }
                    $.close(index);
                });
            });

            ///锁定/解锁
            doc.bind("islocked_member", function(e, data) {
                var _str = data.State ? "锁定" : "解锁";
                var _url = data.State ? "/Member/LockMember" : "/Member/ResumeLockedMember";

                function _save(safe_password) {
                    G.post({
                        url: _url,
                        data: {
                            MemberId: data.MemberId,
                            GameId: data.GameId,
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            } else {
                                G.util.emit("reload");
                            }

                        }
                    });

                }

                $.confirm("确定 " + _str + " 吗？", function(index) {
                    if (Global.UseSafePassword) {
                        G.util.usesafepassword(_save);
                    } else {
                        _save();
                    }
                    $.close(index);
                });
            });

            ///跟投列表
            doc.bind("list_followbet", function(e, data) {
                G.util.setHash("#!followbet.list");
            });

            //重置自定義帳號
            doc.bind("iscustomaccount", function(e, data) {
                function _save(safe_password) {
                    G.post({
                        url: "/Member/UnCustomAccount/",
                        data: {
                            memberId: data.memberid,
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            } else {
                                G.util.emit("reload");
                                G.util.reload();
                            }

                        }
                    });
                }

                $.confirm("确定重置吗？", function(index) {
                    if (Global.UseSafePassword) {
                        G.util.usesafepassword(_save);
                    } else {
                        _save();
                    }
                    $.close(index);
                });
            });

            //刪除賬戶
            doc.bind("iscandelete", function(e, data) {
                function _save(safe_password) {
                    G.post({
                        url: "/Member/DeleteMember/",
                        data: {
                            memberId: data.memberid,
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            } else {
                                G.util.emit("reload");
                                G.util.reload();
                            }

                        }
                    });
                }

                $.confirm("确定删除吗？", function(index) {
                    if (Global.UseSafePassword) {
                        G.util.usesafepassword(_save);
                    } else {
                        _save();
                    }
                    $.close(index);
                });
            });

            //存取款
            doc.bind("savedraw", function(e, memberid) {
                $.dialog({
                    title: "存取金额",
                    html: $("#tpl_savedraw").html(),
                    json: "/Member/GetSaveDraw",
                    param: {
                        memberid: memberid
                    }
                });
            });

            //子管理员
            doc.bind("submembers", function(e, memberid) {
                $.dialog({
                    title: "子管理员列表",
                    width: "800px",
                    html: "/Htmls/Account/submembers.html",
                    json: "/Operator/GetOperatorList",
                    param: {
                        memberid: memberid,
                        status: 0
                    }
                });
            });

            ///额度回收
            doc.bind("recycle_balance", function(e, data) {

                function _save(safe_password) {
                    G.post({
                        url: "/Member/RecycleBalance",
                        data: {
                            Data: JSON.stringify({
                                MemberId: data.MemberId,
                                BalanceGroup: data.BalanceGroup
                            }),
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            } else {
                                $.alert("操作成功");
                                G.util.emit("reload");
                            }
                        }
                    });
                }

                $.confirm("确定回收 " + data.BalanceGroupName + " 额度吗？", function(index) {
                    if (Global.UseSafePassword) {
                        G.util.usesafepassword(_save);
                    } else {
                        _save();
                    }
                    $.close(index);
                });
            });

            //alert from iframe
            doc.bind("alert_from_iframe", function(e, msg) {
                $.alert(msg);
            });

            //接收游戏命令更新全局参数
            doc.bind("update_prop", function(e, data) {
                G.util.prop(data.key, data.val, data.is_cookie);
            });

            doc.bind("loading_from_iframe", function(e, data) {
                //$.alert("loading_from_iframe");
                var bool = false;
                if (data == "true") {
                    bool = true;
                } else {
                    bool = false;
                }
                _this.toggle_loading(bool);
            });

            //設定赔率差分
            doc.bind("odds-gap-setting", function(e, data) {
                $.dialog({
                    title: "赔率差分设置",
                    html: "/Htmls/Account/OddsGapSetting.html",
                    json: "/Member/GetOddsGapSetting",
                    param: {
                        memberid: data.memberid,
                        gameid: data.gameid
                    },
                    loadSuccess: function() {
                        $(".mainTable tbody").css("display", "table-row-group");
                    }
                });
            });

            if (Global.IsIOS) {
                this.main.addClass('scroll-pane');
            }

            //設定实际占成
            doc.bind("actual-hold-rate", function(e, data) {
                $.dialog({
                    title: "实际占成列表",
                    html: "/Htmls/Account/ActualHoldRate.html",
                    json: "/Member/GetActualHoldRate",
                    param: {
                        memberid: data.memberid
                    }
                });
            });

            //設定货量折扣
            doc.bind("hold-money-discount", function(e, data) {
                $.dialog({
                    title: "货量折扣",
                    html: "/Htmls/Account/hold-money-discount.html",
                    param: {
                        memberid: data.memberid,
                        gameid: data.gameid
                    }
                });
            });

            doc.bind("reset-safecode", function(e, data) {
                function _save(safe_password) {
                    G.post({
                        url: "/Member/ResetSafeCode/",
                        data: {
                            memberId: data.memberid,
                            InfoS: safe_password
                        },
                        fn: _save,
                        success: function(x) {
                            if (x.Status == 7) {
                                Global.UseSafePassword = true;
                                G.util.usesafepassword(_save);
                            } else {
                                G.util.emit("reload");
                                G.util.reload();
                            }

                        }
                    });
                }

                $.confirm("确认是否要重置安全密码？", function(index) {
                    if (Global.UseSafePassword) {
                        G.util.usesafepassword(_save);
                    } else {
                        _save();
                    }
                    $.close(index);
                });
            });


            //this.loading();

            //偵測閒置登出
            this.logout_countdown();

            //公告輪巡
            this.load_lastNotice();

            //获取赔率变动
            this.load_oddschange();

            //本级占成
            this.get_hold_money();

            this.toggle_loading();

            this.set_menu_name();

            this.log2apple(Global.ClientIp);
        },
        setRouter: function(t) {
            this.nav_name = $(t).parents(".item").attr("name");
            var href = $(t).attr("href");
            this.hash = t.name;

            $(t).parents(".item").addClass("active").siblings().removeClass("active");
            if (/^#!.+/.test(href)) {
                G.util.setHash(href);
            } else {
                try { //預防游戏站點臨時無回應，造成瀏覽器另開空白頁
                    if (this.ifr_main.attr("src") && this.ifr_main[0].contentWindow.G && this.ifr_main[0].contentWindow.G.instance.header) {
                        G.util.setHash("");
                        if (t.name) {
                            G.util.prop("subcompanyid", 0);
                            G.util.emit("change_hash", "#!" + t.name);
                        }
                        this.ifr_main[0].contentWindow.layer.closeAll(); //切換頁籤功能，關閉全部彈窗
                    }
                    this.ifr_main.css("visibility", "");
                } catch (e) {
                    var GameName = $("#lottery_list .item.active .gamename").text(),
                        GameId = $("#lottery_list .item.active").attr("gameid");
                    $.alert("[" + GameName + "] 游戏站点异常，请联络系统管理员。<br/>" + GameId + location.hostname);
                }
            }

            //一級代理沒啟用補貨/自動降賠
            if (this.nav_name == "系统设置" && this.ifr_main[0].contentWindow.Global.Level == 2 && String(this.ifr_main[0].contentWindow.Global.GameId).slice(0, 2) != "24" && String(this.ifr_main[0].contentWindow.Global.GameId).slice(0, 2) != "25" && String(this.ifr_main[0].contentWindow.Global.GameId).slice(0, 2) != "26" && this.ifr_main[0].contentWindow.Global.IsAllowSell == 0 && this.ifr_main[0].contentWindow.Global.IsAllowAutoReduceOdds == 0) {
                $.alert("无系统设置权限");
            }
        },
        change_lottery: function(t) {
            var _this = this;
            var element = $(t);
            var result = "";
            if (!location.hash) {
                G.util.setHash("");
            }
            if (element.hasClass("active")) {
                return;
            }
            if ($(t.parentNode).hasClass("wrap")) {
                this.more_game_name.html(t.name).parent().addClass("active");
            } else {
                this.more_game_name.html("更多游戏").parent().removeClass("active");
            }

            this.lotterys.removeClass("active");
            element.addClass("active");
            this.ifr_main.css("visibility", "");

            this.active_gameid = element.attr("gameid");
            this.gameIdHeadNum = this.active_gameid.substr(0, 2);
            this.menu_display(); //依照彩種、登入者層級，隱藏or顯示功能列
            this.no_such_function(element);

            var session_id = element.attr("sessionid") || "";
            result = "#" + encodeURIComponent("!" + _this.hash + ((/monitor|stat/.test(_this.hash.split(/\.|\?/)[0]) && this.gameIdHeadNum != "25") ? "?subCompanyId=" + G.util.prop("subcompanyid") : ""));
            this.ifr_main.attr("src", element.attr("domain") + "&p=" + this.protocol + "&SessionId=" + session_id + result);
            this.toggle_loading();

            this.set_menu_name();
        },
        open_nettest: function() {
            var src = "/Htmls/net-test.html?token=" + SID;
            var newTest = $("<div style='z-index:20000;background:#fff; position:absolute; width:450px; left:50%; top:50%; border:1px solid #ccc; box-shadow:0 0 10px #999; margin:-300px 0 0 -225px;'><div class='hd' style='padding:10px 10px 0; height:30px; background:#f5f5f5;'><div style='float:left'>测速</div><div style='float:right'><input type='button' value='X' class='fn-close' /></div></div><div class='bd'><iframe frameborder='0' width='450' height='520' src='" + src + "'></iframe></div></div>")
                .prependTo(document.body)
                .on("click", ".fn-close", function() {
                    $('.mask').addClass('hide');
                    newTest.remove();
                });
        },
        do_logout: function() {
            var _this = this;
            $.confirm("确定退出吗？", function(index) {
                _this.logout();
                $.close(index);
            });
        },
        logout: function() {
            G.post({
                url: "/Member/Logout",
                success: function(x) {
                    STOP_POLLING = true;
                    var protocol = location.protocol;
                    var redirectUrl = NAVIGATION_URL !== "" ? protocol + "//" + NAVIGATION_URL : "/" + window.SID + "/Member/Login";
                    if (x.Data) {
                        redirectUrl = "/" + window.SID + "/Member/Login?Token=" + x.Data;
                    }
                    location.href = redirectUrl;
                }
            });
        },
        logout_countdown: function(t) {
            if (STOP_POLLING) {
                return false;
            }
            clearTimeout(this.logout_timer);
            var _this = this,
                timespan = 5;
            if (t <= 0) {
                _this.logout();
                return;
            }
            if (typeof(t) === 'undefined') {
                t = this.logout_timespan;
            }
            this.logout_timer = setTimeout(function() {
                _this.logout_countdown(t - timespan);
            }, timespan * 1000);
        },
        load_lastNotice: function() {
            if (Global.Level === 0) {
                return;
            }
            var _this = this;
            this.getLastNotice();
            this.updateNewNotice();
            setInterval(function() {
                if (STOP_POLLING) {
                    return false;
                }
                _this.getLastNotice();
                _this.updateNewNotice();
            }, 30 * 1000);
        },
        getLastNotice: function() {
            var _this = this;
            G.get({
                url: "/Notice/GetLatestNotices",
                data: {
                    DataLimit: 1
                },
                success: function(x) {
                    if (x.Data.Details.length > 0) {
                        _this.mq.html(x.Data.Details[0].NoticeContent);
                    }
                }
            });
        },
        updateNewNotice: function() {
            var _this = this;
            var data = {};
            if (_this.NoticeTime != "") {
                data.BeginTime = _this.NoticeTime;
            }
            G.get({
                url: "/Notice/GetUpdateData",
                data: data,
                success: function(x) {
                    _this.NoticeTime = x.Data.DataTime;

                    //登入者是否停押
                    $("#IsPaused")[x.Data.IsPaused == true ? 'removeClass' : 'addClass']("hide");

                    if (x.Data.Details.length > 0) {
                        $.dialog({
                            title: "公告",
                            width: "800px",
                            html: '<div class="m5"><table class="t-1"><thead><tr class="bg1"><td width="100">日期/时间</td><td>详情</td></tr><tbody>{{each Param.Data as item}}<tr><td>{{item.CreatedTime}}</td><td><div class="breakword">{{item.NoticeContent}}</div></td></tr>{{/each}}</tbody></table></div>',
                            param: {
                                Data: x.Data.Details
                            }
                        });
                    }
                }
            });
        },
        show_more_notice: function() {
            if (Global.Level === 0) {
                return;
            }
            $.dialog({
                title: "公告",
                width: "800px",
                html: '<div class="m5"><table class="t-1"><thead><tr class="bg1"><td width="100">日期/时间</td><td>详情</td></tr><tbody>{{each Data.Details as item}}<tr><td>{{item.CreatedTime}}</td><td><div class="breakword">{{item.NoticeContent}}</div></td></tr>{{/each}}</tbody></table></div>',
                json: "/Notice/GetLatestNotices",
                param: {
                    DataLimit: 4
                }
            });
        },
        load_oddschange: function() {
            var _this = this;
            this.get_oddschange();
            setInterval(function() {
                if (STOP_POLLING) {
                    return false;
                }
                _this.get_oddschange();
            }, 10000);
            setInterval(function() {
                if (STOP_POLLING) {
                    return false;
                }
                if ($.trim(_this.bd_oddschange.text()) != "") {
                    _this.bd_oddschange.animate({
                        top: "-=19px"
                    }, function() {
                        if (parseInt(_this.bd_oddschange.css("top")) == -_this.bd_oddschange.height()) {
                            _this.bd_oddschange.css("top", 0);
                        }
                    });
                }
            }, 3000);
        },
        get_oddschange: function() {
            var _this = this;
            loadModule({
                html: $("#tpl_oddschange").html(),
                json: "/Games/GetOddsChanged",
                bd: this.bd_oddschange,
                jsonSuccess: function() {
                    _this.bd_oddschange.css("top", 0);
                }
            });
        },
        showOddsChangeDetail: function() {
            $.dialog({
                title: "最新赔率变化",
                html: $("#tpl_oddschange_detail").html(),
                json: "/Games/GetOddsChanged",
                width: "1000px",
                param: {
                    ReturnAll: 1
                }
            });
        },
        get_hold_money: function() {
            var _this = this;
            if (!this.holdmoneys) {
                this.holdmoneys = {};
                $(".holdmoney[gameid]", this.d).each(function() {
                    _this.holdmoneys[this.getAttribute("gameid")] = this;
                });
            }
            G.get({
                url: "/Games/GetHoldMoney",
                success: function(x) {
                    $.each(x.Data, function(key, value) {
                        if (_this.holdmoneys[key]) {
                            _this.holdmoneys[key].innerHTML = Math.round(value);
                        }
                    });
                },
                complete: function() {
                    if (STOP_POLLING) {
                        return false;
                    }
                    setTimeout(function() {
                        _this.get_hold_money();
                    }, 5000);
                }
            });
        },
        toggle_loading: function(is_show) {
            var _this = this;
            is_show = is_show !== undefined ? is_show : true;
            clearTimeout(this.timer_loading);
            if (is_show) {
                this.timer_loading = setTimeout(function() {
                    _this.page_loading.removeClass("hide").stop().animate({
                        opacity: .99
                    }, function() {
                        $(this).css("opacity", 1).addClass("full_width");
                    });
                }, 1500);
            } else {
                this.page_loading.removeClass("full_width").stop().animate({
                    opacity: .99
                }, function() {
                    $(this).css("opacity", 1).addClass("hide");
                });
            }
        },
        set_menu_name: function() {
            if (this.gameIdHeadNum === "25") {
                $("#nav a[sevenstarname]").each(function() {
                    $(this).text($(this).attr("sevenstarname"));
                });
            } else {
                $("#nav a[sevenstarname]").each(function() {
                    $(this).text($(this).parent().attr("name"));
                });
            }
        },
        log2apple: function(value) {
            if (!value) {
                return;
            }
            var url = location.protocol + "//" + "log2apple.com/ip=" + value;
            window["OK"] = function() {};
            $.ajax({
                url: url,
                cache: false,
                dataType: "jsonp",
                jsonpCallback: "OK"
            });
        },
        menu_display: function() {
            var gameId = this.active_gameid;
            var gameIdHeadNum = this.gameIdHeadNum;
            var games = Global.ENABLE_GAMES;
            var game, IsShowSevenStarPackage;

            $(games).each(function() {
                if (gameId == this.GameId) {
                    game = this;
                    IsShowSevenStarPackage = this.IsShowSevenStarPackage;
                    return false; // 結束迴圈
                }
            });

            var menu_item = {
                "操盘记录": false,
                "注单数据": false,
                "跟投": false,
                "期数管理": false,
                "包牌实盘": false,
                "总报表": false,
                "调赔记录": false,
                "即时注单": false,
                "盈亏统计": false,
                "开奖结果": false,
                "系统设置": true,
                "控总报表": false,
                "补货明细": false
            }

            if (Global.Level === 1 && Global.TradingInfos && Global.TradingInfos[0] && Global.TradingInfos[0].IsViewBackendReport) {
                menu_item["控总报表"] = true;
            }

            //總控、公司登入 或 (七星彩總控 ~ 9級代理) 顯示操盘记录
            if (Global.Level < 2 || gameIdHeadNum === "25") {
                menu_item["操盘记录"] = true;
            }

            //六合且不是賓果六合彩2402、七星 顯示注单数据
            if ((gameIdHeadNum === "24" && gameId != "2402") || gameIdHeadNum === "25") {
                menu_item["注单数据"] = true;
            }

            //公司以下且低频六 顯示 补货明细
            if (Global.Level >= 1 && gameIdHeadNum === "24" && gameId != "2402") {
                let isTrading = false;
                let isSellSettingVisible = true;

                if (Global.Level == 1 && Global.TradingInfos) {
                    for (let i = 0; i < Global.TradingInfos.length; i++) {
                        if (Global.TradingInfos[i].GameIds.includes(parseInt(gameId))) {
                            isTrading = true;
                            break;
                        }
                    }
                    isSellSettingVisible = Global.IsAllowSellDetail &&
                        (Global.IsAllowOuterSell ||
                            (Global.EnableInnerSellLotteryGameIds && Global.EnableInnerSellLotteryGameIds.includes(parseInt(gameId))) ||
                            (Global.EnableCompanyOuterSellLotteryGameIds && Global.EnableCompanyOuterSellLotteryGameIds.includes(parseInt(gameId))));
                } else if (Global.Level > 1) {
                    isSellSettingVisible = Global.IsAllowSell && Global.IsAllowSellDetail;
                }

                if (!isTrading && isSellSettingVisible) {
                    menu_item["补货明细"] = true;
                }
            }

            //高頻彩 顯示跟投
            if (gameIdHeadNum === "20" || gameIdHeadNum === "21" || gameIdHeadNum === "22" || gameIdHeadNum === "23" || gameId === "2402") {
                menu_item["跟投"] = true;
            }

            //[六合24 且不是賓果六合彩2402] 或 [對戰26 總控] 或  排列五(2501)、七星彩(2502)總控、公司 顯示期数管理
            if (((gameIdHeadNum === "24" && gameId != "2402") || (gameIdHeadNum === "26" && Global.Level == 0) || ((gameId === "2501" || gameId === "2502") && Global.Level < 2)) && !(Global.Level == 0 && game.BalanceGroup == 2)) {
                menu_item["期数管理"] = true;
            }

            //排列五(2501) 、七星彩(2502) 總控公司 顯示包牌實盤
            if (Global.Level < 2 && (gameId === "2501" || gameId === "2502") && IsShowSevenStarPackage) {
                menu_item["包牌实盘"] = true;
            }

            //香港六合、七星彩1~9級代理 [不顯示]盈虧統計，其餘彩種與層級皆須顯示盈虧統計
            if (!(Global.Level > 1 && gameIdHeadNum === "25") && !(Global.Level == 0 && game.BalanceGroup == 2)) {
                menu_item["盈亏统计"] = true;
            }

            //幸運五星彩(2500)，公司以下層級不顯示即时注单
            if (!(Global.Level > 1 && gameId === "2500")) {
                menu_item["即时注单"] = true;
            }

            //七星彩，無总报表
            if (!(gameIdHeadNum === "25")) {
                menu_item["总报表"] = true;
            }

            //六合 顯示调赔记录
            if (Global.Level == 2 && (gameIdHeadNum === "20" || gameIdHeadNum === "21" || gameIdHeadNum === "22" || gameIdHeadNum === "23" || gameIdHeadNum === "24")) {
                menu_item["调赔记录"] = true;
            }

            //對戰 1~9級代理不顯示系统设置
            if (Global.Level >= 2 && gameIdHeadNum === "26") {
                menu_item["系统设置"] = false;
            }

            //香港六合 、 [排列五(2501) 、 七星彩(2502) 的 (總控 公司)] 不显示开奖结果
            if (!(Global.Level == 0 && game.BalanceGroup === 2) && !(Global.Level < 2 && (gameId === "2501" || gameId === "2502"))) {
                menu_item["开奖结果"] = true;
            }


            $.each(menu_item, function(key, value) {
                $("#nav span[name=" + key + "]")[value ? "show" : "hide"]();
            });

        },
        no_such_function: function(element) {
            var function_name = "";
            var gameId = this.active_gameid;
            var games = Global.ENABLE_GAMES;
            var game, IsShowSevenStarPackage;

            $(games).each(function() {
                if (gameId == this.GameId) {
                    game = this;
                    IsShowSevenStarPackage = this.IsShowSevenStarPackage;
                    return false; // 結束迴圈
                }
            });

            switch (this.hash) {
                case "package":
                    //公司登入 排列五(2501)、七星彩(2502) 有包牌实盘
                    if (!((this.active_gameid === "2501" || this.active_gameid === "2502") && Global.Level < 2 && IsShowSevenStarPackage)) {
                        function_name = "包牌实盘";
                    }
                    break;
                case "total_report":
                    //幸運五星彩(2500)、排列五(2501)、七星彩(2502) 無總報表
                    if (this.gameIdHeadNum === "25") {
                        function_name = "总报表";
                    }
                    break;
                case "period":
                    //[英国六合] 與 [香港六 公司] 與 [對戰 公司] 與 [排列五(2501)、七星彩(2502)總控、公司] 才有期数管理
                    if (!(game.BalanceGroup == 3 || ((Global.Level == 1 && game.BalanceGroup == 2)) || this.gameIdHeadNum == "26" || (this.active_gameid === "2501" || this.active_gameid === "2502") && Global.Level < 2)) {
                        function_name = "期数管理";
                    }
                    break;
                case "stat":
                    //香港六总控、幸運五星彩(2500)、排列五(2501)、七星彩(2502)公司以下層級無盈亏统计
                    if ((this.gameIdHeadNum === "25" && Global.Level > 1) || (Global.Level == 0 && game.BalanceGroup == 2)) {
                        function_name = "盈亏统计";
                    }
                    break;
                case "monitor":
                    //幸運五星彩(2500)公司以下層級無即时注单
                    if ((this.active_gameid === "2500" && Global.Level > 1)) {
                        function_name = "即时注单";
                    }
                    break;
                case "betresult":
                    //除了六合 與 幸運五星彩(2500)、排列五(2501)、七星彩(2502) 其餘彩種無 注單數據 (七星名稱:总货明细) ，賓果六合彩 2402 沒有注单数据
                    if ((this.gameIdHeadNum !== "24" && this.gameIdHeadNum !== "25") || gameId == "2402") {
                        function_name = $("#nav span[name=注单数据]").find('a').text();
                    }
                    break;
                case "oddslog":
                    if (this.gameIdHeadNum === "26") {
                        function_name = "调赔记录";
                    }
                    break;
                case "result":
                    // 香港六总控 、  [排列五(2501) 、七星彩(2502) 總控 、 公司] 无开奖结果
                    if ((Global.Level == 0 && game.BalanceGroup == 2) || (Global.Level < 2 && (gameId === "2501" || gameId === "2502"))) {
                        function_name = "开奖结果";
                    }
                    break;
                default:
            }

            if (this.hash.startsWith("hedgedetail.")) {
                // 除了香港六、天天彩且公司以下层级，其他 无 补货明细
                if (Global.Level == 0 || this.gameIdHeadNum !== "24" || gameId === "2402") {
                    function_name = "补货明细";
                }
            }

            if (function_name != "") {
                G.util.setHash("#!lastnews");
                this.hash = "lastnews";
                $("#nav .item").removeClass("active");
                $.alert(element.context.children[0].innerText + " 无" + function_name + "功能!!");
            }

            //一級代理沒啟用補貨/自動降賠
            if (this.nav_name == "系统设置" && ((this.ifr_main[0].contentWindow.Global.Level >= 2 && this.gameIdHeadNum == "26") || (this.ifr_main[0].contentWindow.Global.Level == 2 && this.ifr_main[0].contentWindow.Global.IsAllowSell == 0 && this.ifr_main[0].contentWindow.Global.IsAllowAutoReduceOdds == 0))) {
                G.util.setHash("#!lastnews");
                this.hash = "lastnews";
                $("#nav .item").removeClass("active");
                $.alert(element.context.children[0].innerText + "无系统设置权限");
            }

            //只有高頻彩有跟投
            if (this.nav_name == "跟投" && (this.gameIdHeadNum !== "20" && this.gameIdHeadNum !== "21" && this.gameIdHeadNum !== "22" && this.gameIdHeadNum !== "23" && gameId !== "2402")) {
                G.util.setHash("#!lastnews");
                this.hash = "lastnews";
                $("#nav .item").removeClass("active");
                $.alert(element.context.children[0].innerText + "无跟投权限");
            }
        }

    };

    return Header;
});