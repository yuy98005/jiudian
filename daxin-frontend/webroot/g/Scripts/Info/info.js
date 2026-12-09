define([], function () {

    function Info(d) {
        this.d = $(d);
    }

    Info.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });
    };

    return Info;
});