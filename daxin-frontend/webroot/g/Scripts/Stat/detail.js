define([], function () {
    function SellDetail(d) {
        this.d = $(d);
        this.data = d.json.Data;
    }

    SellDetail.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.doSave(form);
            }
        });
        this.tbody = $("#tbody");
        this.tpl_list = $("#tpl_list").html();
        this.tpl_edit_sell = $('#tpl_edit_sell').html();
        this.form = $('form', this.d);
        this.MarketCategoryIds = $('#MarketCategoryIds', this.form);
        this.PeriodId = $('#PeriodId', this.form);
        this.marketTypeId = $('#MarketTypeId', this.form).val();
        this.form.on('change', '#MarketCategoryIds, #PeriodId', function () {
            loadModule({
                bd: _this.tbody,
                html: _this.tpl_list,
                json: '/Stat/SellDetailInitial',
                param: {
                    marketTypeIds: _this.marketTypeId,
                    marketCategoryIds: _this.MarketCategoryIds.val() || '',
                    periodNo: _this.PeriodId.val(),
                    refresh: 1
                }
            });
        });
        this.d.on('click', '.fn-cancel', function () {
            _this.do_restore_cancel(this);
        });
        this.d.on('click', '.fn-edit', function () {
            _this.do_edit(this);
        });
    };

    SellDetail.prototype.do_restore_cancel = function (t) {
        var is_cancel = t.getAttribute("value") == "0" ? false : true;
        var action = is_cancel ? "/Stat/RestoreCompanyOuterBet" : "/Stat/CancelCompanyOuterBet";
        G.post({
            url: action,
            data: { BetId: t.name, PeriodNo: this.data.Datas[$(t).data().index].PeriodNo },
            success: function () {
                $.alert("操作成功!");
                G.util.reload();
            }
        });
    };

    SellDetail.prototype.do_edit = function (t) {
        $.dialog({
            html: $("#tpl_edit_sell").html(),
            param: this.data.Datas[$(t).data().index]
        });
    };

    // edit_outgoing_sell
    SellDetail.prototype.doSave = function (form) {
        var _this = this;
        var data = $(form).serialize();
        form.btnSubmit.prop("disabled", true);
        G.post({
            url: '/Stat/ReSetOutgoingData/',
            data: data,
            success: function (r) {
                if (r.Status === 1) {
                    $.close(_this.INDEX);
                    G.util.reload();
                    $.alert("修改成功!");
                }
            },
            complete: function () {
                form.btnSubmit.prop("disabled", false);
            },
            business: function (data) {
                $.alert(data);
                G.util.reload();
            }
        });
    };

    return SellDetail;
});