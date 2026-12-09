define([], function () {

    function Account(d) {
        this.d = $(d);
        this.id = d.id;
        this.json = d.json;
        this.param = d.json.Param;
    }

    function UpdateSplitMark() {
        if ($(".listop").html() != null &&
            $(".listop").html().indexOf(' |') < 0) {
            $(".listop").each(function () {
                var aLinks = $(this).find("a");
                aLinks.each(function (index) {
                    if (index !== aLinks.length - 1) {
                        $(this).after(" |");
                    }
                });
            });
        }
    }

    Account.prototype.init = function () {
        var _this = this;

        this.SetAccountHistoryUrl();

        //返回按鈕
        this.d.on('click', '.fn-accountBack', function () {
            parent.Global.AccountHistoryUrl.length -= 1;
            G.util.setHash(parent.Global.AccountHistoryUrl[parent.Global.AccountHistoryUrl.length - 1]);
        });

        this.d.on('click', '.fn-reset-history', function () {
            parent.Global.AccountHistoryUrl.length = 0;
        });

        this.d.on("click", ".fn-add-member", function () {
            var param = JSON.parse(this.getAttribute("param"));
            if (param.is_select) {
                G.util.emit("add_member", param);
            } else {
                G.util.setHash("#!account.account_basic?" + $.param(param));
            }
        });

        //帳戶狀態 (popup)
        this.d.on('click', '.fn-status-popup', function () {
            $('.status-bd').addClass('hide');
            $(this).next('.status-bd').removeClass('hide');
        });

        //帳戶狀態 (close btn)
        this.d.on('click', '.status-bd-close', function () {
            $(this).closest('.status-bd').addClass('hide');
        });

        this.d.on("click", ".switch", function () {
            _this.d.toggleClass("opened");
            Global.AccountListSwitchOpen = !Global.AccountListSwitchOpen;
        });

        //重置IP
        this.d.on("click", ".btn_reset_binding_ip", function () {
            G.util.emit("reset_binding_ip", { MemberId: $(this).data("memberid"), LevelName: $(this).data("levelname"), Account: $(this).data("account") });
        });

        //解綁OTP
        this.d.on("click", ".btn_reset_binding_otp", function () {
            G.util.emit("reset_binding_otp", { MemberId: $(this).data("memberid"), LevelName: $(this).data("levelname"), Account: $(this).data("account") });
        });

        //联调赔率
        this.d.on("click", "input[name=ChangeJointOdds]", function () {
            var _this = this;

            if ($(_this).prop("checked")) {
                $.confirm("勾选后，总控调整赔率时公司会连动调整",
                    function (index) {
                        G.util.emit("change_joint_odds",
                            { MemberId: $(_this).data("memberid"), Enabled: $(_this).prop("checked") });

                        $.close(index);
                    },
                    function () {
                        $(_this).attr("checked", null);
                    });
            } else {
                G.util.emit("change_joint_odds", { MemberId: $(_this).data("memberid"), Enabled: $(_this).prop("checked") });
            }
        });

        //赔率差
        this.d.on("click", ".fn-odds-gap-setting", function () {
            G.util.emit("odds-gap-setting", $(this).data());
        });

        //实际占成
        this.d.on("click", ".fn-actual-hold-rate", function () {
            G.util.emit("actual-hold-rate", $(this).data());
        });

        //货量折扣
        this.d.on("click", ".fn-hold-money-discount", function () {
            G.util.emit("hold-money-discount", $(this).data());
        });

        //彩种额度
        this.d.on("click", ".fn-game-amount", function () {
            var json = JSON.parse(JSON.stringify(_this.json));
            json.Param.MemberListIndex = $(this).data("index");
            $.dialog({
                title: "彩种额度",
                html: $("#tpl_game_amount").html(),
                param: json
            });
        })

        this.d.on("click", ".btn_edit_member", function () {
            G.util.emit("edit_member", $(this).data());
        });

        this.d.on("click", ".btn_isdisabled_member", function () {
            G.util.emit("isdisabled_member", { MemberId: $(this).data("memberid"), State: $(this).data("state"), GameId: Global.GameId });
        });

        this.d.on("click", ".btn_ispaused_member", function () {
            G.util.emit("ispaused_member", { MemberId: $(this).data("memberid"), State: $(this).data("state"), GameId: Global.GameId });
        });

        this.d.on("click", ".btn_islocked_member", function () {
            G.util.emit("islocked_member", { MemberId: $(this).data("memberid"), State: $(this).data("state"), GameId: Global.GameId });
        });

        this.d.on("click", ".fn-savedraw", function () {
            G.util.emit("savedraw", this.name);
        });

        this.d.on("click", ".fn-memberlogin", function () {
            G.util.emit("log_memberlogin", $(this).data());
        });

        this.d.on("click", ".fn-membermanage", function () {
            G.util.emit("log_membermanage", $(this).data());
        });

        this.d.on("click", ".fn-iscustomaccount", function () {
            G.util.emit("iscustomaccount", $(this).data());
        });

        this.d.on("click", ".fn-iscandelete", function () {
            G.util.emit("iscandelete", $(this).data());
        });

        this.d.on("click", ".fn-submembers", function () {
            G.util.emit("submembers", $(this).data("memberid"));
        });

        this.d.on("click", ".fn-holdsetting", function () {
            var index = $(this).attr("index"),
                data = _this.json.Data.MemberList[index].HoldSetting,
                parent_level = $(this).attr("parent_level");

            $.dialog({
                title: "游戏占成",
                html: "/Htmls/Account/list-holdsetting.html",
                param: { HoldSetting: data, parent_level: parent_level }
            });
        });

        //密保
        this.d.on("click", ".fn-reset-safecode", function () {
            G.util.emit("reset-safecode", $(this).data());
        });

        this.form = $("form", this.d).on("change", "select", function () {
            _this.do_search();
        });

        this.form.validate({
            submitHandler: function (form) {
                _this.do_search(form);
            }
        });

        $("#paging").pagination({
            data: {
                pageIndex: this.json.Data.SearchModel.PageIndex,
                recordCount: this.json.Data.SearchModel.RecordCount,
                pageSize: this.json.Data.SearchModel.PageSize
            },
            done: function (pageindex, pagesize) {
                _this.get_pagedata(pageindex, pagesize);
            }
        });

        doc.bind("add_member.account." + this.id, function () {

        });

        doc.bind("reload." + this.id, function () {
            G.util.reload();
        });

        this.get_lower_member_count();

        if (Global.AccountListSwitchOpen) {
            _this.d.toggleClass("opened");
        }

        G.account_list_url_param = $.param(this.json.Param);

        UpdateSplitMark();
    };

    Account.prototype.SetAccountHistoryUrl = function () {
        var url = G.util.getHash(),
            url_index = parent.Global.AccountHistoryUrl.indexOf(url);

        if (url_index > -1) {
            parent.Global.AccountHistoryUrl.length = url_index + 1; //delete 返回Url Arry
        } else {
            parent.Global.AccountHistoryUrl.push(url); //add 返回Url Arry
        }

        if (parent.Global.AccountHistoryUrl.length > 1) { $('.fn-accountBack').removeClass('hide'); }
    }

    Account.prototype.get_lower_member_count = function () {
        G.get({
            url: "/Member/GetLowerMemberCount",
            data: { MoneyType: this.json.Param.moneytype },
            success: function (x) {
                $("#member_level .more").each(function (i, item) {
                    this.innerHTML = 0;
                    var level = this.getAttribute("level");
                    $.each(x.Data.MemberCountList, function (j, obj) {
                        if (obj.Level == level) {
                            item.innerHTML = obj.MemberCount;
                            return false;
                        }
                    });
                });

                $("#online_member_count").html(x.Data.OnlineMemberCount);
                $("#online_proxy_count").html(x.Data.OnlineMiddlemanCount);

                $("#max_online_member_count").html(x.Data.OnlineMaxMemberCount);
                $("#max_online_proxy_count").html(x.Data.OnlineMaxMiddlemanCount);
            }
        });
    };

    Account.prototype.do_search = function (form) {
        this.form[0].pageindex.value = 1;
        G.util.setHash("#!account.list?" + this.form.serialize().replace(/\+/g, " "));
    };

    Account.prototype.get_pagedata = function (pageindex, pagesize) {
        this.form[0].pageindex.value = pageindex;
        this.form[0].pagesize.value = pagesize;
        G.util.setHash("#!account.list?" + this.form.serialize().replace(/\+/g, " "));
    };

    return Account;
});
