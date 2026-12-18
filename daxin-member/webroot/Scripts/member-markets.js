// Scope each layout to its iframe's game, directory and presentation slots.
(function ($, script) {
    "use strict";
    const slots = JSON.parse(script.dataset.slots);
    const targets = JSON.parse(script.dataset.targets);
    const members = JSON.parse(script.dataset.members);
    const game = Number(script.dataset.game);
    const remap = Object.keys(slots).some(n => slots[n] !== members[n]);

    $.ajaxPrefilter(function (options) {
        if (options.crossDomain || options.type.toUpperCase() !== "GET" ||
            !/\/Bet\/GetBetData\/?(?:\?|$)/.test(options.url)) return;
        const params = new URLSearchParams(options.data);
        if (!params.has("MarketTypeIds")) return;
        const ids = JSON.parse(params.get("MarketTypeIds"));
        if (!ids.length) return;
        const selected = new Set(ids.map(Number));
        if (remap) {
            const markets = new Set();
            ids.forEach(id => (targets[id] || []).forEach(market =>
                markets.add(typeof id === "string" ? String(market) : market)));
            // An empty array means "unfiltered" on this endpoint.
            params.set("MarketTypeIds", JSON.stringify(markets.size ? Array.from(markets) :
                [typeof ids[0] === "string" ? "0" : 0]));
            options.data = params.toString();
        }
        const previous = options.dataFilter;
        options.dataFilter = function (raw, type) {
            if (previous) raw = previous.call(this, raw, type);
            const result = JSON.parse(raw);
            const data = result.Data;
            if (!data || !Array.isArray(data.OddsDatas)) return raw;
            const seen = new Set();
            data.OddsDatas = data.OddsDatas.filter(row => {
                if (!row || !Number.isSafeInteger(row.BetNo) ||
                    (data.GameId != null && Number(data.GameId) !== game) ||
                    (row.GameId != null && Number(row.GameId) !== game) ||
                    !selected.has(slots[row.BetNo]) || members[row.BetNo] !== row.MarketTypeId ||
                    !Number.isFinite(row.Odds) || row.Odds < 0 ||
                    ![0, 1].includes(row.IsPaused) || seen.has(row.BetNo)) return false;
                if (window.G && G.betnoMapping) {
                    const name = G.betnoMapping[row.BetNo];
                    if (!name || !(name[1] || (row.BetNo % 1000 === 0 && name[0]))) return false;
                }
                seen.add(row.BetNo);
                row.MarketTypeId = slots[row.BetNo];
                if (!row.Odds) row.IsPaused = 1;
                return true;
            });
            return JSON.stringify(result);
        };
    });
})(window.jQuery, document.currentScript);
