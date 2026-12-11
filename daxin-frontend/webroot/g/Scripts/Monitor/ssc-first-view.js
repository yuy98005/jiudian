(function () {
    if (Global.GameType !== 2) {
        return;
    }

    var groups = [
        ["1012", "1013", "1011"], ["1042", "1043", "1041"],
        ["1022", "1023", "1021"], ["1052", "1053", "1051"],
        ["1032", "1033", "1031"], ["1002", "1003", "1014", "1125", "1135", "1145"]
    ];
    var route = G.map.monitor.monitor;
    G.marketTypeId.zhengh = groups;
    route[2] = function (response, params) {
        return G.format.monitor(response, params, groups);
    };
    route[3].Link = "zhengh";
    route[3].MarketTypeIds = G.util.joinMarketTypeId(groups);
    G.dict.monitor = [{name: "\u6574\u5408", link: "#!monitor", module: "zhengh"}];

    function mapOptions(market, label, names) {
        names.forEach(function (name, index) {
            G.betnoMapping[market * 100 + index + 1] = [label, name];
        });
    }

    var ballLabels = ["\u7b2c\u4e00\u7403", "\u7b2c\u4e8c\u7403", "\u7b2c\u4e09\u7403",
        "\u7b2c\u56db\u7403", "\u7b2c\u4e94\u7403"];
    ballLabels.forEach(function (label, index) {
        var marketBase = 1010 + index * 10;
        for (var number = 0; number <= 9; number++) {
            G.betnoMapping[(marketBase + 1) * 100 + number] = [label, String(number)];
        }
        mapOptions(marketBase + 2, label, ["\u5927", "\u5c0f"]);
        mapOptions(marketBase + 3, label, ["\u5355", "\u53cc"]);
    });

    mapOptions(1002, "\u603b\u548c", ["\u603b\u5927", "\u603b\u5c0f"]);
    mapOptions(1003, "\u603b\u548c", ["\u603b\u5355", "\u603b\u53cc"]);
    mapOptions(1014, ballLabels[0], ["\u9f99", "\u864e", "\u548c"]);
    ["\u524d\u4e09", "\u4e2d\u4e09", "\u540e\u4e09"].forEach(function (label, index) {
        mapOptions(1125 + index * 10, label,
            ["\u8c79\u5b50", "\u987a\u5b50", "\u5bf9\u5b50", "\u534a\u987a", "\u6742\u516d"]);
    });
}());
