define([], function () {

    function OperatorCompanyData(d) {
        this.d = $(d);
        this.json = d.json;
    }

    OperatorCompanyData.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function () {
                _this.form[0].pageindex.value = 1;
                _this.get_data();
            }
        });

        this.d.on("click", "#fn-companyid_submit", function () {
            _this.update_data();
        });

        this.pager = $("#pager", this.d).pagination({
            data: {
                pageCount: this.json.Data.PageCount,
                recordCount: this.json.Data.RecordCount
            },
            done: function (pageindex, pagesize) {
                _this.form[0].pageindex.value = pageindex;
                _this.form[0].pagesize.value = pagesize;
                _this.get_data();
            }
        });


    };

    OperatorCompanyData.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        var tpl_list = $("#tpl_list_companydata").html(),
            bd = $("#tbody", _this.d);
        loadModule({
            html: tpl_list,
            json: "/Operator/GetOperatorCompanyData/",
            param: data,
            bd: bd,
            jsonSuccess: function (x) {
                _this.pager.pagination({
                    data: {
                        pageIndex: x.Data.PageIndex,
                        pageCount: x.Data.PageCount,
                        recordCount: x.Data.RecordCount
                    }
                });
            }
        });
    };

    OperatorCompanyData.prototype.update_data = function () {
        var _this = this;
        var data = {};
        data.MemberId = $("[name='MemberId']").val();
        data.SelectedCompanyId = $.makeArray($(".companyids:checked", _this.d).map(function () { return this.value }));
        data.UnSelectedCompanyId = $.makeArray($(".companyids:not(:checked)", _this.d).map(function () { return this.value }));

        function _save(safe_password) {
            G.post({
                url: "/Operator/UpdateOperatorCompanyMapping/",
                data: { Data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else if (x.Status == 1) {
                        G.util.reload();
                        $.alert("保存成功");
                    }
                }
            });
        }

        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    return OperatorCompanyData;
});