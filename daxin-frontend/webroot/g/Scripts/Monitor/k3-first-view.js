(function () {
    if (Global.GameType !== 4) {
        return;
    }

    var groups = [["13001"], ["13002", "13003"], ["13011", "13010"], ["13021"], ["13030"], ["13037"]];
    var headings = ["\u70b9\u6570", "\u4e24\u9762", "\u5168\u9ab0/\u56f4\u9ab0",
        "\u4e09\u519b/\u9c7c\u867e\u87f9", "\u957f\u724c", "\u77ed\u724c"];
    var route = G.map.monitor.monitor;
    G.marketTypeId.zhengh = groups;
    route[3].Link = "zhengh";
    route[3].MarketTypeIds = G.util.joinMarketTypeId(groups);
    G.dict.monitor = [{name: "\u6574\u5408", link: "#!monitor", module: "zhengh"}];

    var formatMonitor = G.format.monitor;
    G.format.monitor = function (response, params, markets) {
        var result = formatMonitor(response, params, markets);
        if (markets === groups) {
            result.Data.K3GroupLabels = headings;
            result.Data.OddsData.forEach(function (rows) {
                rows.forEach(function (row) {
                    var label = G.format.sufname(row.BetNo);
                    if (/^[1-6]{2,3}$/.test(label)) {
                        row.K3Dice = label.split("");
                    }
                });
            });
        }
        return result;
    };
    route[2] = function (response, params) {
        return G.format.monitor(response, params, groups);
    };

    function setName(betNo, group, name) {
        G.betnoMapping[betNo] = [headings[group], name];
    }

    for (var total = 4; total <= 17; total++) {
        setName(1300100 + total, 0, total + "\u70b9");
    }
    ["\u5927", "\u5c0f", "\u5355", "\u53cc"].forEach(function (name, index) {
        setName(1300201 + Math.floor(index / 2) * 100 + index % 2, 1, name);
    });
    setName(1301000, 2, "\u5168\u9ab0");
    var animals = ["\u9c7c", "\u867e", "\u846b\u82a6", "\u91d1\u94b1", "\u87f9", "\u9e21"];
    for (var first = 1; first <= 6; first++) {
        setName(1301000 + first * 111, 2, String(first * 111));
        G.betnoMapping[1302000 + first * 100] = ["", "\u4e09\u519b" + first + "/" + animals[first - 1]];
        for (var second = first + 1; second <= 6; second++) {
            setName(1303000 + first * 10 + second, 4, String(first * 10 + second));
        }
        setName(1303700 + first * 11, 5, String(first * 11));
    }

    var style = document.createElement("link");
    style.rel = "stylesheet";
    style.href = "/g/Styles/draw-family.css";
    document.head.appendChild(style);
}());
