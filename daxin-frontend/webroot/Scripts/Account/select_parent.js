define([], function () {
    function SelectParent(d) {
        this.d = $(d);
        this.json = d.json;
    }

    SelectParent.prototype.init = function () {
        var _this = this;
        this.ifr_main = $("#ifr_main");
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_search(form);
            }
        });
        $(this.form[0].MemberLevel).change(function () {
            _this.do_search();
        });
        this.paging = $(".paging", this.d).pagination({
            data: {
                pageIndex: this.json.Data.PageIndex,
                recordCount: this.json.Data.RecordCount,
                pageSize: this.json.Param.pagesize
            },
            done: function (pageindex, pagesize) {
                _this.get_pagedata(pageindex, pagesize);
            }
        });
        this.d.on("click", ".fn-addsub", function () {
            _this.setRouter(this);
            return false;
        });
    };

    SelectParent.prototype.get_pagedata = function (pageindex, pagesize) {
        var _this = this;
        this.form[0].pagesize.value = pagesize || this.form[0].pagesize.value;
        var data = $.unparam(this.form.serialize());
        data.pageindex = pageindex;
        data.create_level = this.json.Param.create_level;
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Member/GetLowerMember",
            bd: $("#tbody"),
            param: data,
            jsonSuccess: function (x) {
                _this.paging.pagination({
                    data: {
                        pageIndex: x.Data.PageIndex,
                        recordCount: x.Data.RecordCount
                    }
                });
            }
        });
    };

    SelectParent.prototype.do_search = function (form) {
        this.get_pagedata(1);
    };

    SelectParent.prototype.setRouter = function (t) {
        if (this.ifr_main.attr("src")) {
            G.util.setHash("");
            this.hash = t.name;
            if (t.name) {
                G.util.emit("change_hash", "#!" + t.name);
            }
        }
    };
    return SelectParent;
});