define(["jquery-calendar"], function () {
    
    function Result(d) {
        this.d = $(d);
    }

    Result.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        $(".datepicker", this.d).calendar({
            done: function () {
                _this.do_search();
            }
        }).each(function () {
            this.value = this.value || G.util.now();
        });

        this.form.validate({
            submitHandler: function (form) {
                _this.do_search(form);
            }
        });        
        _this.do_search(this.form);
    };

    /// 檢查輸入的日期是否是一個正確的日期格式:
    /// 支援 yyyy-M-d、yyyy-MM-dd、yyyy/M/d、yyyy/MM/dd 四種輸入格式。
    Result.prototype.check_date = function (strInputDate){
        if (strInputDate == "") { return false; } 
        strInputDate = strInputDate.replace(/-/g, "/");
        var d = new Date(strInputDate);
        if (isNaN(d)) { return false; }
        var arr = strInputDate.split("/");
        return ((parseInt(arr[0], 10) == d.getFullYear()) && (parseInt(arr[1], 10) == (d.getMonth() + 1)) && (parseInt(arr[2], 10) == d.getDate()));
    }

    Result.prototype.do_search = function () {
        if (this.check_date($("input[name='date']").val()) == false) {
            $.alert("请输入正确时间格式");
            return;
        }
        //G.util.setHash("#!result?" + this.form.serialize());        
        loadModule({
            html: $("#tpl_list").html(),
            json: "/App/GetDrawResults",
            param: this.form.serialize(),
            bd: $("#tbody")
        });
    };

    return Result;
});