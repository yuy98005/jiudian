define(["jquery-calendar"], function () {
    function Oddslog(d) {
        this.d = $(d);
        this.id = d.id;
        this.pagesize = null;
        this.subsompany_odds_column = {
            1: { CreatedTimeString: true, PeriodNo: true, HandicapBelong: true, OperatorAccount: true, HandicapName: true, BetNoName: true, BeforeValue: true, AfterValue: true, ChangeValue: true },
            2: { CreatedTimeString: true, PeriodNo: true, HandicapBelong: true, OperatorAccount: true, HandicapName: true,BetNoName: true, ChangeValue: true }
        }[Global.Level];
    }

    Oddslog.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.doSave();
            }
        });
        this.thead = $('#thead');
        this.container = $('#LogContainer');
        this.tpl_header = $('#tpl_header').html();
        this.tpl_list = $('#tpl_list').html();
        this.bd_periods = $('#PeriodId');
        this.bd_marketType = $('#MarketType');
        this.tpl_periods = $('#tpl_periods').html();
        this.tpl_marketType = $('#tpl_marketType').html();
        this.tpl_categoryType = $('#tpl_categoryType').html();
        this.pager = $('#pager').pagination({
            data: {
                pageCount: 0,
                recordCount: 0
            },
            done: function (pageindex, pagesize) {
                _this.pagesize = pagesize;
                _this.doSave({ pageindex: pageindex, pagesize: pagesize });
            }
        });
        this.periodId = $('#PeriodId');
        this.recordType = $("#RecordType").val();
        this.getPeriodURL = '/SystemLog/GetDataPeriods/';
        this.recordURLs = [
            '',
            '/SystemLog/GetOddsChangeData/',
            '/SystemLog/GetPauseChangeData/',
            '/SystemLog/GetAccountLog/',
            '/SystemLog/GetOpenChangeData/',
            '/SystemLog/GetResultChangeData/',
            '/SystemLog/GetSystemSettingData/',
            '/SystemLog/GetSellSettingData/',
            '/SystemLog/GetSellOperateData/',
            '/SystemLog/GetBonusSettingData/',
            '/systemLog/GetSubCompanyAdjustOddsData'
        ];
        this.marketTypeURLs = [
            '/SystemLog/GetPlayTypes/',
            '/SystemLog/GetCategoryPlayTypes/'
        ];
        this.display = [
            {},
            { CreatedTimeString: true, PeriodNo: true, HandicapBelong: true, OperatorAccount: true, BetNoName: true, PackageName: true, HandicapName: true, ChangeValue: true, BeforeValue: true, AfterValue: true },
            { CompanyName: true, CreatedTimeString: true, PeriodNo: true, OperatorAccount: true, CreatedAccount: true, BetNoName: true, BeforeValue: true, AfterValue: true },
            { CompanyName: true, CreatedTimeString: true, OperatorAccount: true, MemberAccount: true, MemberLevel: true, Description: true, BeforeValue: true, AfterValue: true },
            { CreatedTimeString: true, PeriodNo: true, OperatorAccount: true, BeforeValue: true, AfterValue: true },
            { CreatedTimeString: true, PeriodNo: true, OperatorAccount: true, OperatorName: true, BeforeValue: true, AfterValue: true },
            { CreatedTimeString: true, MemberAccount: true, OperatorAccount: true, SettingTypeId: true, Description: true, CategoryName: true, BeforeValue: true, AfterValue: true },
            { CreatedTimeString: true, OperatorAccount: true, MemberAccount: true, CreatedAccount: true, Description: true, BeforeValue: true, AfterValue: true },
            { CreatedTimeString: true, PeriodNo: true, OperatorAccount: true, OperateIp: true, OperateStatus: true, SellMember: true, SerialNo: true, CategoryName: true, BetNoName: true, BeforeValue: true, AfterValue: true },
            { CreatedTimeString: true, OperatorAccount: true, SettingTypeId: true, Description: true, CategoryName: true, BeforeValue: true, AfterValue: true, SubCompany: true },
            this.subsompany_odds_column
        ];

        //如果參數有秀Period的要用Date().toJSON(),否則用G.util.now()
        this.$date = this.display[this.recordType].PeriodId === true ? $('#Date', this.d).val(new Date().toJSON().substr(0, 10)) : $('#Date', this.d).val(G.util.now());
        // this.updatePeriodList();

        this.$date.calendar({
            done: function () {
                _this.updatePeriodList();
            }
        });
        this.d.on('change', '#RecordType', function () {
            _this.recordType = this.value;
            _this.changeRecordType();
        });
        this.sysSettingType = 1;
        this.d.on('change', '#PeriodId, #SysSettingTypeId, #MarketType', function () {
            if (this.id === 'SysSettingTypeId') {
                _this.sysSettingType = this.value;
            }
            _this.doSave();
        });
        doc.on('datechange.oddslog', function () {
            var tempDate = _this.$date.val().replace(/\-/g, '/'); //IE 8(含)以下版本，new Date(yyyy-mm-dd)必須轉成 new Date(yyyy/mm/dd)
            if (new Date(tempDate) <= new Date()) {
                _this.updatePeriodList();
            } else {
                _this.$date.val(G.util.now());
                $.alert("操作日期不能超过今天");
            }
        });
        this.getSettingTypes();
        this.getMarketType();
        this.getAdjustOddsSubCompany();
        this.changeRecordType();
    };

    Oddslog.prototype.getAdjustOddsSubCompany = function () {
        if ($("#SubCompanyId").length) {
            loadModule({
                html: $("#tpl_subcompanylist").html(),
                json: "/systemLog/GetAllowAdjustOddsSubcompany",
                bd: $("#SubCompanyId"),
                async: false
            });
        }
    };

    Oddslog.prototype.getSettingTypes = function () {
        loadModule({
            html: $("#tpl_SysSettingTypeId").html(),
            json: "/SystemLog/GetSystemSettingTypes",
            bd: $("#SysSettingTypeId"),
            async: false
        });
    };

    Oddslog.prototype.getMarketType = function () {
        loadModule({
            html: $("#tpl_marketType").html(),
            json: "/SystemLog/GetPlayTypes",
            bd: $("#MarketType"),
            async: false
        });
    };

    Oddslog.prototype.updatePeriodList = function () {
        var _this = this;
        loadModule({
            bd: this.bd_periods,
            html: this.tpl_periods,
            json: this.getPeriodURL,
            param: {
                Date: this.$date.val()
            },
            renderSuccess: function () {
                if (_this.form) {
                    _this.doSave();
                }
            }
        });
    };

    Oddslog.prototype.updateMarketTypeList = function () {
        var json = "";

        //操作类型: [外調日誌] recordType = 8 , 玩法 name = MarketCategoryType
        if (this.recordType == 8) {
            json = this.marketTypeURLs[1];
            $('#MarketType').attr('name', 'MarketCategoryType');
        } else {
            json = this.marketTypeURLs[0];
            $('#MarketType').attr('name', 'MarketType');
        }
        //MarketType初始值
        $('#MarketType').val(0);

        loadModule({
            html: this.recordType == 8 ? this.tpl_categoryType : this.tpl_marketType,
            json: json,
            bd: this.bd_marketType,
            async: false
        });
    };

    Oddslog.prototype.changeRecordType = function () {
        //如果參數有秀Period的要用Date().toJSON(),否則用G.util.now()
        this.$date = this.display[this.recordType].PeriodId === true ? $('#Date', this.d).val(new Date().toJSON().substr(0, 10)) : $('#Date', this.d).val(G.util.now());
        this.changeSearchOptions();
        this.updateMarketTypeList();
        this.updatePeriodList();
    };

    Oddslog.prototype.changeSearchOptions = function () {
        var isVisible = [
            ['Date', 'PeriodId', 'SysSettingTypeId', 'MarketType', 'SubCompanyId'],
            [1, 1, 0, 1, 0],
            [1, 1, 0, 1, 0],
            [1, 0, 0, 0, 0],
            [1, 1, 0, 0, 0],
            [1, 1, 0, 0, 0],
            [1, 0, 1, 0, 0],
            [1, 0, 0, 0, 0],
            [1, 1, 0, 1, 0],
            [1, 0, 0, 0, 0],
            [1, 1, 0, 1, 1]
        ][this.recordType];
        $(['#Date', '#PeriodId', '#SysSettingTypeId', '#MarketType', '#SubCompanyId']).each(function (i, x) {
            $(x).parent()[isVisible[i] ? 'show' : 'hide']();
        });
    };

    Oddslog.prototype.doSave = function (param) {
        var _this = this,
            data = $.unparam(this.form.serialize()),
            recordType = this.recordType,
            sysSettingType = this.sysSettingType;

        if (recordType === '6' && sysSettingType === '8') {
            // 为了补货设定移至系统设定内
            recordType = 7;
        }

        // 快速調賠移置操作類型
        if (recordType === '9') {
            recordType = 6;
            data.SystemSettingTypeId = 11;
        }

        data.pagesize = this.pagesize;
        data = $.extend(data, param);

        loadModule({
            html: this.tpl_header,
            json: this.recordURLs[recordType],
            param: data,
            bd: this.container,
            jsonSuccess: function (r) {
                _this.pager.pagination({
                    data: {
                        pageIndex: r.Data.PageIndex,
                        recordCount: r.Data.RecordCount,
                        pageCount: r.Data.PageCount
                    }
                });
                if (!_this.form) {
                    return {
                        isCanceled: true
                    };
                }
                r.Presenter = {
                    Display: _this.display[recordType],
                    URL: _this.recordURLs[recordType],
                    RecordType: recordType
                };
                if (_this.recordType === '2') {
                    r.Presenter.formatter = 'interpretePauseStatus';
                    _this.interpretePauseStatus(r);
                }

                return r;
            }
        });
    };

    Oddslog.prototype.interpretePauseStatus = function (res) {
        $.each(res.Data.Details, function (_, data) {
            data.AfterValue = data.AfterValue === 1 ? '停押' : '有效';
            data.BeforeValue = data.BeforeValue === 1 ? '停押' : '有效';
        });
        return res;
    };

    return Oddslog;
});