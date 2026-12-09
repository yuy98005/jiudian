define([], function () {
    function TiaoPeiList(d) {
        this.d = $(d);
        this.id = d.id;
    }

    TiaoPeiList.prototype.init = function () {
        var _this = this;

        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.doSave(form);
            }
        });

        this.tpl_deleteAll = $('#tpl_tiaopei-deleteAll').html();

        this.d.on('change', '.fn-doRefresh', function () {
            $(this).attr("val", this.value);
            _this.doRefresh();
        });

        this.d.on('change', '#game_list', function () {
            location.href = location.origin + SESSIONID + "/Monitor/QuickOddsSwitchGame?GameId=" + this.value + "&Path=!monitor.tiaopei%3Fpopup%3D1%26showNotice%3D0%26subcompanyid%3D" + $("#subCompanyId").attr("val");
        });

        this.d.on('click', '.delta ', function (e) {
            e.stopPropagation();
            var item = $(this).parent().find('.delta-dropdown'),
                isHide = $(item).hasClass('hide');
            $('.delta-dropdown').addClass('hide');

            if (isHide) {
                $(this).parent().find('.delta-dropdown').toggleClass('hide');
            }

        });

        this.d.on('click', '.delta-dropdown div', function () {
            var value = $(this).attr('value');
            $(this).parent().parent().find('.delta').val(value);
        });

        $('html').on('click', function () {
            $('.delta-dropdown').addClass('hide');
        });

        this.d.on('click', '.fn-reload', function () {
            _this.doRefresh();
        });

        this.d.on('click', '.fn-quick-select', function (t) {
            $(this).toggleClass('quick-selected');
            var selectedFlag = $(this).hasClass('quick-selected'),
                type = $(this).attr('type'),
                betItem = $(this).attr('value');
            if (selectedFlag) {
                $('.' + type + ' .betItem-' + betItem).addClass('selected');
            } else {
                $('.' + type + ' .betItem-' + betItem).removeClass('selected');
            }
        });

        this.d.on('click', '.fn-item-select', function () {
            $(this).toggleClass('selected');
        });

        this.d.on('click', '.fn-doubleitem-select', function () {
            var DoubleTypeId = $(this).attr('doubletypeid');
            selectedFlag = $(this).hasClass('selected');
            $('td[doubletypeid="' + DoubleTypeId + '"]').removeClass('selected');
            if (!selectedFlag) {
                $(this).addClass('selected');
            }
        });

        this.d.on('click', '.fn-odds', function () {
            _this.updateOddsByItems(this);
        });

        this.d.on('click', '.fn-doubleodds', function () {
            _this.updateDoubleOdds(this);
        });

        this.d.on('click', '.fn-multiodds', function () {
            _this.updateMultiOdds(this);
        });

        this.d.on('click', '.fn-reset', function () {
            $("input[type='checkbox']").prop("checked", false);
            $('.item.selected').removeClass('selected');
            $('.quick-selected').removeClass('quick-selected');
            $('.delta').val('0.0000');
        });

        this.d.on('click', '.fn-delete', function () {
            _this.doClearQuickOdds();
        });

    };

    TiaoPeiList.prototype.doRefresh = function () {
        var href = '#!monitor.tiaopei?popup=1';
        href += '&subcompanyid=' + $('#subCompanyId').val();
        G.util.setHash(href);
    };

    TiaoPeiList.prototype.updateOddsByItems = function (t) {
        var betgroup = $(t).attr('betgroup'),
            type = $(t).attr('_type'),
            name = $(t).attr('name');

        var items = $('.' + type + ' .selected.betItem-' + betgroup),
            oddsDelta = $.trim($('.' + type + ' .odds-delta-' + betgroup).val()),
            subCompanyId = $('#subCompanyId').val();

        if (!/^\d+(\.\d+)?$/.test(oddsDelta)) {
            $.alert('请输入大于0的数');
            return false;
        }

        if (oddsDelta == 0) {
            $.alert('请选择赔率');
            return false;
        }

        if (items.length < 1) {
            $.alert('请选择投注项');
            return false;
        }

        oddsDelta = name == 1 ? oddsDelta : oddsDelta * -1;

        var betNo_arr = [], betNos = '', MultiDataDetail, MultiData = [], DoubleData = [];
        $.each(items, function () {
            betNo_arr.push($(this).attr('betNo'));
        });
        betNos = JSON.stringify(betNo_arr);

        if (betNo_arr.length) {
            MultiDataDetail = { DiffOdds: oddsDelta, BetNos: betNo_arr };
            MultiData.push(MultiDataDetail);
        }

        if (t.disabled) {
            return;
        }
        t.disabled = true;

        G.post({
            url: '/Monitor/UpdateMultiOdds/',
            data: {
                Data: JSON.stringify({
                    subCompanyId: subCompanyId,
                    MultiData: MultiData,
                    DoubleData: DoubleData
                })
            },
            success: function (x) {
                var opener = window.opener;
                if (opener != null) { //若父視窗存在，則按下父視窗刷新按鈕
                    opener.doc.triggerHandler("loop");
                }

                if ($('#changeOddsMessage').is(':animated')) {
                    $('#changeOddsMessage').stop(true, true);
                }
                $('#changeOddsMessage').show(300).delay(800).fadeOut(300);
            },
            complete: function (x) {
                t.disabled = false;
            }
        });
    };

    TiaoPeiList.prototype.updateDoubleOdds = function (t) {
        var betgroup = $(t).attr('betgroup'),
            type = $(t).attr('_type'),
            name = $(t).attr('name');
        var items = $('.' + type + ' .selected.double-betItem-' + betgroup),
            oddsDelta = $.trim($('.' + type + ' .double-odds-delta-' + betgroup).val()),
            subCompanyId = $('#subCompanyId').val();

        if (!/^\d+(\.\d+)?$/.test(oddsDelta)) {
            $.alert('请输入大于0的数');
            return false;
        }

        if (oddsDelta == 0) {
            $.alert('请选择赔率');
            return false;
        }

        if (items.length < 1) {
            $.alert('请选择投注项');
            return false;
        }

        oddsDelta = name == 1 ? oddsDelta : oddsDelta * -1;

        var DoubleTypeId = $(items).attr('doubletypeid');

        var IsForward = $('.double-betItem-' + DoubleTypeId + '.selected').attr('doubletype') == 1 ? true : false,
            IsReverse = $('.double-betItem-' + DoubleTypeId + '.selected').attr('doubletype') == 0 ? true : false;
        if (t.disabled) {
            return;
        }
        t.disabled = true;
        G.post({
            url: '/Monitor/UpdateMultiOdds/',
            data: {
                Data: JSON.stringify({
                    subCompanyId: subCompanyId,
                    MultiData: [],
                    DoubleData: [{
                        DoubleTypeId: DoubleTypeId,
                        DiffOdds: oddsDelta,
                        IsForward: IsForward,
                        IsReverse: IsReverse
                    }]
                })
            },
            success: function (x) {
                var opener = window.opener;
                if ($('#changeOddsMessage').is(':animated')) {
                    $('#changeOddsMessage').stop(true, true);
                }
                $('#changeOddsMessage').show(300).delay(800).fadeOut(300);
                if (opener != null) { //若父視窗存在，則按下父視窗刷新按鈕
                    opener.doc.triggerHandler("loop");
                }
            },
            complete: function (x) {
                t.disabled = false;
            }
        });
    };

    TiaoPeiList.prototype.updateMultiOdds = function (t) {
        var subCompanyId = $('#subCompanyId').val(),
            type = $(t).attr('_type'),
            name = $(t).attr('name'),
            multiOddsDeltas = $('.' + type + ' .single-delta'),
            doubleOddsDeltas = $('.' + type + ' .double-delta'),
            MultiData = [],
            DoubleData = [],
            position = $(t).attr('position'),
            IsBreak = false;


        var breakFlag = false;
        $.each(multiOddsDeltas, function () {
            var oddsDelta = (position == "top" || position == "down") ? $.trim($(this).val()) : $.trim($('.' + type + ' .fullodds-delta').val()),
                betgroup = $(this).attr('betgroup');

            if (!/^\d+(\.\d+)?$/.test(oddsDelta)) {
                $.alert('请输入大于0的数');
                IsBreak = true;
                return false;
            }

            if (oddsDelta != 0) {
                var items = $('.' + type + ' .selected.betItem-' + betgroup);

                oddsDelta = name == 1 ? oddsDelta : oddsDelta * -1;
                var betNo_arr = [],
                    MultiDataDetail = [];

                $.each(items, function () {
                    betNo_arr.push($(this).attr('betNo'));
                });
                if (betNo_arr.length) {
                    MultiDataDetail = { DiffOdds: oddsDelta, BetNos: betNo_arr };
                    MultiData.push(MultiDataDetail);
                }
            }
        });

        $.each(doubleOddsDeltas, function () {
            var oddsDelta = (position == "top" || position == "down") ? $.trim($(this).val()) : $.trim($('.' + type + ' .fullodds-delta').val()),
                betgroup = $(this).attr('betgroup');

            if (!/^\d+(\.\d+)?$/.test(oddsDelta)) {
                $.alert('请输入大于0的数');
                IsBreak = true;
                return false;
            }

            if (oddsDelta != 0) {
                var items = $('.' + type + ' .selected.double-betItem-' + betgroup);
                //if (items.length < 1) {
                //    $.alert('请选择投注项');
                //    breakFlag = true
                //    return false;
                //}

                oddsDelta = name == 1 ? oddsDelta : oddsDelta * -1;
                var doubleDataDetail = [],
                    DoubleTypeId = $(items).attr('doubletypeid');
                var IsForward = $('.double-betItem-' + DoubleTypeId + '.selected').attr('doubletype') == 1 ? true : false,
                    IsReverse = $('.double-betItem-' + DoubleTypeId + '.selected').attr('doubletype') == 0 ? true : false;

                doubleDataDetail = { DoubleTypeId: betgroup, IsForward: IsForward, IsReverse: IsReverse, DiffOdds: oddsDelta };
                DoubleData.push(doubleDataDetail);
            }
        });

        if (t.disabled || IsBreak) {
            return;
        }
        t.disabled = true;
        G.post({
            url: '/Monitor/UpdateMultiOdds/',
            data: {
                Data: JSON.stringify({
                    subCompanyId: subCompanyId,
                    MultiData: MultiData,
                    DoubleData: DoubleData
                })
            },
            success: function (x) {
                var opener = window.opener;
                if ($('#changeOddsMessage').is(':animated')) {
                    $('#changeOddsMessage').stop(true, true);
                }
                $('#changeOddsMessage').show(300).delay(800).fadeOut(300);
                if (opener != null) { //若父視窗存在，則按下父視窗刷新按鈕
                    opener.doc.triggerHandler("loop");
                }
            },
            complete: function (x) {
                t.disabled = false;
            }
        });
    };

    TiaoPeiList.prototype.doSave = function () {
        var OpenSelectedBetNo = [],
            DrawSelectedBetNo = [],
            OpenPartOdds = {},
            DrawPartOdds = {};

        $.each($('.openDrop .single-item.selected'), function () {
            OpenSelectedBetNo.push($(this).attr('betno'));
        });

        $.each($('.drawDrop .single-item.selected'), function () {
            DrawSelectedBetNo.push($(this).attr('betno'));
        });

        $.each($('.openDrop .single-delta'), function () {
            var key = $(this).attr('betgroup'),
                value = $.trim($(this).val()) || 0;
            OpenPartOdds[key] = value;
        });
        OpenPartOdds = OpenPartOdds;

        $.each($('.drawDrop .single-delta'), function () {
            var key = $(this).attr('betgroup'),
                value = $.trim($(this).val()) || 0;
            DrawPartOdds[key] = value;
        });
        DrawPartOdds = DrawPartOdds;

        var data = {
            MemberId: subCompanyId = $('#subCompanyId').val(),
            OpenSelectedBetNo: OpenSelectedBetNo,
            DrawSelectedBetNo: DrawSelectedBetNo,
            OpenPartOdds: OpenPartOdds,
            DrawPartOdds: DrawPartOdds,
            IsOpenDrop: $("#IsOpenDrop").prop("checked") ? 1 : 0,
            IsDrawDrop: $("#IsDrawDrop").prop("checked") ? 1 : 0,

            IsBigSmallForward: $("#IsBigSmallForward").hasClass('selected') ? 1 : 0,
            IsBigSmallReverse: $("#IsBigSmallReverse").hasClass('selected') ? 1 : 0,
            BigSmallDiffOdds: $.trim($("#IsBigSmallOdds").val()) || 0,

            IsOddEvenForward: $("#IsOddEvenForward").hasClass('selected') ? 1 : 0,
            IsOddEvenReverse: $("#IsOddEvenReverse").hasClass('selected') ? 1 : 0,
            OddEvenDiffOdds: $.trim($("#IsOddEvenOdds").val()) || 0,

            IsDragonTigerForward: $("#IsDragonTigerForward").hasClass('selected') ? 1 : 0,
            IsDragonTigerReverse: $("#IsDragonTigerReverse").hasClass('selected') ? 1 : 0,
            DragonTigerDiffOdds: $.trim($("#IsDragonTigerOdds").val()) || 0,

            IsTailBigSmallForward: $("#IsTailBigSmallForward").hasClass('selected') ? 1 : 0,
            IsTailBigSmallReverse: $("#IsTailBigSmallReverse").hasClass('selected') ? 1 : 0,
            TailBigSmallDiffOdds: $.trim($("#IsTailBigSmallOdds").val()) || 0,

            IsSumOddEvenForward: $("#IsSumOddEvenForward").hasClass('selected') ? 1 : 0,
            IsSumOddEvenReverse: $("#IsSumOddEvenReverse").hasClass('selected') ? 1 : 0,
            SumOddEvenDiffOdds: $.trim($("#IsSumOddEvenOdds").val()) || 0,

            OpenAllDiffOdds: $.trim($("#OpenOdds").val()) || 0,
            DrawAllDiffOdds: $.trim($("#DrawOdds").val()) || 0
        };

        G.post({
            url: '/Monitor/UpdateQuickOdds/',
            data: {
                Data: JSON.stringify(data)
            },
            success: function (x) {
                $.alert('保存成功');
            }
        });
    };

    TiaoPeiList.prototype.doClearQuickOdds = function () {

        G.post({
            url: '/Monitor/ClearQuickOdds/',
            data: {
                subCompanyIds: $("#subCompanyId").val()
            },
            success: function (x) {
                $.alert('删除成功');
                G.util.reload();
            }
        });
    };

    return TiaoPeiList;


    function TiaoPeiDeleteAll(d) {
        this.d = $(d);
        this.id = d.id;
    }

    TiaoPeiDeleteAll.prototype.init = function () {
        var _this = this;
        initialize.call(this);

        this.d.on('click', '.fn-tiaopei-deleteAll', function () {
            _this.tiaopeiDeleteAll();
        });

        this.lotteries = $('.taiopeiLotteryItems');

        this.selectAllLotteries = $('.fn-lotteryItems-selectAll');

        this.d.on('click', '.fn-lotteryItems-selectAll', function () {
            _this.lotteries.prop('checked', $(this).prop('checked'));
        });

        this.lotteries.on('click', function () {
            _this.selectAllLotteries.prop('checked', _this.lotteries.filter(':checked').length === _this.lotteries.length);
        });

    };

    TiaoPeiDeleteAll.prototype.doSave = function () {
        var _this = this;
        var items = $('.taiopeiLotteryItems:checked');
        if (items.length < 1) {
            $.alert('请选择游戏');
            return false;
        }
        var subCompanyId = $('input[name="subCompanyId"]').val(),
            lotteryIds = [];
        $.each(items, function (i, item) {
            lotteryIds.push($(this).val());
        });


        G.post({
            url: '/Monitor/ClearQuickOdds/',
            data: {
                lotteryIds: lotteryIds,
                subCompanyId: subCompanyId
            },
            success: function (x) {
                alert('保存成功');
                $.close(_this.INDEX);
                G.util.reload();
            }
        });
    };
});