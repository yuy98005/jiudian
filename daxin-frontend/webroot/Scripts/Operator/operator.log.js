define([], function () {

    function OperatorLog(d) {
        this.d = $(d);
        this.id = d.id;
        this.json = d.json;
    }

    OperatorLog.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function () {
                _this.form[0].pageindex.value = 1;
                _this.get_data();
            }
        });

        this.pager = $("#pager").pagination({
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

        this.d.on("click", ".fn-back", function () {
            // 来源列表的查询态随链接进入 Param：按 rtn_* 还原原页，无态则按原 history.back。
            var param = _this.json.Param || {};
            if (param.rtn_pageindex || param.rtn_pagesize || param.rtn_status || param.rtn_keyword) {
                G.util.setHash("#!operator?pageindex=" + (param.rtn_pageindex || "1")
                    + "&pagesize=" + (param.rtn_pagesize || "")
                    + "&status=" + (param.rtn_status || "")
                    + "&keyword=" + encodeURIComponent(param.rtn_keyword || ""));
            } else {
                history.back();
            }
        });
    };

    OperatorLog.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Operator/GetLoginLog/",
            param: data,
            bd: $("#tbody"),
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

    return OperatorLog;
});