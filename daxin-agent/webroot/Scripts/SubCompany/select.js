define([], function () {

    function SelectSubCompany(d) {
        this.d = $(d);
        this.json = d.json;
    }

    SelectSubCompany.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function () {
                _this.form[0].pageindex.value = 1;
                _this.get_data();
            }
        });

        this.d.on("click", ".fn-select", function () {
            _this.add_subcompany(this);
        });

        this.pager = $("#pager2").pagination({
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

    SelectSubCompany.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list2").html(),
            json: "/SubCompany/GetNoSettingSubCompanies",
            param: data,
            bd: $("#tbody2"),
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

    SelectSubCompany.prototype.add_subcompany = function (t) {
        $.dialog({
            title: "新增一级代理设置",
            html: $("#tpl_add_subcompany").html(),
            param: $.unparam(t.getAttribute("param"))
        });
        $.close(this.INDEX);
    };

    return SelectSubCompany;
});