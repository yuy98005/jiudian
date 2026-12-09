define([], function () {

    function SubMembersLog(d) {
        this.d = $(d);
        this.json = d.json;
    }

    SubMembersLog.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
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

    SubMembersLog.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list2").html(),
            json: "/Operator/GetLoginLog/",
            param: data,
            bd: $("#tbody", this.d),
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


    return SubMembersLog;
});