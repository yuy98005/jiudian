define([], function () {
    function HandicapTime(d) {
        this.d = $(d);
        this.audiotype = G.util.getCookie("audiotype") || 0;
        this.remindtime = G.util.getCookie("remindtime") || 10;
        try {
            this.audio = window.Audio ? new Audio() : null;
        } catch (err) {
            this.audio = null; //user瀏覽器不支援音效
        }
        if (this.audio == null) {
            $(".bd-sound").html(""); //清除音效相關功能
        }
        this.timer = null;
        this.timer_loop = null;
        this.timer_loopNotice = null;
        this.timespan = 5;
        this.timespanNotice = 30;
        this.CloseTime = 0;
        this.DrawTime = 0;
        this.data = d.json.Data;
        this.periodId = this.data.PeriodId;
        this.drawPeriodId = this.data.DrawPeriodId;
    }

    HandicapTime.prototype.init = function () {
        var _this = this;
        this.second = $(".second");
        this.$CloseTime = $(".CloseTime");
        this.$DrawTime = $(".DrawTime");
        this.$PeriodId = $("#PeriodId");
        this.$today_profit = $("#today_profit");
        this.d.on("click", function (e) {
            e.stopPropagation();
        });
        
        this.$remindtime = $("#remindtime").on("change", function () {
            _this.remindtime = this.value;
        }).val(this.remindtime);

        this.d.on("click", ".fn-history-result", function () {
            _this.displayRecentHistoryResultFunc(this);
        });

        if (G.IsOpenHistoryResult) {
            $(".fn-history-result", this.d).click();
        }

        this.d.on("click", ".fn-opensound", function () {
            _this.doAudioSetting(this);
        });

        this.sound = $("#sound");

        this.sound.on("click", ".fn-close", function () {
            _this.close();
        });
        this.sound.on("click", ".ico-audio", function () {
            _this.playAudio(this.getAttribute("value"));
        });
        this.sound.on("click", ".fn-update", function () {
            G.util.setCookie("audiotype", _this.audiotype);
            G.util.setCookie("remindtime", _this.remindtime);
            _this.close();
        });

        this.$audio = $("input:radio", this.sound).each(function () {
            if (this.value == _this.audiotype) {
                this.checked = true;
            }
            $(this).on("change", function () {
                _this.audiotype = this.value;
            });
        });
        this.d.on("click", ".fn-refresh-bet", function () {
            _this.loop(0);
        });

       doc.on("updateOpenTime.handicaptime", function (e, data) {
            _this.getPeriodInfo(data);
        });
        this.getPeriodInfo(this.data);

        doc.on("loop.handicaptime", function () {
            _this.loop(0);
        });

        doc.on('stopPolling.handicaptime', function () {
            _this.stop_polling = true;
            clearTimeout(_this.timer);
            clearTimeout(_this.timer_loop);
            clearTimeout(_this.timer_loopNotice);
        });

        this.loop();
        //this.loopNotice();
    };

    HandicapTime.prototype.displayRecentHistoryResultFunc = function (t) {
        var _this = this;
        $(t).toggleClass("open");
        G.IsOpenHistoryResult = $(t).hasClass("open");
        if (_this.index_history_result) {
            $.close(_this.index_history_result);
            _this.index_history_result = 0;
        } else {
            _this.index_history_result = layer.open({
                type: 1,
                title: $(".game-name", this.d).html() + " - 近期开奖",
                area: ["490px"],
                offset: "r",
                closeBtn: 1,
                shade: false,
                content: '<div id="dialog_historyresult">' + $("#bd_historyresult").html() + '</div>',
                cancel: function () {
                    $(".fn-history-result").removeClass("open");
                    _this.index_history_result = 0;
                    G.IsOpenHistoryResult = false;
                },
                success: function (bd) {
                    $(bd).on("click", ".fn-changeType", function () {
                        var index = $(this).data('index');
                        G.historyResultIndex = index;
                        $(this).addClass("active").siblings().removeClass("active");
                        $("tbody", bd).addClass("hide").eq($(this).index()).removeClass("hide");
                    });
                }
            });
        }
    };

    HandicapTime.prototype.loop = function (time) {
        if (this.stop_polling) { return; }
        var _this = this, t = time != undefined ? time : this.timespan;
        if (this.timer_loop) {
            clearTimeout(this.timer_loop);
        }
        _this.second.html(t);
        if (t == 0) {
            doc.triggerHandler("refresh");
            t = this.timespan;
            this.loop(t);
        } else {
            this.timer_loop = setTimeout(function () {
                t--;
                _this.loop(t);
            }, 1000);
        }
    };

    HandicapTime.prototype.loopNotice = function (time) {
        if (this.stop_polling) { return; }
        var _this = this, t = time != undefined ? time : this.timespanNotice;
        if (this.timer_loopNotice) {
            clearTimeout(this.timer_loopNotice);
        }
        if (t == 0) {
            doc.triggerHandler("getLatestNotice");
            t = this.timespanNotice;
            this.loopNotice(t);
        } else {
            this.timer_loopNotice = setTimeout(function () {
                t--;
                _this.loopNotice(t);
            }, 1000);
        }
    };

    HandicapTime.prototype.doAudioSetting = function (t) {
        var offset = $(t).offset();
        this.sound.removeClass("hide");
    };

    HandicapTime.prototype.getPeriodInfo = function (data) {       
        var _this = this;
        this.drawPeriodId = data.DrawPeriodId;
        this.CloseTime = parseInt(data.ActualCloseTime);
        this.DrawTime = parseInt(data.CloseTime);
        this.$PeriodId.html(data.PeriodId);
        this.$today_profit.html(G.util.format_mathround(data.TodayProfit));
        this.periodId = data.PeriodId;
        this.PeriodStatus = 3;
        if (this.CloseTime > 0) {
            this.PeriodStatus = 2;
        } else if (this.DrawTime > 0) {
            this.PeriodStatus = 1;
        }

        this.updateTimes();
        if (this.stop_polling) { return; }
        if (this.timer) { clearInterval(this.timer); }
        this.timer = setInterval(function () {
            _this.updateTimes();
        }, 1000);
    };

    HandicapTime.prototype.updateTimes = function () {
        var _this = this;
        if (this.CloseTime > 0) { this.CloseTime--; }
        if (this.DrawTime > 0) { this.DrawTime--; }
        switch (this.PeriodStatus) {
            case 1:
                // 等待開盤
                if (this.DrawTime <= 0) {
                    this.PeriodStatus = 2;
                    this.$DrawTime.html(G.util.formatSecond(0, 2));
                    break;
                }
                this.$CloseTime.html(this.CloseTime < 0 ? "已封盘" : G.util.formatSecond(0, 2));
                this.$DrawTime.html(G.util.formatSecond(this.DrawTime, this.DrawTime >= 3600 ? 1 : 2));
                break;
            case 2:
                // 開盤中
                if (this.CloseTime <= 0 && this.DrawTime > 0) {
                    this.$CloseTime.html(G.util.formatSecond(0, 2));
                    doc.triggerHandler("updatestatus");
                    this.PeriodStatus = 3;
                    break;
                }
                if (this.CloseTime > 0) {
                    this.$CloseTime.html(G.util.formatSecond(this.CloseTime, 2));
                }
                this.$DrawTime.html(G.util.formatSecond(this.DrawTime, 2));
                if (this.CloseTime == this.remindtime) {
                    this.playAudio(this.audiotype);
                }
                break;
            case 3:
                // 關盤
                if (this.CloseTime >= 0) {
                    this.$CloseTime.html(G.util.formatSecond(0, 2));
                } else {
                    this.$CloseTime.html("已封盘");
                }
                this.$DrawTime.html(G.util.formatSecond(this.DrawTime, this.DrawTime >= 3600 ? 1 : 2));
                if (this.DrawTime < 0) {
                    this.$DrawTime.html(G.util.formatSecond(0, 2));
                    this.PeriodStatus = 1;
                }
                break;
            default:
                break;
        }
    };

    HandicapTime.prototype.playAudio = function (index) {
        if (this.audio && index != 0) {
            this.audio.pause();
            this.audio.src = "/Images/Default/alert_audio_" + index + ".mp3";
            this.audio.play();
        }
    };

    HandicapTime.prototype.close = function () {
        this.sound.addClass("hide");
    };

    HandicapTime.prototype.destroy = function () {
        if (this.timer) {
            clearTimeout(this.timer);
        }
        if (this.timer_loop) {
            clearTimeout(this.timer_loop);
        }
     
    };

    return HandicapTime;
});