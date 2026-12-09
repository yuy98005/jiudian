define([], function () {
    function MonitorChangeOdds(d) {
        this.d = $(d);
    }

    MonitorChangeOdds.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.doSave(form);
            }
        });
    };

    MonitorChangeOdds.prototype.doSave = function (form) {
        var _this = this,
            arr = this.form.serializeArray(),
            obj = {};
        $.each(arr, function (i, x) {
            obj[x.name] = x.value;
        });
        form.btn_submit_changeodds.disabled = true;
        var data = {
            oddsDelta: G.util.round(obj.afterOdds - obj.beforeOdds, 4),
            betNos: JSON.stringify([obj.betno]),
            subCompanyId: obj.subCompanyId
        };
        G.post({
            url: "/Monitor/UpdateOdds",
            data: data,
            success: function () {
                doc.triggerHandler("loop");
                doc.triggerHandler("close_dialog_odds");
            },
            complete: function () {
                form.btn_submit_changeodds.disabled = false;
            }
        });
    };

    return MonitorChangeOdds;
});