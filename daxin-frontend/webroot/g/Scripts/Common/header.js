define([], function () {

    function Header(d) {
        this.d = $(d);
        this.id = d.id;
        this.timer_periodstatus = null;
    }

    Header.prototype = {
        init: function () {
            var _this = this;
            if (G.util.getHash().indexOf("popup=1") != -1) {
                $(document.documentElement).addClass("new-window");
            }
            this.nav = $("#nav li");
            this.d.on("click", ".fn-parent-followbet", function () {
                G.util.emit("list_followbet");
            });

            doc.bind("change_hash", function (e, data) {
                G.util.setHash(data);
                Global.AccountListSwitchOpen = false;
            });

            doc.bind("location_reload", function () {
                location.reload();
            });

            doc.bind("reload_game", function () {
                G.util.reload();
            });
        }
    };

    return Header;
});