define([], function () {

    function Header(d) {
        this.d = $(d);
        this.hash = "";
    }

    Header.prototype = {
        init: function () {
            var _this = this;
            this.main = $("#main");
            this.ifr_result = $("#ifr_result");
            this.ifr_main = $("#ifr_main");
            this.logout_timer = null;
            this.logout_timespan = 90 * 60; // 90 mins
            this.page_loading = $("#page_loading");
            this.more_game_name = $("#more_game_name");
            this.protocol = location.protocol.indexOf("https") == -1 ? 1 : 2;
            
            $(".logo").html(COMPANY_NAME);
            $("#nav a").click(function () {
                _this.setRouter(this);
                return false;
            });

            this.d.on("click", ".fn-game-sort", function () {
                $.dialog({
                    title: "选择显示游戏",
                    width: "300px",
                    html: $("#tpl_game_sort").html(),
                    param: { ENABLE_GAMES: Global.ENABLE_GAMES }
                });
            });

            $("#btn_logout").click(function () {
                _this.do_logout();
                return false;
            });

            this.d.on("click", ".fn-customer", function () {
                var url = this.getAttribute("_href");
                var windowName = "Instance" + new Date().getTime();
                var features = {
                    width: 600,
                    height: 600,
                    scrollbars: 'yes'
                };
                // Reset for cross browsers
                var resetWindowOpen = "top=0,left=0,location=yes,menubar=no,status=no,toolbar=no,";
                var windowFeatures = resetWindowOpen + $.map(features, function (val, key) {
                    return key + '=' + val;
                }).join(',');
                window.open(url, windowName, windowFeatures);
            });

            $(window).on("click keydown", function () {
                _this.logout_countdown();
            });

            this.lotterys = $("#lottery_list .item[domain]").click(function () {
                _this.change_lottery(this);
                return false;
            });

            this.mq = $("#mq");
            this.more_notice = $("#fn_more_notice").click(function () {
                _this.show_more_notice();
            });

            this.default_web = this.lotterys.filter(".active");
            this.ifr_main.attr("src", this.default_web.attr("domain") + "&p=" + this.protocol);

            doc.on("logout", function () {
                _this.logout();
            });

            doc.bind("pageready", function (e, url) {
                _this.ifr_result.attr("src", url.replace("App/Index", "App/GetLatestDrawResult"));
                $("#lottery_list .item.active").attr("SessionID", _this.ifr_main[0].contentWindow.SID);
                clearTimeout(_this.timer_loading);
                _this.toggle_loading(false);
            });
            //綁定IP
            doc.bind("binding_ip", function (e, data) {
                G.post({
                    url: "/Member/AddMemberBindingIps",
                    data: { BindingIps: data.BindingIps },
                    success: function () {
                        $.alert("保存成功", function (index) {
                            G.util.emit("location_reload");
                            $.close(index);
                        });
                    },
                    complete: function () {
                    }
                });
            });

            //刪除IP
            doc.bind("delete_binding_ip", function (e, data) {
                G.post({
                    url: "/Member/DeleteMemberBindingIp",
                    data: { BindingIp: data.BindingIp },
                    success: function () {
                        $.alert("保存成功", function (index) {
                            G.util.emit("location_reload");
                            $.close(index);
                        });
                    },
                    complete: function () {
                    }
                });
            });

            //綁定OTP
            doc.bind("binding_otp", function (e, data) {
                $.dialog({
                    title: "谷歌验证",
                    width: "600px",
                    html: "/Htmls/BindOTP/bindOTP.html",
                    json: "/Member/GetGaQrCode"
                });
            });

            //恢复导航状态
            doc.bind("restore", function () {
                $("#nav a").removeClass("active").eq(0).addClass("active");
                _this.hash = "";
            });

            //接收游戏命令更新全局参数
            doc.bind("update_prop", function (e, data) {
                G.util.prop(data.key, data.val, data.is_cookie);
            });

            //游戏跳转方式投
            doc.bind("route_to_waybet", function (e, data) {
                _this.hash = "#!waybet";
                _this.lotterys.filter(function () { return this.id == data; }).click();
            });

            //偵測閒置登出
            this.logout_countdown();

            //公告輪巡
            this.load_lastNotice();

            this.toggle_loading();
        },
        open_nettest: function () {
            var src = "/Htmls/net-test.html?token=" + SID;
            var newTest = $("<div style='z-index:20000;background:#fff; position:absolute; width:450px; left:50%; top:50%; border:1px solid #ccc; box-shadow:0 0 10px #999; margin:-300px 0 0 -225px;'><div class='hd' style='padding:10px 10px 0; height:30px; background:#f5f5f5;'><div style='float:left'>测速</div><div style='float:right'><input type='button' value='X' class='fn-close' /></div></div><div class='bd'><iframe frameborder='0' width='450' height='520' src='" + src + "'></iframe></div></div>")
                .prependTo(document.body)
                .on("click", ".fn-close", function () {
                    $('.mask').addClass('hide');
                    newTest.remove();
                });
        },
        setRouter: function (t) {
            var href = $(t).attr("href");
            try {
                if (this.ifr_main.attr("src") && this.ifr_main[0].contentWindow.G && this.ifr_main[0].contentWindow.G.instance.header) {
                    this.ifr_main[0].contentWindow.layer.closeAll(); //切換頁籤功能，關閉全部彈窗
                }
            } catch (ex) {
                var GameName = $("#lottery_list .item.active").text();
                $.alert("[" + GameName + "] 游戏站点异常，请联络系统管理员。<br/>" + document.domain);
                return false;
            }

            if (/^#!.+/.test(href)) {
                if (t.target == "ifr_main") {
                    $(t).addClass("active").siblings().removeClass("active");
                    this.hash = $(t).attr("href");
                    G.util.emit("change_hash", href);
                    G.util.setHash("");
                } else {
                    $(t).addClass("active").siblings().removeClass("active");
                    G.util.setHash(href);
                }
            } else {
                if (t.className == "fn-netspeed") {
                    this.open_nettest();
                } else if (t.name == "index") {
                    $(t).addClass("active").siblings().removeClass("active");
                    if (document.getElementById("ifr_main").contentWindow.G) {
                        this.hash = "";
                        G.util.setHash("");
                        G.util.emit("change_hash", document.getElementById("ifr_main").contentWindow.G.InitHash);
                    }
                } else {
                    G.util.setHash("");
                }
            }
        },
        change_lottery: function (t) {
            var _this = this;
            var element = $(t);
            if (!location.hash) {
                G.util.setHash("");
            }
            if (element.hasClass("active")) { return; }
            if ($(t.parentNode).hasClass("wrap")) {
                this.more_game_name.html(t.name).parent().addClass("active");
            } else {
                this.more_game_name.html("更多游戏").parent().removeClass("active");
            }
            this.lotterys.removeClass("active");
            element.addClass("active");
            var session_id = element.attr("sessionid") || "";
            this.ifr_main.attr("src", element.attr("domain") + "&p=" + this.protocol +  "&SessionId=" + session_id + this.hash);
            _this.toggle_loading();
        },
        do_logout: function () {
            var _this = this;
            $.confirm("确定退出吗？", function (index) {
                _this.logout();

                $.close(index);
            });
        },
        logout: function () {
            G.post({
                url: "/Member/Logout",
                success: function (x) {
                    var protocol = location.protocol;
                    var redirectUrl = NAVIGATION_URL !== "" ? protocol + "//" + NAVIGATION_URL : "/" + window.SID + "/Member/Login";
                    if (x.Data) {
                        if (x.Data.startsWith("http")) {
                            redirectUrl = x.Data;
                        } else if (x.Data == "LogoutSuccess") {
                            redirectUrl = "/App/LogoutSuccess";
                        } else {
                            redirectUrl = "/" + window.SID + "/Member/Login?Token=" + x.Data;
                        }
                    }
                    location.href = redirectUrl;
                }
            });
        },
        logout_countdown: function (t) {
            clearTimeout(this.logout_timer);
            if (STOP_POLLING) { return false; }
            var _this = this, timespan = 5;
            if (t <= 0) {
                _this.logout();
                return;
            }
            if (typeof (t) === 'undefined') {
                t = this.logout_timespan;
            }
            this.logout_timer = setTimeout(function () {
                _this.logout_countdown(t - timespan);
            }, timespan * 1000);
        },
        load_lastNotice: function () {
            var _this = this;
            this.getLastNotice();
            this.updateNewNotice();
            setInterval(function () {
                if (STOP_POLLING) { return false; }
                _this.getLastNotice();
                _this.updateNewNotice();
            }, 30 * 1000);
        },
        getLastNotice: function () {
            var _this = this;
            G.get({
                url: "/Notice/GetLatestNotices",
                data: { DataLimit: 1 },
                success: function (x) {
                    if (x.Data.Details.length) {
                        _this.mq.html(x.Data.Details[0].NoticeContent); // write to scrolling
                        try {
                            G.util.emit("update_notice", x.Data.Details[0].NoticeContent);
                        } catch (ex) { }
                        latestNotice = x.Data.Details[0].NoticeContent; // write as global variable
                    }
                }
            });
        },
        updateNewNotice: function () {
            var _this = this;
            var data = {};
            if (_this.NoticeTime != "") {
                data.BeginTime = _this.NoticeTime;
            }
            G.get({
                url: "/Notice/GetUpdateData",
                data: data,
                success: function (x) {
                    _this.NoticeTime = x.Data.DataTime;
                    if (x.Data.Details.length > 0) {
                        $.dialog({
                            title: "公告",
                            width: "800px",
                            html: '<div class="m5"><table class="t-1"><thead><tr class="bg1"><td width="100">日期/时间</td><td>详情</td></tr><tbody>{{each Param.Data as item}}<tr><td>{{item.CreatedTime}}</td><td><div class="breakword">{{item.NoticeContent}}</div></td></tr>{{/each}}</tbody></table></div>',
                            param: { Data: x.Data.Details }
                        });
                    }
                }
            });
        },
        show_more_notice: function () {
            $.dialog({
                title: "公告",
                width: "800px",
                html: '<div class="m5"><table class="t-1"><thead><tr class="bg1"><td width="100">日期/时间</td><td>详情</td></tr><tbody>{{each Data.Details as item}}<tr><td>{{item.CreatedTime}}</td><td><div class="breakword">{{item.NoticeContent}}</div></td></tr>{{/each}}</tbody></table></div>',
                json: "/Notice/GetLatestNotices",
                param: { DataLimit: 4 }
            });
        },
        toggle_loading: function (is_show) {
            var _this = this;
            is_show = is_show !== undefined ? is_show : true;
            clearTimeout(this.timer_loading);
            if (is_show) {
                this.timer_loading = setTimeout(function () {
                    _this.page_loading.removeClass("hide").stop().animate({ opacity: 0.99 }, function () {
                        $(this).css("opacity", 1).addClass("full_width");
                    });
                }, 1500);
            } else {
                this.page_loading.removeClass("full_width").stop().animate({ opacity: 0.99 }, function () {
                    $(this).css("opacity", 1).addClass("hide");
                });
            }
        }
    };

    return Header;
});
