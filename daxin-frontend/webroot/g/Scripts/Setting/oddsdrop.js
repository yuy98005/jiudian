define([], function () {
    function OddsDrop(d) {
        this.d = $(d);
        this.json = d.json;
    }

    OddsDrop.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        this.d.on("click", ".fn-add", function () {
            _this.get_subcompany(1);
        });

        this.d.on("click", ".fn-remove", function () {
            _this.get_subcompany(0);
        });


        this.SubCompanyId = $("[name=SubCompanyId]", this.d).on("change", function () {
            loadModule({
                html: $("#tpl_content").html(),
                json: "/SettingOddsReduce/GetSettingOddsAutoReduce",
                param: { SubCompanyId: this.value },
                bd: $("#tbody")
            });
        });

        doc.bind("update_subcompany." + this.id, function (e, data, type) {
            _this.update_subcompany(data, type);
        });
    };

    //更新公司
    OddsDrop.prototype.update_subcompany = function (data, type) {
        var _this = this, arr;
        if (this.json.Data.SubCompanyId.length) {
            if (type == 1) { //新增
                this.json.Data.SubCompanys = this.json.Data.SubCompanys.concat(data);

            } else {
                $.each(data, function (i, item) {
                    $.each(_this.json.Data.SubCompanys, function (j, _item) {
                        if (_item.MemberId === item.SubCompanyId) {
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
    OddsDrop.prototype.get_subcompany = function (type) {
        var title = type ? "新增独立控赔公司" : "移除独立控赔公司";
        var action = type ? "/SettingOddsReduce/GetNoIndividualOddsCompany" : "/SettingOddsReduce/GetIndividualOddsCompany";
        $.dialog({
            title: title,
            width: "700px",
            html: $("#tpl_subcompany").html(),
            json: action,
            param: { type: type }
        });
    };

    OddsDrop.prototype.do_save = function (form) {
        var data = {
            TypeDatas: [],
            SubCompanyId: this.SubCompanyId.val()
        };

        $("[data-typedata]", this.d).each(function () {
            var typeid = $(this).data("typedata");
            var relativeDropMultiple = form["RelativeDropMultiple" + typeid];
            var arr = [];
            var obj = {
                TypeId: typeid,
                StatusRate: {
                    SettingStatus: $("[name=SettingStatus" + typeid + "]:checked", this.d).val(),
                    RelativeDropMultiple: relativeDropMultiple != undefined ? relativeDropMultiple.value : "0"
                },
                Details: []
            }, item = {};

            $(".item", this).each(function () {
                item = {};
                $("input", this).each(function () {
                    item[this.name] = this.value;
                });
                obj.Details.push(item);
            });

            data.TypeDatas.push(obj);
        });

        function _save(safe_password) {
            form.btn_submit.disabled = true;
            G.post({
                url: "/SettingOddsReduce/UpdateSettingOddsAutoReduce",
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

    return OddsDrop;
});