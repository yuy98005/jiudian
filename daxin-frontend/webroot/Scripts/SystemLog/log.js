define(["jquery-calendar"], function () {

    function Log(d) {
        this.d = $(d);
        this.id = d.id;
        this.json = d.json;
        this.action = {
            "notice": "/SystemLog/GetNoticeLogs",
            "memberlogin": "/Member/GetLoginLog",
            "membermanage": "/Member/GetManageLog"
        };
    }

    Log.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function () {
                _this.form[0].pageindex.value = 1;
                _this.get_data(true);
            }
        });

        this.datepicker = $(".datepicker", this.d).calendar({
            done: function (x) {
			}
        }).val(G.util.now());

        if (this.id === "notice") {
            // The initial list is unfiltered; the calendar is a draft until search succeeds.
            this.appliedDate = (this.json.Param || {}).Date || "";
            this.scope = $("<span class='ml10'></span>").insertAfter(this.form.find(":submit"));
            this.scope.text("当前范围：" + (this.appliedDate || "全部日期"));
        }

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
            G.util.setHash("");
            G.util.emit('change_hash', 'account');
        });
    };

    Log.prototype.get_data = function (search) {
        var _this = this, data = $.unparam(this.form.serialize());
        if (this.id === "notice") {
            if (!search) data.Date = this.appliedDate;
            if (!data.Date) delete data.Date;
        }
        loadModule({
            html: $("#tpl_list").html(),
            json: this.action[this.id],
            param: data,
            bd: $("#tbody"),
            jsonSuccess: function (x) {
                if (_this.id === "notice") {
                    _this.appliedDate = data.Date || "";
                    _this.scope.text("当前范围：" + (_this.appliedDate || "全部日期"));
                }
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

    return Log;
});