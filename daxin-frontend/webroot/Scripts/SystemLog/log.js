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
                _this.get_data();
            }
        });

        this.datepicker = $(".datepicker", this.d).calendar({
            done: function (x) {
			}
        }).val(G.util.now());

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

    Log.prototype.get_data = function () {
        var _this = this, data = $.unparam(this.form.serialize());
        loadModule({
            html: $("#tpl_list").html(),
            json: this.action[this.id],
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

    return Log;
});