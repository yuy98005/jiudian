define([], function () {
    function AddFollowBet(d) {
        this.d = $(d);
        this.id = d.id;
        this.json = d.json;
    }

    AddFollowBet.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            rules: this.setRules(),
            submitHandler: function (form) {
                var fn = form.getAttribute("fn") || "doSave";
                _this[fn](form);
            }
        });
        this.FollowBetTargetIds = $("#FollowBetTargetIds");
        this.TargetMemberNames = $("#TargetMemberNames");
        this.d.on("click", ".fn-list", function () {
            $.dialog({
                title: "选择账号",
                width: "800px",
                html: $("#tpl_members").html(),
                jsondata: { Data: _this.json.Data.Targets }
            });
        });
        this.GameIds = $("[name=GameIds]", this.form);
        this.selectAllLotteries = $(".fn-select-all");
        this.d.on("click", ".fn-select-all", function () {
            _this.GameIds.prop("checked", $(this).prop("checked"));
        });
        this.GameIds.on("click", function () {
            _this.selectAllLotteries.prop("checked", _this.GameIds.filter(":checked").length === _this.GameIds.length);
        });
        this.d.on("blur", '[_name="SafeCode"]', function () {
            var $this = $(this),
                $systemName = $this.parent().siblings().find('[_name="SystemName"]');

            if (!this.value) {
                $systemName.val("");
                return;
            }
        });

        if (this.id == "member_list") {

            this.do_render_member();

            this.d.on("change", "[name=memberlevel]", function () {
                _this.do_render_member();
            });

            this.d.on("click", "#all_members label input[type=checkbox]", function () {
                var arr = this.name.split("_");
                _this.json.Data[arr[0]][arr[1]].Selected = this.checked;
            });

            this.btn_confirm_member = $("#btn_confirm_member", this.d).on("click", function () {
                _this.do_save_target_members();
            });
        }
    };

    AddFollowBet.prototype.setRules = function () {
        var i, j, obj = {}, arr = ["SafeCode", "Account", "DispatchRate"];
        for (i = 0; i < 5; i++) {
            for (j = 0; j < 3; j++) {
                (function (i, j, obj, arr, $) {
                    obj[arr[j] + i] = {
                        required: function (element) {
                            return $(element.parentNode.parentNode).find("input").filter(function () { return this.value !== ""; }).length !== 0;
                        }
                    };
                })(i, j, obj, arr, $);
            }
        }
        return obj;
    };

    AddFollowBet.prototype.doSave = function (form) {
        var data = this.beforeSend();
        if (!data) {
            return false;
        }
        var action = data.FollowBetSettingId == 0 ? "/FollowBet/AddFollowBetSetting" : "/FollowBet/UpdateFollowBetSetting";
        var _form = form;
        G.post({
            url: action,
            data: { Data: JSON.stringify(data) },
            success: function (r) {
                $.alert(r.Data + "保存成功", function () {
                    history.back();
                });
            },
            complete: function () {
                $(_form).find(".follow_bet_members input").removeAttr("disabled");
                $(_form).find("input[type=submit]").prop("disabled", false);
            }
        });
    };

    AddFollowBet.prototype.beforeSend = function () {
        var arr = [], obj = {}, data;

        if ($("#FollowBetTargetIds").val() === "") {
            $.alert("请选择帐号");
            return false;
        }
        if ($('input[name="GameIds"]:checked').length < 1) {
            $.alert("请选择游戏");
            return false;
        }
        if ($("#FollowBetRate").val() === "") {
            $.alert("必须输入跟投比例");
            return false;
        }

        var totalDispatchRate = 0;
        var haveError = false;
        $("#tbody tr", this.d).each(function (index) {
            obj = {};
            $("input", this).each(function () {
                obj[this.getAttribute("_name")] = this.value;
            });

            if (obj.SafeCode === "" && obj.Account === "") {
                return true;
            }

            if (obj.SafeCode !== "" && obj.Account !== "" && obj.Password === "" &&
                $("input[name=Password" + index + "]").attr("placeholder") !== "不修改请留空") {
                $.alert("投注会员 " + obj.Account + " 密码不得为空");
                $("input[name=Password" + index + "]").focus();
                haveError = true;
                return false;
            }

            if (obj.DispatchRate === "") {
                $.alert("投注会员 " + obj.Account + " 分配比例不得为空");
                haveError = true;
                return false;
            }

            totalDispatchRate += parseFloat(obj.DispatchRate);

            obj.Info = callSecret(encodeURIComponent(obj.Account) + "," + encodeURIComponent(obj.Password) + "," + encodeURIComponent(obj.SafeCode));
            delete obj.Account;
            delete obj.Password;

            if (obj.SafeCode !== "") {
                delete obj.SafeCode;
                arr.push(obj);
            }

            return true;
        });

        if (haveError) {
            return false;
        }

        if (arr.length < 1) {
            $.alert("请添加投注会员");
            return false;
        }

        if (totalDispatchRate !== 100) {
            $.alert("投注会员分配比例总和不等于100");
            return false;
        }

        this.form.find(".follow_bet_members input").attr("disabled", "disabled");
        this.form.find("input[type=submit]").prop("disabled", true);
        this.form.find("#FollowBetName").val($.trim(this.form.find("#FollowBetName").val()));
        data = $.unparam(this.form.serialize());
        data.FollowBetTargetIds = data.FollowBetTargetIds.split(",");
        data.FollowBetMembers = arr;
        data.GameIds = [];
        this.GameIds.filter(":checked").each(function () {
            data.GameIds.push(this.value);
        });
        data.client = "fz-co-web/1.10.1";
        return data;
    };

    AddFollowBet.prototype.do_save_target_members = function () {
        var arrId = [], arrAccount = [];

        $.each(this.json.Data, function (index, item) {
            $.each(item, function (i, d) {
                if (d.Selected) {
                    arrId.push(d.MemberId);

                    arrAccount.push(d.Account + "<span class=\"red\">" + d.MemberStatus + "</span>");
                }
            })
        });

        this.FollowBetTargetIds.val(arrId.join(","));
        this.TargetMemberNames.html(arrAccount.join(", "));

        $.close(this.INDEX);
    };

    AddFollowBet.prototype.do_render_member = function () {
        var memberlevel = this.form[0].memberlevel.value,
            account = $.trim(this.form[0].account.value);
        var data = [];
        if (this.json.Data[memberlevel]) {
            data = JSON.parse(JSON.stringify(this.json.Data[memberlevel]));
        }

        var count = 0, max_count = 150;
        $.each(data, function (i, d) {
            count++;
            if (d.Account.indexOf(account) == -1 || count > max_count) {
                delete data[i];
                count --;
            } 
        })

        loadModule({
            html: $("#tpl_members_item").html(),
            json: { Data: data },
            bd: $("#tbody_all_members"),
            param: { MemberLevel: memberlevel, OverMaxCount: count >= max_count }
        });
    };

    return AddFollowBet;
});