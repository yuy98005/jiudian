define([], function () {
    function OddsReduce(d) {
        this.d = $(d);
        this.id = d.id;
        this.json = d.json;
    }

    OddsReduce.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d).each(function () {
            $(this).validate({
                submitHandler: function (form) {
                    var fn = form.getAttribute("fn") || "do_save";
                    _this[fn](form);
                }
            });
        });
        this.d.on("click", ".fn-add", function () {
            _this.get_subcompany(1);
        });
        this.d.on("click", ".fn-remove", function () {
            _this.get_subcompany(0);
        });

        this.d.on("click", ".fn-copy", function () {
            _this.do_copy(this);
        });

        this.d.on('click', '#fn-check-allgame', function () {
            var status = $(this).prop('checked');
            $('[name="SyncGameIds"]').prop('checked', status);
        });

        this.SubCompanyId = $("[name=SubCompanyId]", this.d).on("change", function () {
            loadModule({
                html: $("#tpl_content").html(),
                json: "/SettingOddsReduce/GetSettingOddsReduce",
                param: { SubCompanyId: this.value },
                bd: $("#tbody"),
                jsonSuccess: function (x) {
                    return G.format.oddsreduce(x);
                }
            });
        });

        doc.bind("update_subcompany." + this.id, function (e, data, type) {
            _this.update_subcompany(data, type);
        });
    };

    //更新公司
    OddsReduce.prototype.update_subcompany = function (data, type) {
        var _this = this, arr;
        if (this.SubCompanyId.length) {
            if (type === 1) { //新增
                this.json.Data.SubCompanys = this.json.Data.SubCompanys.concat(data);

            } else {
                $.each(data, function (i, item) {
                    $.each(_this.json.Data.SubCompanys, function (j, _item) {
                        if (_item.MemberId == item.MemberId) {
                            _this.json.Data.SubCompanys.splice(j, 1);
                            return false;
                        }
                    });
                });
            }

            loadModule({
                html: $("#tpl_subcompanylist").html(),
                jsondata: { Data: this.json.Data },
                bd: this.SubCompanyId
            });
        }
    };


    //打开新增或移除弹出框
    OddsReduce.prototype.get_subcompany = function (type) {
        var title = type ? "新增独立控赔公司" : "移除独立控赔公司";
        var action = type ? "/SettingOddsReduce/GetNoIndividualOddsCompany" : "/SettingOddsReduce/GetIndividualOddsCompany";
        $.dialog({
            title: title,
            width: "750px",
            html: $("#tpl_subcompany").html(),
            json: action,
            param: { type: type }
        });
    };

    OddsReduce.prototype.do_save = function (form) {
        var data = {
            Main: [],
            Details: [],
            SubCompanyId: form.SubCompanyId == undefined ? 0 : form.SubCompanyId.value,
            IsRelativeDrop: form.IsRelativeDrop.checked ? 1 : 0,
            RelativeDropMultiple: form.RelativeDropMultiple.value
        };

        $("[data-marketcategoryid]", this.d).each(function () {
            var obj = {};
            $("input", this).each(function () {
                obj[this.name] = this.value;
            });
            data.Main.push(obj);
        });

        $("[data-typeid]", this.d).each(function () {
            var obj = {};
            $("input", this).each(function () {
                obj[this.name] = this.value;
            });
            data.Details.push(obj);
        });

        var syncGameIds = (function () {
            var syncData = [];
            $.each($('input[name="SyncGameIds"]:checked'), function (i, item) {
                syncData.push(item.value);
            });
            return syncData;
        }());

        $.extend(data, { SyncGameIds: syncGameIds });

        function _save(safe_password) {
            form.btn_submit.disabled = true;
            G.post({
                url: "/SettingOddsReduce/UpdateSettingOddsReduce",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("修改成功!");
                    }
                },
                complete: function () {
                    form.btn_submit.disabled = false;
                }
            });
        }
        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    OddsReduce.prototype.do_copy = function (t) {
        var _this = this;
        var arr = t.name.split(",");
        var obj = {};
        $(t).parents("tr").find(":text").each(function () {
            obj[this.name] = this.value;
        });
        $("[data-typeid]", this.d).removeClass("changed");
        $.each(arr, function (i, item) {
            $("[data-typeid=" + item + "]", _this.d).addClass("changed").each(function () {
                $(":text", this).each(function () {
                    this.value = obj[this.name];
                });
            });
        });

    };

    return OddsReduce;
});