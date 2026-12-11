(function () {
    // Numeric game hosts already choose their first game on the server.
    if (/^\d{4}\./.test(location.hostname)) return;

    Vue.mixin({
        beforeCreate: function () {
            if (this.$options.el !== '#app' || !Global.ENABLE_GAMES) return;

            var data = this.$options.data;
            this.$options.data = function () {
                var state = typeof data === 'function' ? data.call(this) : data;
                var gameId = new URL(location.href).searchParams.get('GameId');
                var game = state.games.find(function (item) {
                    return String(item.GameId) === gameId;
                });
                if (game) {
                    state.game_id = game.GameId;
                    state.game_type = game.GameType;
                    state.view_game = true;
                    state.module = 'bet';
                    state.shortcut = game.GameType < 4;
                    state.betting_show = game.GameType < 5;
                    state.doubledragons_show = game.GameType < 4;
                    state.quickselect_show = game.GameType < 4;
                    state.betLog_show = game.GameType === 6;
                    state.waybet_show = game.GameType < 5 || game.BalanceGroup === 8;
                }
                return state;
            };
        },
        created: function () {
            if (this.$options.el !== '#app' || !this.games) return;

            this.$watch(function () {
                return this.view_game ? this.game_id : null;
            }, function (gameId) {
                var url = new URL(location.href);
                if (gameId === null) {
                    url.searchParams.delete('GameId');
                } else {
                    url.searchParams.set('GameId', gameId);
                }
                if (url.href !== location.href) {
                    // Keep the current Vue Router history entry and hash.
                    history.replaceState(history.state, '', url.href);
                }
            });
        }
    });
})();
