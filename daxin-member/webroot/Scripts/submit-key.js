(function ($) {
    "use strict";
    var pending = Object.create(null);

    // Local lookup only. The server independently checks the member and SHA-256 payload.
    function slot(body) {
        var text = (window.Global && window.Global.GameId) + ":" + body;
        var a = 2166136261, b = 5381;
        for (var i = 0; i < text.length; ++i) {
            a = Math.imul(a ^ text.charCodeAt(i), 16777619);
            b = Math.imul(b, 33) ^ text.charCodeAt(i);
        }
        return "pending-confirmation:" + (a >>> 0).toString(16) + ":" + (b >>> 0).toString(16);
    }

    function remember(id) {
        if (pending[id]) return pending[id];
        var key;
        try {
            key = window.sessionStorage.getItem(id);
        } catch (_) { /* Storage may be disabled. Keep in-page protection. */ }
        if (!/^[a-f0-9]{32}$/.test(key)) {
            key = newKey();
            try { window.sessionStorage.setItem(id, key); } catch (_) {}
        }
        pending[id] = key;
        return key;
    }

    function newKey() {
        var bytes = window.crypto.getRandomValues(new Uint8Array(16));
        return Array.prototype.map.call(bytes, function (n) {
            return ("0" + n.toString(16)).slice(-2);
        }).join("");
    }

    $.ajaxPrefilter(function (options, original, xhr) {
        if (options.crossDomain || options.type.toUpperCase() !== "POST" ||
            !/\/Bet\/DoBet\/?(?:\?|$)/.test(options.url)) return;

        var id = slot(options.data);
        var key = remember(id);
        xhr.setRequestHeader("Idempotency-Key", key);
        xhr.done(function (result) {
            if (result && (result.Status === 1 || result.Status === 2) && pending[id] === key) {
                delete pending[id];
                try {
                    if (window.sessionStorage.getItem(id) === key) window.sessionStorage.removeItem(id);
                } catch (_) {}
            }
        });
    });
})(window.jQuery);
