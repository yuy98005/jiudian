define([], function () {

    function OperatorGroupEdit(d) {
        this.d = $(d);
        this.json = d.json;
        this.groupid = this.json.Data.GroupId;
    }

    OperatorGroupEdit.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d).each(function (i, item) {
            $(this).validate({
                submitHandler: function (form) {
                    _this.do_save(form);
                }
            });
        });

        this.d.on("click", ".fn-check-all", function () {
            var type = $(this).attr('type');
            $(":checkbox", $("#bd_permission_" + type)).prop("checked", (this.name == 1));
        });

        this.d.on("click", ".fn-back", function () {
            // 来源列表的查询态随链接进入 Param：按 rtn_* 还原原页，无态则按原 history.back。
            var param = _this.json.Param || {};
            if (param.rtn_pageindex || param.rtn_pagesize || param.rtn_keyword) {
                G.util.setHash("#!operator_group?pageindex=" + (param.rtn_pageindex || "1")
                    + "&pagesize=" + (param.rtn_pagesize || "")
                    + "&keyword=" + encodeURIComponent(param.rtn_keyword || ""));
            } else {
                history.back();
            }
        });

        // 切換遊戲重新拿權限
        doc.bind("pageready", function (e, url) {
            _this.getPermission();
        });
        this.getPermission();
    };


    OperatorGroupEdit.prototype.getPermission = function () {
        var _this = this;
        G.post({
            url: "/Operator/GetPrivilegeList",
            data: { groupid: this.groupid },
            success: function (x) {
                x = _this.format(x);

                loadModule({
                    html: $("#tpl_list").html(),
                    param: { Data: x.Data.Common, Type: 'common' },
                    bd: $("#bd_permission_common")
                 
                });
            }
        });
    };

    OperatorGroupEdit.prototype.format = function (x) {
        var privileges = x.Data.Privileges;
        var objCommon = {}, key;
        var gameid = $("#lottery_list .item[domain].active").attr("gameid");
        $.each(privileges, function (i, item) {
           
            //七星彩種名稱調整
            if (gameid >= 2500 && gameid < 2600) {
                Object.keys(item).forEach(function (key) {
                    if (typeof (item[key]) == 'string') {
                        // 總控
                        if (Global.Level == 0) {
                            item[key] = item[key].replace('即时注单', '总控盘');
                            item[key] = item[key].replace('盈亏统计', '总虚盘');
                            item[key] = item[key].replace('注单数据', '总货明细');
                            item[key] = item[key].replace('操盘记录', '日志');
                         
                        }
                        // 公司
                        if (Global.Level == 1) {
                            item[key] = item[key].replace('即时注单', '实盘');
                            item[key] = item[key].replace('盈亏统计', '虚盘');
                            item[key] = item[key].replace('注单数据', '总货明细');
                            item[key] = item[key].replace('包牌即时注单', '包牌实盘');
                            item[key] = item[key].replace('操盘记录', '日志');
                           
                          
                        }
                        // 中間商
                        if (Global.Level > 1) {
                            item[key] = item[key].replace('即时注单', '拦货盘');
                            item[key] = item[key].replace('操盘记录', '日志');
                            item[key] = item[key].replace('注单数据', '总货明细');
                        }
                    }
                });
                // 方舟七部分功能不顯示
                if (Global.Level == 0) {
                    if (item.Name == "总控盘(快速调赔)") {
                        return;
                    }
                }
                if (Global.Level == 1) {
                    if (item.CategoryName == "跟投") {
                        return;
                    }
                    if (item.Name == "实盘(快速调赔)" || item.Name == "大项分类帐" ) {
                        return;
                    }
                }
                // 中間商不顯示
                if (Global.Level >= 2) {
                    if (item.CategoryName == "盈亏统计" || item.CategoryName == "调赔记录" ) {
                        return;
                    }
                }

            }

            key = item.CategoryName;
            if (!objCommon[key]) {
                objCommon[key] = {
                    name: item.CategoryName,
                    list: [item]
                };
            } else {
                objCommon[key].list.push(item);
            }
          
            
        });

        delete x.Data.Privileges;
        x.Data.Common = objCommon;

        $.each(x.Data.Common, function (i, item) {
            item.list.sort(function (a, b) {
                return a.ShowOrder - b.ShowOrder;
            });
        });

        return x;
    };

    OperatorGroupEdit.prototype.do_save = function (form) {
        var _this = this;
        var data = $.unparam($(form).serialize());
        data.Remark = form.Remark.value;
        var url = data.GroupId ? "/Operator/UpdateOperatorGroup" : "/Operator/CreateOperatorGroup";
        var privilegeId = [];
        $.each(form.PrivilegeId, function () {
            if (this.checked) {
                privilegeId.push(this.value);
            }
        });

        data.PrivilegeId = privilegeId;

        var _save = function (safe_password) {
            G.post({
                url: url,
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("保存成功", function (index) {
                            $.close(index);
                            if (!data.GroupId) {
                                history.back();
                            }
                        });
                    }
                }
            });
        };
        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    return OperatorGroupEdit;
});
