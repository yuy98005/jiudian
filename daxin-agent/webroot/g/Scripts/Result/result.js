define(["jquery-calendar"], function () {
    
    function Result(d) {
        this.d = $(d);
    }

    Result.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_search(form);
            }
        });
        $(".datepicker", this.d).calendar().each(function () {
            this.value = this.value || G.util.now();
        });
    };

    Result.prototype.do_search = function () {
        G.util.setHash("#!result?" + this.form.serialize());
    };

    return Result;
});