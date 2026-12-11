(function () {
    if (Global.GameType !== 3) {
        return;
    }

    var groups = [["4201"], ["4002", "4003", "4006"]];
    var route = G.map.monitor.monitor;
    G.marketTypeId.zhengm = groups;
    route[2] = function (response, params) {
        return G.format.monitor(response, params, groups);
    };
    route[3].Link = "zhengm";
    route[3].MarketTypeIds = G.util.joinMarketTypeId(groups);

    var firstTab = "\u6b63\u7801";
    var labels = [firstTab, "\u4e24\u9762\u76d8", "\u7b2c\u4e00\u7403", "\u7b2c\u4e8c\u7403",
        "\u7b2c\u4e09\u7403", "\u7b2c\u56db\u7403", "\u7b2c\u4e94\u7403", "\u7b2c\u516d\u7403",
        "\u7b2c\u4e03\u7403", "\u7b2c\u516b\u7403", "\u5176\u4ed6"];
    // Unimplemented tabs remain totals only, not links into the racing routes.
    G.dict.monitor = labels.map(function (name, index) {
        return {name: name, link: index === 0 ? "#!monitor" : "", module: index === 0 ? "zhengm" : ""};
    });
    for (var number = 1; number <= 20; number++) {
        G.betnoMapping[420100 + number] = [firstTab, String(number)];
    }
    $.extend(G.betnoMapping, {
        400201: ["\u603b\u6570\u5927\u5c0f", "\u603b\u6570\u5927"],
        400202: ["\u603b\u6570\u5927\u5c0f", "\u603b\u6570\u5c0f"],
        400301: ["\u603b\u6570\u5355\u53cc", "\u603b\u6570\u5355"],
        400302: ["\u603b\u6570\u5355\u53cc", "\u603b\u6570\u53cc"],
        400601: ["\u603b\u6570\u5c3e\u5927\u5c0f", "\u603b\u6570\u5c3e\u5927"],
        400602: ["\u603b\u6570\u5c3e\u5927\u5c0f", "\u603b\u6570\u5c3e\u5c0f"]
    });
}());
