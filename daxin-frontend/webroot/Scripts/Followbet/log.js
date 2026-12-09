define(["jquery-calendar"], function () {

    function FollowLog(d) {
        this.d = $(d);
        this.json = d.json;
    }

    FollowLog.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function () {
                _this.form[0].pageindex.value = 1;
                _this.get_data();
            }
        });

        this.LogDate = $("#LogDate").calendar().val(this.json.Data.LogDate);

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
    };

    FollowLog.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: "/FollowBet/GetFollowBetLog",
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

    return FollowLog;
});