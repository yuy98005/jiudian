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
        {link: "#!monitor.liangm|liangm?link=liangm", module: "liangm"},
        {link: "#!monitor.first|first?link=first", module: "first"}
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

    var firstBall = [route[0], route[1], null, {statMoney: route[3].statMoney}];
    configure(firstBall, "first", [["4011"], twoSided[0].concat(["4018", "4019", "4014"])]);
    G.map.monitor.first = firstBall;

    // Unimplemented tabs remain totals only, not links into the racing routes.
    G.dict.monitor = labels.map(function (name, index) {
        return $.extend({name: name, link: "", module: ""}, tabs[index]);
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
        G.betnoMapping[401100 + number] = [labels[2], String(number)];
    }
    ["\u4e1c", "\u5357", "\u897f", "\u5317", "\u4e2d", "\u53d1", "\u767d"].forEach(function (name, i) {
        var betNo = i < 4 ? 401801 + i : 401901 + (i - 4);
        G.betnoMapping[betNo] = [labels[2], name];
    });
    $.extend(G.betnoMapping, {
        400201: ["\u603b\u6570\u5927\u5c0f", "\u603b\u6570\u5927"],
        400202: ["\u603b\u6570\u5927\u5c0f", "\u603b\u6570\u5c0f"],
        400301: ["\u603b\u6570\u5355\u53cc", "\u603b\u6570\u5355"],
        400302: ["\u603b\u6570\u5355\u53cc", "\u603b\u6570\u53cc"],
        400601: ["\u603b\u6570\u5c3e\u5927\u5c0f", "\u603b\u6570\u5c3e\u5927"],
        400602: ["\u603b\u6570\u5c3e\u5927\u5c0f", "\u603b\u6570\u5c3e\u5c0f"]
    });
}());
