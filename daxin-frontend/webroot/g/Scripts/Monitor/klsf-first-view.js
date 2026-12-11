(function () {
    if (Global.GameType !== 3) {
        return;
    }

    var firstTab = "\u6b63\u7801";
    var labels = [firstTab, "\u4e24\u9762\u76d8", "\u7b2c\u4e00\u7403", "\u7b2c\u4e8c\u7403",
        "\u7b2c\u4e09\u7403", "\u7b2c\u56db\u7403", "\u7b2c\u4e94\u7403", "\u7b2c\u516d\u7403",
        "\u7b2c\u4e03\u7403", "\u7b2c\u516b\u7403", "\u5176\u4ed6"];
    var tabs = [
        {link: "#!monitor", module: "zhengm"},
        {link: "#!monitor.liangm|liangm?link=liangm", module: "liangm"}
    ];

    var totals = ["4002", "4003", "4006"];
    var positionOrder = [1, 3, 5, 7, 2, 4, 6, 8];
    var positionOptions = {
        2: ["\u5927", "\u5c0f"],
        3: ["\u5355", "\u53cc"],
        4: ["\u9f99", "\u864e"],
        6: ["\u5c3e\u5927", "\u5c3e\u5c0f"],
        7: ["\u5408\u5355", "\u5408\u53cc"]
    };
    var twoSided = positionOrder.map(function (position) {
        return [2, 3, 6, 7].map(function (kind) {
            return String(4000 + position * 10 + kind);
        });
    }).concat([totals.concat(["4014", "4024", "4034", "4044"])]);
    var route = G.map.monitor.monitor;

    function configure(route, link, groups) {
        G.marketTypeId[link] = groups;
        route[2] = function (response, params) {
            return G.format.monitor(response, params, groups);
        };
        route[3].Link = link;
        route[3].MarketTypeIds = G.util.joinMarketTypeId(groups);
    }

    configure(route, "zhengm", [["4201"], totals]);
    // Only KLSF uses the shared monitor table for liangm; racing keeps its own template.
    G.map.monitor.liangm[0] = route[0];
    configure(G.map.monitor.liangm, "liangm", twoSided);

    ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"].forEach(function (link, index) {
        var marketBase = 4010 + index * 10;
        var ballLabel = labels[index + 2];
        var ballRoute = [route[0], route[1], null, {statMoney: route[3].statMoney}];
        var sideKinds = [2, 3, 6, 7, 8, 9];
        if (index < 4) {
            sideKinds.push(4);
        }
        var sideMarkets = sideKinds.map(function (kind) {
            return String(marketBase + kind);
        });
        configure(ballRoute, link, [[String(marketBase + 1)], sideMarkets]);
        G.map.monitor[link] = ballRoute;
        tabs.push({link: "#!monitor." + link + "|" + link + "?link=" + link, module: link});

        for (var number = 1; number <= 20; number++) {
            G.betnoMapping[(marketBase + 1) * 100 + number] = [ballLabel, String(number)];
        }
        var extraOptions = [["\u4e1c", "\u5357", "\u897f", "\u5317"], ["\u4e2d", "\u53d1", "\u767d"]];
        extraOptions.forEach(function (names, group) {
            names.forEach(function (name, option) {
                G.betnoMapping[(marketBase + 8 + group) * 100 + option + 1] = [ballLabel, name];
            });
        });
    });

    var otherMarkets = ["4310", "4330", "4350", "4360", "4320", "4340"];
    var otherLabels = ["\u4efb\u9009\u4e8c", "\u4efb\u9009\u4e09", "\u4efb\u9009\u56db",
        "\u4efb\u9009\u4e94", "\u4efb\u9009\u4e8c\u8fde\u7ec4", "\u9009\u4e09\u524d\u7ec4"];
    var otherRoute = [route[0], route[1], null, {statMoney: route[3].statMoney}];
    configure(otherRoute, "other", [otherMarkets]);
    G.map.monitor.other = otherRoute;
    tabs.push({link: "#!monitor.other|other?link=other", module: "other"});
    otherMarkets.forEach(function (market, index) {
        G.betnoMapping[Number(market) * 100] = [otherLabels[index], ""];
    });

    G.dict.monitor = labels.map(function (name, index) {
        return $.extend({name: name}, tabs[index]);
    });
    positionOrder.forEach(function (position) {
        $.each(positionOptions, function (kind, names) {
            var betNo = (4000 + position * 10 + Number(kind)) * 100;
            if (Number(kind) !== 4 || position <= 4) {
                names.forEach(function (name, option) {
                    G.betnoMapping[betNo + option + 1] = [labels[position + 1], name];
                });
            }
        });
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
