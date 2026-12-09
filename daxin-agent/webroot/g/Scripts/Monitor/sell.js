define([], function () {

    function MonitorSell(d) {
        this.d = $(d);
        this.id = d.id;
    }

    MonitorSell.prototype.init = function () {
        var _this = this;

        //預設選擇第一個操作
        _this.d.find(".doSell").first().prop("checked", true);

        this.d.on("click", ".fn-close", function () {
            $.close(_this.INDEX);
        });

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.doSave(form);
            }
        });

        this.action = {
            monitor_sell: '/Monitor/ProxySellHoldMoney',
            monitor_company_sell: '/Monitor/CompanySellHoldMoney'
        };
        switch (this.id) {
            case 'monitor_sell':
                this.setMoney = 0;
                this.d.on('change', '[name=sellMoney]', function () {
                    _this.setMoney = this.value;
                });

                this.tpl_bd = $('#tbody', this.d);
                this.tpl_list = $('#tpl_sell_option').html();
                this.handicap = $('[name=HandicapId]', this.d);
                this.handicapId = this.handicap.val();
                this.d.on('change', '[name=HandicapId]', function () {
                    _this.handicapId = this.value;

                    var data = $.extend(_this.d[0].json.Param, {
                        handicapId: _this.handicapId,
                        setMoney: _this.setMoney
                    });
                    loadModule({
                        bd: _this.tpl_bd,
                        html: _this.tpl_list,
                        module: 'monitor',
                        json: 'sellbet',
                        param: data
                    });
                });
                break;

            case 'monitor_company_sell':
                this.sellMoney = $("#SellMoney");
                this.tbody = $('#tbody', this.d);
                this.tpl_list = $('#tpl_list', this.d).html();
                this.d.on('change', '[name=MemberId]', function () {
                    var row = $(this).closest('tr'),
                        memberId = this.value;
                    _this.getSellMember(row, memberId);
                });
                break;

            default:
                break;
        }
    };

    MonitorSell.prototype.getSellMember = function (row, memberId) {
        var _this = this;
        G.get({
            url: '/Monitor/GetSellMember/',
            data: {
                betNo: _this.d[0].json.Param.betNo,
                sellCompanyId: row.find('[name=SellCompanyId]').val(),
                sellSubCompanyId: row.find('[name=SellSubCompanyId]').val(),
                memberId: memberId
            },
            success: function (r) {
                if (!_this.d) return;
                var ind = row.index();
                _this.d[0].json.Data.SellCompanyData[ind].selectedMember = {
                    Id: memberId,
                    Handicap: r.Data.HandicapName,
                    WaterRate: r.Data.WaterRate,
                    Odds: r.Data.Odds
                };
                if (r.Data.SellMoney) {
                    _this.sellMoney.val(r.Data.SellMoney);
                }

                //Render畫面上的值
                row.find("td:eq(2)").html(r.Data.HandicapName);
                row.find("td:eq(3)").html(r.Data.WaterRate + '%');
                row.find("td:eq(4)").html(r.Data.Odds);
            }
        });
    };

    MonitorSell.prototype.doSave = function (form) {
        var _this = this;
        var data = this.beforeSend();
        form.btn_submit_sell.disabled = true;
        G.post({
            url: this.action[this.id],
            data: data,
            success: function () {
                $.close(_this.INDEX);
                doc.triggerHandler("loop");
                $.alert("补货请求已送出!");
            },
            business: function (msg) {
                $.alert(msg);
                if (this.data.sellMode === 0) {
                    // 仅总控内调
                    var row = _this.form.find('.doSell:checked').closest('tr');
                    _this.getSellMember(row, data.memberId);
                }
            },
            complete: function () {
                form.btn_submit_sell.disabled = false;
            }
        });
    };

    MonitorSell.prototype.beforeSend = function () {
        switch (this.id) {
            case 'monitor_sell':
                return $.unparam(this.form.serialize());
            case 'monitor_company_sell':
                var radio = $(".doSell:checked", this.d);
                var type = radio.val();
                var parent = radio.parents("tr");
                var obj = {
                    PeriodNo: $("#PeriodId").text(),
                    SellMoney: this.form[0].SellMoney.value
                };
                $("input", parent).each(function () {
                    obj[this.name] = this.value;
                });

                return obj;
            default:
                break;
        }
    };

    return MonitorSell;
});