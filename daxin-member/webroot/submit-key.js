(function ($) {
    "use strict";
    var pending = Object.create(null);

    function newKey() {
        var bytes = window.crypto.getRandomValues(new Uint8Array(16));
        return Array.prototype.map.call(bytes, function (n) {
            return ("0" + n.toString(16)).slice(-2);
        }).join("");
    }

    $.ajaxPrefilter(function (options, original, xhr) {
        if (options.crossDomain || options.type.toUpperCase() !== "POST" ||
            !/\/Bet\/DoBet\/?(?:\?|$)/.test(options.url)) return;

        // Only outstanding confirmations in this game document share a key.
        // A timeout or a lost response must not turn a retry into another debit.
        var body = options.data;
        var key = pending[body] || (pending[body] = newKey());
        xhr.setRequestHeader("Idempotency-Key", key);
        xhr.done(function (result) {
            if (result && (result.Status === 1 || result.Status === 2) && pending[body] === key) {
                delete pending[body];
            }
        });
    });
})(window.jQuery);
