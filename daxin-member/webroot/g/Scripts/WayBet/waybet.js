define([], function () {

    //方式投列表頁
    function Waybet(d) {
        this.d = $(d);
        this.id = d.id;
        this.json = d.json;
        this.data = d.json.Data;
        this.param = d.json.Param;
        this.tpl_detail = $('#tpl_detail').html();
        this.is_all = false;
    }

    Waybet.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d).each(function () {
            $(this).validate({
                submitHandler: function (form) {
                    fn = form.getAttribute("fn") || "doSave";
                    _this[fn](form);
                }
            });
        });

        //全选 
        this.d.on("click", ".checkall", function () {
            $("#tbody tbody :checkbox").prop("checked", this.checked);
        });

        //启动 / 停止
        this.d.on("click", ".fn-status", function () {
            _this.doChangeStatus(this);
        });

        //删除
        this.d.on("click", ".fn-remove, fn-batch-remove", function () {
            _this.doRemoveItem(this);
        });

        //详情
        this.d.on("click", ".fn-view", function () {
            _this.doView(this.name);
        });

        this.d.on("click", "#game_list .item", function () {
            _this.get_waybet_list(this);
        });
    };

    Waybet.prototype.get_waybet_list = function (t) {
        var _this = this;
        if ($(t).hasClass("active")) { return; }
        $(t).addClass("active").siblings().removeClass("active");
        if (t.id) {
            if (t.id == Global.GameId) {
                G.util.reload();
            } else {
                this.d.removeClass("all_games");
                G.util.emit("route_to_waybet", t.id);
                this.is_all = false;
            }
        } else {
            loadModule({
                html: $("#tpl_list").html(),
                json: "/waybet/alllist",
                bd: $("#tbody"),
                jsonSuccess: function (x) {
                    _this.data = x.Data;
                }
            });
            this.d.addClass("all_games");
            this.is_all = true;
        }
    };

    //启动 / 停止
    Waybet.prototype.doChangeStatus = function (element) {
        var _this = this, status = element.name == 1 ? 0 : 1, t = $(element), id = "", data, elements, obj = {};

        var msg = status == 0 ? "已经产生的投注不撤销，是否确定停止？" :
            "<p style='text-indent:2em;'>方式投软件是作为用户的辅助工具，使用过程中<span class='red'>有一定的不可预估风险</span>，不能保证用户的注单是能够百分百成功下注，请您知悉！如出现方式投异常情况，并对此给您造成的损失<span class='red'>不予负责</span>。</p> <div class='tc mt10'>同意此协议，启用将立即开始投注，是否确定启用？</div>";

        var action = this.is_all ? "/WayBet/SwitchRunStatus" : "/WayBet/SuspendOrRun";

        if (t.attr("type") == "batch") {
            elements = $("#tbody tbody :checkbox").filter(":checked").get();
            var checkedItem = G.util.arraymap(elements, function (o) { return o.value; });
            if (checkedItem.length < 1) { $.alert("未选择任何项"); return false; }
            if (this.is_all) {
                $.each(elements, function (i, item) {
                    if (!obj[item.name]) {
                        obj[item.name] = [];
                    }
                    obj[item.name].push(item.value);
                });
                data = { Status: status, Data: JSON.stringify(obj) };
            } else {
                data = { Status: status, SettingIds: JSON.stringify(checkedItem) };
            }

        } else {
            if (this.is_all) {
                obj = {};
                var key = t.parents("tr").attr("gameid"), val = t.parents("tr").attr("id");
                obj[key] = [val];
                data = { Status: status, Data: JSON.stringify(obj) };
            } else {
                data = { Status: status, SettingIds: JSON.stringify([t.parents("tr").attr("id")]) };
            }
        }

        $.confirm(msg, function () {
            G.post({
                url: action,
                data: data,
                bussiness: function (msg) {

                    $.alert(msg.replace(/\\r\\n/g, "<br>"));
                },
                success: function () {
                    $.alert("操作成功");
                },
                complete: function () {
                    if (_this.is_all) {
                        _this.get_waybet_list({});
                    } else {
                        G.util.reload();
                    }
                }
            });
        });
    };

    //删除
    Waybet.prototype.doRemoveItem = function (element) {
        var t = $(element), id = "";

        if (t.attr("type") == "batch") {

            var checkedItem = G.util.arraymap($("#tbody tbody :checkbox").filter(":checked").get(), function (o) { return o.value; });
            if (checkedItem.length < 1) { $.alert("未选择任何项"); return false; }
            id = JSON.stringify(checkedItem);
        } else {
            id = JSON.stringify([t.parents("tr").attr("id")]);
        }


        $.confirm("删除方案后，在运行的方案将停止，是否确定删除？", function () {
            G.post({
                url: "/WayBet/Delete/",
                data: { SettingIds: id },
                success: function () {
                    G.util.reload();
                    $.alert("操作成功");
                }
            });
        });
    };

    //详情
    Waybet.prototype.doView = function (index) {
        var data = this.data.Settings[index];
        if (data.GameId) {
            $.dialog({
                title: data.SettingName,
                html: this.tpl_detail,
                json: "/waybet/detail",
                param: { GameId: data.GameId, Id: data.SettingId }
            });
        } else {
            $.dialog({
                title: data.SettingName,
                html: this.tpl_detail,
                jsondata: { Data: data.Details }
            });
        }
    };


    return Waybet;
});