"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const script = fs.readFileSync(path.join(root, "daxin-member/webroot/Scripts/member-markets.js"), "utf8");
const index = JSON.parse(fs.readFileSync(path.join(root, "daxin-server/internal/bet/quote_markets.json"), "utf8"));

async function checkRead(game, betNo, foreignMarket, remap) {
    const market = index[game][betNo];
    const slot = remap ? 90001 : market;
    assert.ok(market > 0 && !Object.values(index[game]).includes(foreignMarket));
    assert.ok(Object.values(index[2001]).includes(foreignMarket));
    const dataset = {
        game: String(game),
        slots: JSON.stringify({ [betNo]: slot }),
        members: JSON.stringify({ [betNo]: market }),
        targets: JSON.stringify({ [slot]: [market] })
    };
    let prefilter;
    vm.runInNewContext(script, {
        document: { currentScript: { dataset } },
        window: { jQuery: { ajaxPrefilter: callback => { prefilter = callback; } } },
        URLSearchParams
    }, { filename: "member-markets.js" });

    const local = { GameId: game, BetNo: betNo, MarketTypeId: market, Odds: 2, IsPaused: 0 };
    const foreign = { ...local, MarketTypeId: foreignMarket };
    async function read(ids, availableRows, expectedIds, expectedRows, extraReplyRows = []) {
        const options = {
            type: "GET",
            url: "/Bet/GetBetData",
            data: new URLSearchParams({ MarketTypeIds: JSON.stringify(ids), Link: "synthetic" }).toString()
        };
        prefilter(options);
        const params = new URLSearchParams(options.data);
        const wireIds = JSON.parse(params.get("MarketTypeIds"));
        assert.deepEqual(wireIds, expectedIds);
        assert.equal(params.get("Link"), "synthetic");
        // Model GetBetData: [] means unfiltered, and any nonempty selection is a directory filter.
        const directoryIds = wireIds.map(Number);
        const rows = await Promise.resolve(availableRows.filter(row =>
            directoryIds.length === 0 || directoryIds.includes(row.MarketTypeId)));
        rows.unshift(...extraReplyRows);
        const data = { GameId: game, PeriodNo: 1, OddsDatas: rows };
        const raw = JSON.stringify({ Status: 1, Data: data });
        assert.equal(typeof options.dataFilter, "function");
        assert.deepEqual(JSON.parse(options.dataFilter(raw, "json")), {
            Status: 1, Data: { ...data, OddsDatas: expectedRows }
        });
    }

    // Requesting the wrong directory ID must also preserve a restrictive wire filter.
    await read([foreignMarket], [local, foreign], [remap ? 0 : foreignMarket], []);
    await read([String(foreignMarket)], [local, foreign], [String(remap ? 0 : foreignMarket)], []);
    // A foreign directory row with a local bet number must never mask the valid row.
    await read([slot], [local], [market], [{ ...local, MarketTypeId: slot }], [foreign]);
    await read([slot], [], [market], []);
}

async function main() {
    for (const [game, betNo] of [[2202, 400201], [2203, 400201], [2300, 1300104], [2301, 1300104]]) {
        for (const remap of [false, true]) {
            try {
                await checkRead(game, betNo, 2001, remap);
            } catch (error) {
                throw new Error(`Game ${game}, ${remap ? "synthetic remap" : "identical IDs"}`, { cause: error });
            }
        }
    }
}

main().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
