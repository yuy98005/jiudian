define([], function () {
    function FollowBet(d) {
        this.d = $(d);
        this.id = d.id;
        this.timespan = 30;
        this.isRefreshing = false;
    }

    FollowBet.prototype.init = function () {
        var _this = this;
        this.tbody = $("#tbody");
        this.tpl_list = $("#tpl_list").html();
        this.second = $("#second");
        this.d.on("click", ".fn-refresh", function () {
            if (_this.isRefreshing) { return false; }
            _this.loop(0);
        });
        this.d.on('click', '.fn-delete', function () {
            if (_this.isRefreshing) { return false; }
            var $this = $(this),
                id = $this.parent().attr('id'),
                hint = $this.data('status') === 1 ? '此跟投项已启用，确定要删除吗？' : '确定删除此跟投项？';
            $.confirm(hint, function () {
                clearTimeout(_this.timer_loop);
                $this.prop('disabled', true).addClass('gray');
                _this.isDeleting = true;
                G.post({
                    url: '/FollowBet/DeleteFollowBetSetting/',
                    data: {
                        followBetSettingId: id
                    },
                    success: function (res) {
                        if (res.Status === 1) {
                            var alertIndex = $.alert("操作成功", function () {
                                setTimeout(function () {
                                    _this.refreshAfterDelete(id, 5);
                                }, 300);
                                $.close(alertIndex);
                            });
                        } else {
                            _this.isDeleting = false;
                            $this.prop('disabled', false).removeClass('gray');
                            _this.loop(_this.timespan);
                        }
                    },
                    error: function () {
                        _this.isDeleting = false;
                        $this.prop('disabled', false).removeClass('gray');
                        _this.loop(_this.timespan);
                    }
                });
            });
        });
        this.d.on("click", ".fn-add", function () {
            if (_this.isRefreshing) { return false; }
            if ($("tr", _this.tbody).length == 5) {
                $.alert("跟投配置最多增加五条");
                return false;
            }
        });
        this.d.on("click", ".fn-switch", function () {
            if (_this.isRefreshing) { return false; }
            var msg = this.name == 0 // "停用"狀態, 會觸發"啟用". 其餘接觸發"停用"
                ? "跟投软件是作为用户的辅助工具，使用过程中<span class='red'>有一定的不可预估风险</span>，不能保证用户的注单是能够百分百成功下注，请您知悉！如出现跟投异常情况，并对此给您造成的损失<span class='red'>不予负责</span>。<div class='mt10 red'>启用前的注单不于再跟</div><div class='mt10'>同意此协议，启用将立即开始投注，是否确定启用？</div>"
                : "已经产生的投注不撤销，是否确定停止？",
                that = this;
            var disabledFlag = $(this).attr('disabled') == 'disabled' ? false : true;
            if (disabledFlag) {
                $.confirm(msg, function () {
                    _this.doStartStop(that);
                });
            }
        });
        this.d.on("click", ".fn-forcestop", function () {
            if (_this.isRefreshing) { return false; }
            var msg = "已经产生的投注不撤销，是否确定停止？",
                that = this;
            var disabledFlag = $(this).attr('disabled') == 'disabled' ? false : true;
            if (disabledFlag) {
                $.confirm(msg, function () {
                    _this.doForceStop(that);
                });
            }
        });
        doc.on('stopPolling', function () {
            _this.stop_polling = true;
        });
        this.loop();
    };

    FollowBet.prototype.loop = function (time) {
        clearTimeout(this.timer_loop);
        if (STOP_POLLING) { return false; }
        var _this = this, t = time != undefined ? time : this.timespan;
        _this.second.val("刷新 " + t);
        if (t == 0) {
            _this.refresh();
            t = this.timespan;
            this.loop(t);
        } else {
            this.timer_loop = setTimeout(function () {
                t--;
                _this.loop(t);
            }, 1000);
        }
    };

    FollowBet.prototype.refresh = function (option) {
        option = option || {};
        if ((this.isDeleting && !option.force) || this.isRefreshing) { return false; }
        var _this = this, succeeded = false;
        this.isRefreshing = true;
        // G.get handles business alerts without calling success or error.
        G.get({
            url: G.map.followbet.list[1],
            success: function (json) {
                succeeded = true;
                if (option.onSuccess) {
                    option.onSuccess(json);
                }
                loadModule({ html: _this.tpl_list, json: json, bd: _this.tbody });
            },
            complete: function () {
                _this.isRefreshing = false;
                if (!succeeded && option.onError) {
                    option.onError();
                }
            }
        });
        return true;
    };

    FollowBet.prototype.refreshAfterDelete = function (deletedId, retryCount) {
        var _this = this;
        if (retryCount <= 0) {
            this.isDeleting = false;
            this.loop(this.timespan);
            return;
        }

        var started = this.refresh({
            force: true,
            onSuccess: function (json) {
                var details = (json && json.Data && json.Data.Details) || [];
                var exists = false;
                for (var i = 0; i < details.length; i++) {
                    if (String(details[i].FollowBetSettingId) === String(deletedId)) {
                        exists = true;
                        break;
                    }
                }

                if (exists) {
                    setTimeout(function () {
                        _this.refreshAfterDelete(deletedId, retryCount - 1);
                    }, 300);
                } else {
                    _this.isDeleting = false;
                    _this.loop(_this.timespan);
                }
            },
            onError: function () {
                _this.isDeleting = false;
                _this.loop(_this.timespan);
            }
        });

        if (!started) {
            setTimeout(function () {
                _this.refreshAfterDelete(deletedId, retryCount);
            }, 200);
        }
    };

    FollowBet.prototype.doStartStop = function (t) {
        var _this = this, data = {
            followBetSettingId: t.parentNode.id,
            followBetStatus: (t.name == 0 ? 1 : 0) // "停用"狀態, 會觸發"啟用". 其餘接觸發"停用"
        };
        $(t).prop('disabled', true).addClass("gray");
        $(t).prop('disabled', true).text("作业中");
        G.post({
            url: "/FollowBet/ChangeStatus",
            data: data,
            success: function (r) {
                $.alert(r.Data);
                _this.loop(0);
            }
        });
    };

    FollowBet.prototype.doForceStop = function (t) {
        var _this = this, data = {
            followBetSettingId: t.parentNode.id,
            followBetStatus: 0
        };
        $(t).prop('disabled', true).addClass("gray");
        $(t).prop('disabled', true).text("作业中");
        G.post({
            url: "/FollowBet/ChangeStatus",
            data: data,
            success: function (r) {
                $.alert(r.Data);
                _this.loop(0);
            }
        });
    };



    FollowBet.prototype.destroy = function () {
        if (this.timer_loop) {
            clearTimeout(this.timer_loop);
        }
    };

    return FollowBet;
});
