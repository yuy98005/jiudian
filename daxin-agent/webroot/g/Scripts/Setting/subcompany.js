define([], function () {
    function SubCompany(d) {
        this.d = $(d);
        this.id = d.id;
        this.json = d.json;
    }

    SubCompany.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d).each(function () {
            $(this).validate({
                submitHandler: function (form) {
                    var fn = form.getAttribute("fn") || "do_save";
                    form.pageindex.value = 1;
                    _this[fn](form);
                }
            });
        });
        this.checkall = $(".check-all", this.d).click(function () {
            $(".check-item", _this.d).prop("checked", this.checked);
        });
        this.btn_confirm = $("#btn_confirm").click(function () {
            _this.do_save_subcompany(this);
        });

        this.page_companylist = $("#page_companylist").pagination({
            data: {
                recordCount: this.json.Data.RecordCount
            },
            done: function (pageindex, pagesize) {
                _this.get_pagedata(pageindex, pagesize);
            }
        });
    };


    //公司查询
    SubCompany.prototype.get_pagedata = function (pageindex, pagesize) {
        this.form[0].pageindex.value = pageindex;
        this.form[0].pagesize.value = pagesize;
        this.do_search();
    };


    //保存新增的公司
    SubCompany.prototype.do_save_subcompany = function (target) {
        $(target).prop('disabled', true);
        var _this = this, data, arr = [];
        var action = this.json.Param.type ? "/SettingOddsReduce/AddIndividualOddsCompany" : "/SettingOddsReduce/DeleteIndividualOddsCompany";
        data = $(".check-item:checked", this.d).map(function (item) {
            arr.push({
                MemberId: this.value,
                Account: this.name
            });
            return this.value;
        });
        data = $.makeArray(data);
        if (!data.length) {
            $.alert("未选择任何项!");
            $(target).prop('disabled', false);
        } else {
            var _save = function (safe_password) {
                G.post({
                    url: action,
                    data: { ids: data.join(","), InfoS: safe_password }, fn: _save,
                    success: function (x) {
                        if (x.Status == 7) {
                            Global.UseSafePassword = true;
                            G.util.usesafepassword(_save);
                        } else {
                            $.close(_this.INDEX);
                            $.alert("保存成功!");
                            doc.trigger("update_subcompany", [arr, _this.json.Param.type]);
                        }

                    },
                    complete: function () {
                        $(target).prop('disabled', false);
                    }
                });
            };
            if (Global.UseSafePassword) {
                G.util.usesafepassword(_save);
            } else {
                _save();
            }
        }
    };

    SubCompany.prototype.do_search = function (form) {
        var _this = this, action = this.json.Param.type ? "/SettingOddsReduce/GetNoIndividualOddsCompany" : "/SettingOddsReduce/GetIndividualOddsCompany";
        var data = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_subcomplay_list").html(),
            json: action,
            bd: $("#bd_companylist"),
            param: data,
            jsonSuccess: function (x) {

                _this.page_companylist.pagination({
                    data: {
                        pageIndex: x.Data.PageIndex,
                        recordCount: x.Data.RecordCount
                    }
                });

            }
        });
    };

    return SubCompany;
});