(function ($) {
    function DateInput(opts) {
        if (typeof (opts) != "object") opts = {};
        $.extend(this, DateInput.DEFAULT_OPTS, opts);
        this.build();
        this.input = null;
        $(document).click($.proxy(this.hideIfClickOutside, this));
    }
    DateInput.DEFAULT_OPTS = {
        month_names: ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
        short_month_names: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"],
        short_day_names: ["日", "一", "二", "三", "四", "五", "六"],
        start_of_week: 1
    };
    DateInput.prototype = {
        build: function () {
            var monthNav = $('<p class="month_nav">' + '<span class="button prev" title="[Page-Up]">&#171;</span>' + ' <span class="month_name"></span> ' + '<span class="button next" title="[Page-Down]">&#187;</span>' + '</p>');
            this.monthNameSpan = $(".month_name", monthNav);
            $(".prev", monthNav).click(this.bindToObj(function () {
                this.moveMonthBy(- 1);
            }));
            $(".next", monthNav).click(this.bindToObj(function () {
                this.moveMonthBy(1);
            }));
            var yearNav = $('<p class="year_nav">' + '<span class="button prev" title="[Ctrl+Page-Up]">&#171;</span>' + ' <span class="year_name"></span> ' + '<span class="button next" title="[Ctrl+Page-Down]">&#187;</span>' + '</p>');
            this.yearNameSpan = $(".year_name", yearNav);
            $(".prev", yearNav).click(this.bindToObj(function () {
                this.moveMonthBy(- 12);
            }));
            $(".next", yearNav).click(this.bindToObj(function () {
                this.moveMonthBy(12);
            }));
            var nav = $('<div class="nav"></div>').append(monthNav, yearNav);
            var str_time = '<select id="calendar_hour">' + this.generateOption(24) + '</select>时 ';
            str_time += '<select id="calendar_minute">' + this.generateOption(60) + '</select>分 ';
            str_time += '<select id="calendar_second">' + this.generateOption(60) + '</select>秒 ';
            str_time += '<input type="button" id="btn_calendar_confirm" value="确定" />';
            var tableShell = "<table><thead><tr>";
            $(this.adjustDays(this.short_day_names)).each(function () {
                tableShell += "<th>" + this + "</th>";
            });
            tableShell += "</tr></thead><tbody></tbody><tfoot style='display:none'><tr><td colspan='7'>" + str_time + "</td></tr></tfoot></table>";
            this.dateSelector = this.rootLayers = $('<div class="date_selector"></div>').append(nav, tableShell);
            this.tbody = $("tbody", this.dateSelector);
            this.tfoot = $("tfoot", this.dateSelector).click(function () { return false; });
            this.calendar_hour = $("#calendar_hour", this.dateSelector);
            this.calendar_minute = $("#calendar_minute", this.dateSelector);
            this.calendar_second = $("#calendar_second", this.dateSelector);
            this.btn_calendar_confirm = $("#btn_calendar_confirm", this.dateSelector).click($.proxy(function () {
                this.changeInput(this.selectedDateString);
            }, this));
        },
        generateOption: function (max) {
            var i, str_html = '';
            for (i = 0; i < max; i++) {
                str_html += '<option value="' + i + '">' + (i < 10 ? '0' + i : i) + '</option>';
            }
            return str_html;
        },
        selectMonth: function (date, is_open) {
            var newMonth = new Date(date.getFullYear(), date.getMonth(), 1);
            if (!this.currentMonth || !(this.currentMonth.getFullYear() == newMonth.getFullYear() && this.currentMonth.getMonth() == newMonth.getMonth())) {
                this.currentMonth = newMonth;
                var rangeStart = this.rangeStart(date),
                    rangeEnd = this.rangeEnd(date);
                var numDays = this.daysBetween(rangeStart, rangeEnd);
                var dayCells = "";
                for (var i = 0; i <= numDays; i++) {
                    var currentDay = new Date(rangeStart.getFullYear(), rangeStart.getMonth(), rangeStart.getDate() + i, 12, 0);
                    if (this.isFirstDayOfWeek(currentDay)) dayCells += "<tr>";
                    if (currentDay.getMonth() == date.getMonth()) {
                        dayCells += '<td class="selectable_day" date="' + this.dateToString(currentDay) + '">' + currentDay.getDate() + '</td>';
                    } else {
                        dayCells += '<td class="unselected_month" date="' + this.dateToString(currentDay) + '">' + currentDay.getDate() + '</td>';
                    }
                    if (this.isLastDayOfWeek(currentDay)) dayCells += "</tr>";
                }
                this.tbody.empty().append(dayCells);
                this.monthNameSpan.empty().append(this.monthName(date));
                this.yearNameSpan.empty().append(this.currentMonth.getFullYear());
                $(".selectable_day", this.tbody).click(this.bindToObj(function (event) {
                    this.changeInput($(event.target).attr("date"));
                }));
                $("td[date=" + this.dateToString(new Date()) + "]", this.tbody).addClass("today");
                $("td.selectable_day", this.tbody).mouseover(function () {
                    $(this).addClass("hover");
                });
                $("td.selectable_day", this.tbody).mouseout(function () {
                    $(this).removeClass("hover");
                });
            }
            $('.selected', this.tbody).removeClass("selected");
            $('td[date=' + this.selectedDateString + ']', this.tbody).addClass("selected");
            if (is_open) {
                this.calendar_hour.val(date.getHours());
                this.calendar_minute.val(date.getMinutes());
                this.calendar_second.val(date.getSeconds());
            }
        },
        selectDate: function (date, is_open) {
            if (typeof (date) == "undefined") {
                date = this.stringToDate(this.input.val());
            }
            if (!date) date = new Date();
            this.selectedDate = date;
            this.selectedDateString = this.dateToString(this.selectedDate);
            this.selectMonth(this.selectedDate, is_open);
        },
        changeInput: function (dateString) {
            var str_time = '';
            if (this.input.time) {
                str_time = ' ' + this.calendar_hour.find("option:selected").text();
                str_time += ':' + this.calendar_minute.find("option:selected").text();
                str_time += ':' + this.calendar_second.find("option:selected").text();
            }
            this.input.val(dateString + str_time).change();
            this.hide();
            if ($.isFunction(this.input.done)) {
                this.input.done(dateString + str_time);
            }
        },
        show: function () {
            this.tfoot.toggle(this.input.time ? true : false);
            this.rootLayers.css("display", "block");
            this.setPosition();
        },
        hide: function () {
            this.rootLayers.css("display", "none");
        },
        hideIfClickOutside: function (event) {
            if (this.input && event.target != this.input[0] && !this.insideSelector(event)) {
                this.hide();
            }
        },
        insideSelector: function (event) {
            var offset = this.dateSelector.position();
            offset.right = offset.left + this.dateSelector.outerWidth();
            offset.bottom = offset.top + this.dateSelector.outerHeight();
            return event.pageY < offset.bottom && event.pageY > offset.top && event.pageX < offset.right && event.pageX > offset.left;
        },
        keydownHandler: function (event) {
            switch (event.keyCode) {
                case 9:
                case 27:
                    this.hide();
                    break;
                case 13:
                    this.changeInput(this.selectedDateString);
                    break;
                case 33:
                    this.moveDateMonthBy(event.ctrlKey ? -12 : -1);
                    break;
                case 34:
                    this.moveDateMonthBy(event.ctrlKey ? 12 : 1);
                    break;
                case 38:
                    this.moveDateBy(- 7);
                    break;
                case 40:
                    this.moveDateBy(7);
                    break;
                case 37:
                    this.moveDateBy(- 1);
                    break;
                case 39:
                    this.moveDateBy(1);
                    break;
                default:
                    return;
            }
            event.preventDefault();
        },
        stringToDate: function (string) {
            var matches = string.match(/^(\d{4})-(\d{1,2})-(\d{1,2})(\s+(\d{1,2}):(\d{1,2}):(\d{1,2})$)?$/);
            if (matches) {
                return new Date(matches[1], this.shortMonthNum(matches[2] * 1), matches[3] * 1, matches[5] || 0, matches[6] || 0, matches[7] || 0);
            } else {
                return null;
            }
        },
        dateToString: function (date) {
            var month = this.short_month_names[date.getMonth()];
            month = month < 10 ? '0' + month : month;
            var day = date.getDate();
            day = day < 10 ? '0' + day : day;
            if (this.input.time) {
                var hour = date.getHours();
                hour = hour < 10 ? '0' + hour : hour;
                var minute = date.getMinutes();
                minute = minute < 10 ? '0' + minute : minute;
                var second = date.getSeconds();
                second = second < 10 ? '0' + second : second;
            }
            return date.getFullYear() + "-" + month + "-" + day;
        },
        setPosition: function () {
            var offset = this.input.offset();
            this.rootLayers.css({
                top: offset.top + this.input.outerHeight(),
                left: offset.left
            });
        },
        moveDateBy: function (amount) {
            var newDate = new Date(this.selectedDate.getFullYear(), this.selectedDate.getMonth(), this.selectedDate.getDate() + amount);
            this.selectDate(newDate);
        },
        moveDateMonthBy: function (amount) {
            var newDate = new Date(this.selectedDate.getFullYear(), this.selectedDate.getMonth() + amount, this.selectedDate.getDate());
            if (newDate.getMonth() == this.selectedDate.getMonth() + amount + 1) {
                newDate.setDate(0);
            }
            this.selectDate(newDate);
        },
        moveMonthBy: function (amount) {
            var newMonth = new Date(this.currentMonth.getFullYear(), this.currentMonth.getMonth() + amount, this.currentMonth.getDate());
            this.selectMonth(newMonth);
        },
        monthName: function (date) {
            return this.month_names[date.getMonth()];
        },
        bindToObj: function (fn) {
            var self = this;
            return function () {
                return fn.apply(self, arguments);
            };
        },
        bindMethodsToObj: function () {
            for (var i = 0; i < arguments.length; i++) {
                this[arguments[i]] = this.bindToObj(this[arguments[i]]);
            }
        },
        indexFor: function (array, value) {
            for (var i = 0; i < array.length; i++) {
                if (value == array[i]) { return i; }
            }
        },
        monthNum: function (month_name) {
            return this.indexFor(this.month_names, month_name);
        },
        shortMonthNum: function (month_name) {
            return this.indexFor(this.short_month_names, month_name);
        },
        shortDayNum: function (day_name) {
            return this.indexFor(this.short_day_names, day_name);
        },
        daysBetween: function (start, end) {
            start = Date.UTC(start.getFullYear(), start.getMonth(), start.getDate());
            end = Date.UTC(end.getFullYear(), end.getMonth(), end.getDate());
            return (end - start) / 86400000;
        },
        changeDayTo: function (dayOfWeek, date, direction) {
            var difference = direction * (Math.abs(date.getDay() - dayOfWeek - (direction * 7)) % 7);
            return new Date(date.getFullYear(), date.getMonth(), date.getDate() + difference);
        },
        rangeStart: function (date) {
            return this.changeDayTo(this.start_of_week, new Date(date.getFullYear(), date.getMonth()), -1);
        },
        rangeEnd: function (date) {
            return this.changeDayTo((this.start_of_week - 1) % 7, new Date(date.getFullYear(), date.getMonth() + 1, 0), 1);
        },
        isFirstDayOfWeek: function (date) {
            return date.getDay() == this.start_of_week;
        },
        isLastDayOfWeek: function (date) {
            return date.getDay() == (this.start_of_week - 1) % 7;
        },
        adjustDays: function (days) {
            var newDays = [];
            for (var i = 0; i < days.length; i++) {
                newDays[i] = days[(i + this.start_of_week) % 7];
            }
            return newDays;
        }
    };

    var date_input = new DateInput();

    $.fn.calendar = function (opts) {
        return this.each(function () {
            var $element = $(this);
            $.extend($element, opts);
            $element.bind("click", function () {
                date_input.input = $element;
                date_input.selectDate(undefined, true);
                date_input.rootLayers.appendTo(document.body);
                date_input.show();
            }).keydown(function (e) {
                date_input.keydownHandler.apply(date_input, [e]);
            });
        });
    };
    return DateInput;
})(jQuery);
