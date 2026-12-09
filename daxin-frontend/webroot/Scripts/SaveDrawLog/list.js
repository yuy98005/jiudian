define(["jquery-calendar"], function () {

    function Log(d) {
        this.d = $(d);
    }

    Log.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function () {
                _this.get_data();
            }
        });

        this.datepicker = $(".datepicker", this.d).calendar().val(G.util.now());

        this.get_data();
    };

    Log.prototype.get_data = function () {
        loadModule({
            html: $("#tpl_list").html(),
            json: "/Member/GetSaveDrawLog",
            param: { Data: JSON.stringify($.unparam(this.form.serialize())) },
            bd: $("#tbody")
        });
    };

    return Log;
});