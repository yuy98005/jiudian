// PC 快乐彩的下注状况和账户历史共用同一份连码明细契约。
(function ($, G) {
    "use strict";

    var sizes = {431000: 2, 432000: 2, 433000: 3, 434000: 3, 435000: 4, 436000: 5};
    var pending = null;

    function id(value) {
        return (typeof value === "string" || typeof value === "number") && /^[1-9]\d*$/.test(value);
    }

    template.helper("lianmaRow", function (row) {
        if (!row || !id(row.GameId) || (Number(row.GameId) !== 2202 && Number(row.GameId) !== 2203) ||
            !id(row.BetNo) || !sizes[row.BetNo] || row.PackageCount > 0) return row;
        var name = G.format.prename(row.BetNo);
        if (!name) return row;
        row = $.extend({}, row);
        row.MarketTypeName = row.BetNoName = name;
        row.Lianma = true;
        row.CanViewLianma = (row.IsSerial === 1 || row.IsSerial === "1") &&
            row.IsCancel != 1 && id(row.BetId) && id(row.PeriodNo);
        return row;
    });

    function positive(value) {
        return typeof value === "number" && isFinite(value) && value > 0;
    }

    function numbers(text) {
        if (typeof text !== "string" || !/^(?:0?[1-9]|1\d|20)(?:,(?:0?[1-9]|1\d|20))*$/.test(text)) return null;
        var values = text.split(",").map(Number);
        return values.every(function (n, i) { return values.indexOf(n) === i; }) ? values : null;
    }

    // 校验已有组合，不在浏览器补子注、补赔率或计算派彩。
    function valid(data, link) {
        if (!data || typeof data.BetNoName !== "string" || !data.BetNoName.trim() ||
            !Array.isArray(data.ChildDatas) || !positive(data.TotalMoney) ||
            data.BetCount !== data.ChildDatas.length || !data.BetCount) return false;
        var betNo = link.attr("data-betno"), size = sizes[betNo], pool = numbers(data.ChildItem);
        if (!size || (data.BetNo != null && String(data.BetNo) !== betNo)) return false;
        var keys = ["BetId", "GameId", "PeriodNo"];
        if (keys.some(function (field) {
            return data[field] != null && String(data[field]) !== link.attr("data-" + field.toLowerCase());
        })) return false;
        if (!pool || pool.length < size || pool.length > 10) return false;
        var count = 1, seen = {}, total = 0;
        for (var i = 1; i <= size; i++) count = count * (pool.length - i + 1) / i;
        if (data.BetCount !== count) return false;
        var ok = data.ChildDatas.every(function (child) {
            if (!child || typeof child.BetNoName !== "string" || !child.BetNoName.trim() ||
                !positive(child.Odds) || !positive(child.BetMoney)) return false;
            var group = numbers(child.ChildItem);
            if (!group || group.length !== size ||
                !group.every(function (n) { return pool.indexOf(n) >= 0; })) return false;
            var key = group.sort().join(",");
            if (seen[key]) return false;
            seen[key] = true;
            total += child.BetMoney;
            return true;
        });
        return ok && Math.abs(total - data.TotalMoney) < 0.000001;
    }

    $(document).on("click", ".fn-lianma-detail", function (event) {
        event.preventDefault();
        var link = $(this), target = this, tpl = $("#tpl_serial").html();
        if (pending && $.contains(document, pending)) return;
        pending = target;
        function current() {
            return pending === target && $.contains(document, target);
        }
        function error() {
            if (current()) $.alert("无法获取完整的玩法明细，请刷新列表后重试。");
        }
        $.ajax({
            url: window.SESSIONID + "/App/GetBetChildList",
            data: {
                serialSource: link.attr("data-source"),
                betId: link.attr("data-betid"),
                gameId: link.attr("data-gameid"),
                periodNo: link.attr("data-periodno")
            },
            headers: {"X-AspNet-Model": 0},
            dataType: "json",
            timeout: 8000
        }).done(function (response) {
            if (!current()) return;
            if (!tpl || !response || response.Status !== 1 || !valid(response.Data, link)) return error();
            $.dialog({title: "玩法明细", width: "650px", html: tpl, json: response});
        }).fail(error).always(function () {
            if (pending === target) pending = null;
        });
    });
})(jQuery, G);
