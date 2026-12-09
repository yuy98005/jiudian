define([], function () {

    function BetDetail(d) {
        this.d = $(d);
        this.json = d.json;
        this.param = d.json.Param;
    }

    BetDetail.prototype.init = function () {
        var _this = this;
        this.pagination_betlist = $("#pagination_betlist").pagination({
            data: {
                recordCount: this.json.Data.Condition.RecordCount,
                pageSize: this.json.Data.Condition.PageSize,
                pageIndex: this.json.Data.Condition.PageIndex,
                pageCount: this.json.Data.Condition.PageCount
            },
            done: function (pageindex, pagesize) {
                _this.get_pagedata({ pageIndex: pageindex, pageSize: pagesize });
            }
        });
    };

    BetDetail.prototype.get_pagedata = function (data) {
        var _this = this, data = $.extend(this.param, data);
        delete data["pagesize"]; //移除原來param帶入的pagesize
        loadModule({
            html: $("#tpl_betdetail").html(),
            json: "/Monitor/GetBetList",
            bd: $("#bd_betdetail"),
            param: data,
            jsonSuccess: function (r) {
                _this.pagination_betlist.pagination({
                    data: {
                        pageIndex: r.Data.Condition.PageIndex,
                        pageSize: r.Data.Condition.PageSize,
                        recordCount: r.Data.Condition.RecordCount,
                        pageCount: r.Data.Condition.PageCount
                    }
                });
            }
        });
    };

    return BetDetail;
});