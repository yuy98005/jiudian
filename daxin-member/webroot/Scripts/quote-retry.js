// The captured clients share GetBetData, but own different draft models.
(function ($) {
    "use strict";
    let blocked = false, retrying = false, unlock;
    let generation = 0;
    const pending = new Set();
    const installed = new WeakSet();
    const desktop = () => window.G && G.instance && G.instance.bet;

    let currentMobile;
    function mobile() {
        if (currentMobile && currentMobile.$el.isConnected) return currentMobile;
        if (window.G) return;
        for (const el of document.querySelectorAll("*")) {
            const vm = el.__vue__;
            if (vm && vm.do_refresh && vm.format_data && vm.SelectedDatas) return currentMobile = vm;
        }
    }

    function available(data, row) {
        return row && !row.IsPaused && row.Odds > 0 && !data.IsPaused &&
            data.EnabledStatus == 1 && data.ActualCloseTime > 0;
    }

    // Use the component's own grouping routine when the ordered keys change.
    // Keep amount objects alive, never an old row or a stale selected price.
    function bindMobile(vm) {
        if (installed.has(vm)) return;
        installed.add(vm);
        const format = vm.format_data;
        vm.format_data = function (result, initial) {
            const data = result.Data;
            if (data.QuoteUnavailable && !initial) return;
            const filters = vm.$options.filters;
            const rows = data.OddsDatas = data.OddsDatas.filter(row => {
                try {
                    // Combination markets use only the category label.
                    return filters.format_betno(row.BetNo) ||
                        (row.BetNo % 1000 === 0 && filters.format_category_name(row.BetNo));
                } catch (_) { return false; }
            });
            const changed = initial || rows.length !== vm.OddsDatas.length ||
                rows.some((r, i) => r.BetNo !== vm.OddsDatas[i].BetNo);
            format.call(vm, result, changed);
            // Group headers in the captured templates dereference group[0].
            if (changed) vm.DomDatas = vm.DomDatas.filter(group => group.length);
            const byNumber = new Map(vm.OddsDatas.map(row => [row.BetNo, row]));
            function keep(item) {
                const row = byNumber.get(item.BetNo);
                if (!available(data, row)) {
                    if (row) row.Selected = false;
                    return false;
                }
                row.Selected = true;
                item.Obj = row;
                item.Odds = row.Odds;
                return true;
            }
            if (vm.SelectedDatas.length) {
                vm.SelectedDatas = vm.SelectedDatas.filter(keep);
                if (!vm.SelectedDatas.length) vm.do_cancel_bet();
            }
            if (vm.order_list && vm.order_list.length) {
                vm.order_list = vm.order_list.filter(keep);
                if (!vm.order_list.length) vm.status_order = false;
            }
        };
    }

    // PC updates existing nodes by id but does not retire disappeared rows.
    const drafts = new Map();
    function reconcilePC(bet, data, hadSelection) {
        const rows = new Map(data.OddsDatas.map(row => [row.BetNo, row]));
        bet.items.each(function () {
            if (!/^\d+$/.test(this.id)) return;
            const cell = this.element, input = this.betmoney, row = rows.get(+this.id);
            if (data.QuoteUnavailable) {
                if (!drafts.has(this.id) && (cell.hasClass("selected") || input.val()))
                    drafts.set(this.id, [cell.hasClass("selected"), input.val()]);
                return;
            }
            if (!row) cell.attr("data-no-quote", "1").hide();
            else if (cell.attr("data-no-quote")) {
                cell.removeAttr("data-no-quote").show().toggleClass("status-stop", !!row.IsPaused);
                this.odds.find(".status1").text(row.Odds);
                input.prop("disabled", !!row.IsPaused);
            }
            const draft = drafts.get(this.id);
            if (!available(data, row)) cell.removeClass("selected").find("input").val("");
            else if (draft) {
                cell.toggleClass("selected", draft[0]);
                input.val(draft[1]);
            }
        });
        if (!data.QuoteUnavailable) {
            // A PC confirmation dialog holds separate copies of the rows.
            const order = G.instance.order;
            if (order && document.getElementById("order") && Array.isArray(order.Data)) {
                order.Data = order.Data.filter(item => {
                    const row = rows.get(Number(item.BetNo));
                    const label = document.getElementById("odds_" + item.BetNo);
                    if (!available(data, row)) {
                        if (label) $(label).closest("tr").remove();
                        return false;
                    }
                    item.Odds = row.Odds;
                    if (label) label.textContent = row.Odds;
                    return true;
                });
                if (order.Data.length) order.compute();
                else $.close(order.INDEX);
            }
            // The quick-entry amount belongs to all selected cells. Retain
            // an explicit preset, but discard the last invalid draft.
            if ((hadSelection || drafts.size) && !bet.items.is(".selected")) {
                bet.betmoney.val("");
                if (!G.pre_set) bet.premoney.val("");
            }
            drafts.clear();
            bet.getBetCount();
        }
    }

    function block() {
        if (blocked) return;
        blocked = true;
        const panel = document.createElement("div");
        panel.id = "quote-retry";
        panel.setAttribute("role", "alert");
        panel.style.cssText = "position:fixed;inset:0;z-index:2147483647;background:#fff;color:#27364a;display:grid;place-content:center;text-align:center;gap:16px;font:16px sans-serif";
        panel.textContent = "暂时无法获取赔率，请重试";
        const retry = document.createElement("button");
        retry.type = "button";
        retry.textContent = "重试";
        retry.style.cssText = "background:#195c91;color:white;border:0;padding:12px;border-radius:5px;font:inherit;cursor:pointer";
        retry.onclick = function () {
            retry.disabled = true;
            const vm = mobile();
            retrying = true;
            try {
                if (vm) vm.do_refresh();
                else if (desktop()) desktop().refresh();
                else retry.disabled = false;
            } finally {
                retrying = false;
            }
        };
        panel.appendChild(retry);
        const style = document.createElement("style");
        style.textContent = "body > :not(#quote-retry){display:none!important}";
        document.head.appendChild(style);
        document.body.appendChild(panel);
        unlock = function () {
            style.remove();
            panel.remove();
            blocked = false;
        };
        retry.focus();
    }

    $.ajaxPrefilter(function (options, original, xhr) {
        if (options.crossDomain) return;
        if (blocked && /\/Bet\/DoBet\/?(?:\?|$)/.test(options.url)) {
            xhr.abort();
            return;
        }
        if (options.type.toUpperCase() !== "GET" ||
            !/\/Bet\/GetBetData\/?(?:\?|$)/.test(options.url)) return;
        const retry = retrying;
        const older = Array.from(pending);
        pending.add(xhr);
        xhr.always(function () {
            pending.delete(xhr);
            if (retry) $("#quote-retry button").prop("disabled", false);
        });
        xhr.done(function (result) {
            const data = result && result.Data;
            if (!data || !Array.isArray(data.OddsDatas)) return;
            const applied = ++generation;
            older.forEach(request => request.abort());
            const vm = mobile(), bet = desktop();
            const hadSelection = bet && bet.items && bet.items.is(".selected");
            if (vm) bindMobile(vm);
            if (data.QuoteUnavailable) block();
            if (bet && data.QuoteUnavailable) reconcilePC(bet, data);
            // Run after the native success handler and Vue's reactive update.
            setTimeout(function () {
                if (generation !== applied) return;
                // The PC loader destroys the old tab and its jQuery fields before binding the next.
                if (bet && (desktop() !== bet || !bet.items)) return;
                if (bet && !data.QuoteUnavailable) reconcilePC(bet, data, hadSelection);
                if (blocked && retry && !data.QuoteUnavailable) unlock();
            }, 0);
        });
    });
})(window.jQuery);
