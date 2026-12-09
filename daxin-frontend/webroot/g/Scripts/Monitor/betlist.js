define([], function () {
    function BetList(d) {
        this.d = $(d);
        this.json = d.json;
        this.timespan = 3;
    }

    BetList.prototype.init = function () {
        var _this = this;
        this.bd = $('#betlist_tbody');
        this.tpl_list = $('#tpl_betlist_list').html();
        this.$CountDown = $('.second', this.d);
        this.form = $('form', this.d);
        this.item = $(".item", this.d).click(function () {
            if (this.value == 0) {
                _this.item.prop("checked", this.checked);
            }
        });

        this.page_betlist = $("#page_betlist").pagination({
            data: {
                recordCount: this.json.Data.Condition.RecordCount,
                pageCount: this.json.Data.Condition.PageCount
            },
            done: G.util.debounce(function (pageindex, pagesize) {
                _this.form[0].pageindex.value = pageindex;
                _this.form[0].pagesize.value = pagesize;
                _this.loop(0);
            })
        });

        this.d.on('click', '.fn-refresh', function () {
            _this.loop();
        });
        this.d.on('change', '.sel_timespan', function () {
            _this.timespan = this.value * 1;
            _this.loop();
        });
        this.d.on('keydown', '[name=betMoney]', function (e) {
            return G.util.key_digit(e);
        });
        this.loop();
    };

    BetList.prototype.loop = function (timeLeft) {
        if (!timeLeft || timeLeft === 0) {
            this.doRefresh();
        }
        if (this.timer_loop) {
            clearTimeout(this.timer_loop);
        }
        var _this = this,
            _timeLeft = timeLeft || this.timespan;
        this.$CountDown.html(_timeLeft);
        this.timer_loop = setTimeout(function () {
            _timeLeft--;
            _this.loop(_timeLeft);
        }, 1000);
    };

    BetList.prototype.doRefresh = function () {
        var _this = this;
        var data = $.unparam(this.form.serialize());
        data.GameIds = $.map(this.item.filter(":checked"), function (a) { return a.value; }).join().replace(/^0,/, "")
        if (!/^\d+$/.test(data.betMoney)) {
            data.betMoney = '';
        }
        data.IsRefresh = 1;
        loadModule({
            html: this.tpl_list,
            json: '/Monitor/GetRealBetList',
            param: data,
            bd: this.bd,
            jsonSuccess: function (x) {
                _this.form[0].pageindex.value = x.Data.Condition.PageIndex;
                _this.page_betlist.pagination({
                    data: {
                        pageIndex: x.Data.Condition.PageIndex,
                        recordCount: x.Data.Condition.RecordCount,
                        pageCount: x.Data.Condition.PageCount
                    }
                });
            }
        });
    };

    BetList.prototype.destroy = function () {
        if (this.timer_loop) {
            clearTimeout(this.timer_loop);
        }
    };

    return BetList;
});