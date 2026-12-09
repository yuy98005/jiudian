function BarrettMu(t) {
    this.modulus = biCopy(t), this.k = biHighIndex(this.modulus) + 1;
    t = new BigInt;
    t.digits[2 * this.k] = 1, this.mu = biDivide(t, this.modulus), this.bkplus1 = new BigInt, this.bkplus1.digits[this.k + 1] = 1, this.modulo = BarrettMu_modulo, this.multiplyMod = BarrettMu_multiplyMod, this.powMod = BarrettMu_powMod
}

function BarrettMu_modulo(t) {
    for (var e = biDivideByRadixPower(t, this.k - 1), e = biDivideByRadixPower(biMultiply(e, this.mu), this.k + 1), i = biSubtract(biModuloByRadixPower(t, this.k + 1), biModuloByRadixPower(biMultiply(e, this.modulus), this.k + 1)), n = 0 <= biCompare(i = i.isNeg ? biAdd(i, this.bkplus1) : i, this.modulus); n;) n = 0 <= biCompare(i = biSubtract(i, this.modulus), this.modulus);
    return i
}

function BarrettMu_multiplyMod(t, e) {
    t = biMultiply(t, e);
    return this.modulo(t)
}

function BarrettMu_powMod(t, e) {
    for (var i = new BigInt, n = (i.digits[0] = 1, t), a = e; 0 != (1 & a.digits[0]) && (i = this.multiplyMod(i, n)), 0 != (a = biShiftRight(a, 1)).digits[0] || 0 != biHighIndex(a);) n = this.multiplyMod(n, n);
    return i
}
var biRadixBase = 2,
    biRadixBits = 16,
    bitsPerDigit = biRadixBits,
    biRadix = 65536,
    biHalfRadix = biRadix >>> 1,
    biRadixSquared = biRadix * biRadix,
    maxDigitVal = biRadix - 1,
    maxInteger = 9999999999999998,
    maxDigits, ZERO_ARRAY, bigZero, bigOne;

function setMaxDigits(t) {
    ZERO_ARRAY = new Array(maxDigits = t);
    for (var e = 0; e < ZERO_ARRAY.length; e++) ZERO_ARRAY[e] = 0;
    bigZero = new BigInt, (bigOne = new BigInt).digits[0] = 1
}
setMaxDigits(20);
var dpl10 = 15,
    lr10 = biFromNumber(1e15);

function BigInt(t) {
    this.digits = "boolean" == typeof t && 1 == t ? null : ZERO_ARRAY.slice(0), this.isNeg = !1
}

function biFromDecimal(t) {
    for (var e, i = "-" == t.charAt(0), n = i ? 1 : 0; n < t.length && "0" == t.charAt(n);) ++n;
    if (n == t.length) e = new BigInt;
    else {
        var a = (t.length - n) % dpl10;
        for (0 == a && (a = dpl10), e = biFromNumber(Number(t.substr(n, a))), n += a; n < t.length;) e = biAdd(biMultiply(e, lr10), biFromNumber(Number(t.substr(n, dpl10)))), n += dpl10;
        e.isNeg = i
    }
    return e
}

function biCopy(t) {
    var e = new BigInt(!0);
    return e.digits = t.digits.slice(0), e.isNeg = t.isNeg, e
}

function biFromNumber(t) {
    for (var e = new BigInt, i = (e.isNeg = t < 0, t = Math.abs(t), 0); 0 < t;) e.digits[i++] = t & maxDigitVal, t = Math.floor(t / biRadix);
    return e
}

function reverseStr(t) {
    for (var e = "", i = t.length - 1; - 1 < i; --i) e += t.charAt(i);
    return e
}
var hexatrigesimalToChar = new Array("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z");

function biToString(t, e) {
    for (var i = new BigInt, n = (i.digits[0] = e, biDivideModulo(t, i)), a = hexatrigesimalToChar[n[1].digits[0]]; 1 == biCompare(n[0], bigZero);) n = biDivideModulo(n[0], i), digit = n[1].digits[0], a += hexatrigesimalToChar[n[1].digits[0]];
    return (t.isNeg ? "-" : "") + reverseStr(a)
}

function biToDecimal(t) {
    for (var e = new BigInt, i = (e.digits[0] = 10, biDivideModulo(t, e)), n = String(i[1].digits[0]); 1 == biCompare(i[0], bigZero);) i = biDivideModulo(i[0], e), n += String(i[1].digits[0]);
    return (t.isNeg ? "-" : "") + reverseStr(n)
}
var hexToChar = new Array("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "a", "b", "c", "d", "e", "f");

function digitToHex(t) {
    var e = "";
    for (i = 0; i < 4; ++i) e += hexToChar[15 & t], t >>>= 4;
    return reverseStr(e)
}

function biToHex(t) {
    for (var e = "", i = (biHighIndex(t), biHighIndex(t)); - 1 < i; --i) e += digitToHex(t.digits[i]);
    return e
}

function charToHex(t) {
    t = 48 <= t && t <= 57 ? t - 48 : 65 <= t && t <= 90 ? 10 + t - 65 : 97 <= t && t <= 122 ? 10 + t - 97 : 0;
    return t
}

function hexToDigit(t) {
    for (var e = 0, i = Math.min(t.length, 4), n = 0; n < i; ++n) e = (e <<= 4) | charToHex(t.charCodeAt(n));
    return e
}

function biFromHex(t) {
    for (var e = new BigInt, i = t.length, n = 0; 0 < i; i -= 4, ++n) e.digits[n] = hexToDigit(t.substr(Math.max(i - 4, 0), Math.min(i, 4)));
    return e
}

function biFromString(t, e) {
    var i = "-" == t.charAt(0),
        n = i ? 1 : 0,
        a = new BigInt;
    (o = new BigInt).digits[0] = 1;
    for (var r = t.length - 1; n <= r; r--) var a = biAdd(a, biMultiplyDigit(o, charToHex(t.charCodeAt(r)))),
        o = biMultiplyDigit(o, e);
    return a.isNeg = i, a
}

function biDump(t) {
    return (t.isNeg ? "-" : "") + t.digits.join(" ")
}

function biAdd(t, e) {
    if (t.isNeg != e.isNeg) e.isNeg = !e.isNeg, n = biSubtract(t, e), e.isNeg = !e.isNeg;
    else {
        for (var i, n = new BigInt, a = 0, r = 0; r < t.digits.length; ++r) i = t.digits[r] + e.digits[r] + a, n.digits[r] = i % biRadix, a = Number(biRadix <= i);
        n.isNeg = t.isNeg
    }
    return n
}

function biSubtract(t, e) {
    if (t.isNeg != e.isNeg) e.isNeg = !e.isNeg, n = biAdd(t, e), e.isNeg = !e.isNeg;
    else {
        for (var i, n = new BigInt, a = r = 0; a < t.digits.length; ++a) i = t.digits[a] - e.digits[a] + r, n.digits[a] = i % biRadix, n.digits[a] < 0 && (n.digits[a] += biRadix), r = 0 - Number(i < 0);
        if (-1 == r) {
            for (var r = 0, a = 0; a < t.digits.length; ++a) i = 0 - n.digits[a] + r, n.digits[a] = i % biRadix, n.digits[a] < 0 && (n.digits[a] += biRadix), r = 0 - Number(i < 0);
            n.isNeg = !t.isNeg
        } else n.isNeg = t.isNeg
    }
    return n
}

function biHighIndex(t) {
    for (var e = t.digits.length - 1; 0 < e && 0 == t.digits[e];) --e;
    return e
}

function biNumBits(t) {
    for (var e = biHighIndex(t), i = t.digits[e], n = (e + 1) * bitsPerDigit, a = n; n - bitsPerDigit < a && 0 == (32768 & i); --a) i <<= 1;
    return a
}

function biMultiply(t, e) {
    for (var i, n, a, r = new BigInt, o = biHighIndex(t), s = biHighIndex(e), l = 0; l <= s; ++l) {
        for (a = l, j = i = 0; j <= o; ++j, ++a) n = r.digits[a] + t.digits[j] * e.digits[l] + i, r.digits[a] = n & maxDigitVal, i = n >>> biRadixBits;
        r.digits[l + o + 1] = i
    }
    return r.isNeg = t.isNeg != e.isNeg, r
}

function biMultiplyDigit(t, e) {
    var i;
    result = new BigInt;
    for (var n = biHighIndex(t), a = 0, r = 0; r <= n; ++r) i = result.digits[r] + t.digits[r] * e + a, result.digits[r] = i & maxDigitVal, a = i >>> biRadixBits;
    return result.digits[1 + n] = a, result
}

function arrayCopy(t, e, i, n, a) {
    for (var r = Math.min(e + a, t.length), o = e, s = n; o < r; ++o, ++s) i[s] = t[o]
}
var highBitMasks = new Array(0, 32768, 49152, 57344, 61440, 63488, 64512, 65024, 65280, 65408, 65472, 65504, 65520, 65528, 65532, 65534, 65535);

function biShiftLeft(t, e) {
    for (var i = Math.floor(e / bitsPerDigit), n = new BigInt, a = (arrayCopy(t.digits, 0, n.digits, i, n.digits.length - i), e % bitsPerDigit), r = bitsPerDigit - a, o = n.digits.length - 1, s = o - 1; 0 < o; --o, --s) n.digits[o] = n.digits[o] << a & maxDigitVal | (n.digits[s] & highBitMasks[a]) >>> r;
    return n.digits[0] = n.digits[o] << a & maxDigitVal, n.isNeg = t.isNeg, n
}
var lowBitMasks = new Array(0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023, 2047, 4095, 8191, 16383, 32767, 65535),
    requirejs, require, define;

function biShiftRight(t, e) {
    for (var i = Math.floor(e / bitsPerDigit), n = new BigInt, a = (arrayCopy(t.digits, i, n.digits, 0, t.digits.length - i), e % bitsPerDigit), r = bitsPerDigit - a, o = 0, s = o + 1; o < n.digits.length - 1; ++o, ++s) n.digits[o] = n.digits[o] >>> a | (n.digits[s] & lowBitMasks[a]) << r;
    return n.digits[n.digits.length - 1] >>>= a, n.isNeg = t.isNeg, n
}

function biMultiplyByRadixPower(t, e) {
    var i = new BigInt;
    return arrayCopy(t.digits, 0, i.digits, e, i.digits.length - e), i
}

function biDivideByRadixPower(t, e) {
    var i = new BigInt;
    return arrayCopy(t.digits, e, i.digits, 0, i.digits.length - e), i
}

function biModuloByRadixPower(t, e) {
    var i = new BigInt;
    return arrayCopy(t.digits, 0, i.digits, 0, e), i
}

function biCompare(t, e) {
    if (t.isNeg != e.isNeg) return 1 - 2 * Number(t.isNeg);
    for (var i = t.digits.length - 1; 0 <= i; --i)
        if (t.digits[i] != e.digits[i]) return t.isNeg ? 1 - 2 * Number(t.digits[i] > e.digits[i]) : 1 - 2 * Number(t.digits[i] < e.digits[i]);
    return 0
}

function biDivideModulo(t, e) {
    var i = biNumBits(t),
        n = biNumBits(e),
        a = e.isNeg;
    if (i < n) t.isNeg ? ((r = biCopy(bigOne)).isNeg = !e.isNeg, t.isNeg = !1, e.isNeg = !1, o = biSubtract(e, t), t.isNeg = !0, e.isNeg = a) : (r = new BigInt, o = biCopy(t));
    else {
        for (var r = new BigInt, o = t, s = Math.ceil(n / bitsPerDigit) - 1, l = 0; e.digits[s] < biHalfRadix;) e = biShiftLeft(e, 1), ++l, ++n, s = Math.ceil(n / bitsPerDigit) - 1;
        o = biShiftLeft(o, l), i += l;
        for (var u = Math.ceil(i / bitsPerDigit) - 1, d = biMultiplyByRadixPower(e, u - s); - 1 != biCompare(o, d);) ++r.digits[u - s], o = biSubtract(o, d);
        for (var c = u; s < c; --c) {
            for (var h = c >= o.digits.length ? 0 : o.digits[c], f = c - 1 >= o.digits.length ? 0 : o.digits[c - 1], p = c - 2 >= o.digits.length ? 0 : o.digits[c - 2], m = s >= e.digits.length ? 0 : e.digits[s], g = s - 1 >= e.digits.length ? 0 : e.digits[s - 1], y = (r.digits[c - s - 1] = h == m ? maxDigitVal : Math.floor((h * biRadix + f) / m), r.digits[c - s - 1] * (m * biRadix + g)), v = h * biRadixSquared + (f * biRadix + p); v < y;) --r.digits[c - s - 1], y = r.digits[c - s - 1] * (m * biRadix | g), v = h * biRadix * biRadix + (f * biRadix + p);
            (o = biSubtract(o, biMultiplyDigit(d = biMultiplyByRadixPower(e, c - s - 1), r.digits[c - s - 1]))).isNeg && (o = biAdd(o, d), --r.digits[c - s - 1])
        }
        o = biShiftRight(o, l), r.isNeg = t.isNeg != a, t.isNeg && (r = (a ? biAdd : biSubtract)(r, bigOne), o = biSubtract(e = biShiftRight(e, l), o)), 0 == o.digits[0] && 0 == biHighIndex(o) && (o.isNeg = !1)
    }
    return new Array(r, o)
}

function biDivide(t, e) {
    return biDivideModulo(t, e)[0]
}

function biModulo(t, e) {
    return biDivideModulo(t, e)[1]
}

function biMultiplyMod(t, e, i) {
    return biModulo(biMultiply(t, e), i)
}

function biPow(t, e) {
    for (var i = bigOne, n = t; 0 != (1 & e) && (i = biMultiply(i, n)), 0 != (e >>= 1);) n = biMultiply(n, n);
    return i
}

function biPowMod(t, e, i) {
    for (var n = bigOne, a = t, r = e; 0 != (1 & r.digits[0]) && (n = biMultiplyMod(n, a, i)), 0 != (r = biShiftRight(r, 1)).digits[0] || 0 != biHighIndex(r);) a = biMultiplyMod(a, a, i);
    return n
}

function RSAKeyPair(t, e, i) {
    this.e = biFromHex(t), this.d = biFromHex(e), this.m = biFromHex(i), this.digitSize = 2 * biHighIndex(this.m) + 2, this.chunkSize = this.digitSize - 11, this.radix = 16, this.barrett = new BarrettMu(this.m)
}

function twoDigit(t) {
    return (t < 10 ? "0" : "") + String(t)
}

function encryptedString(t, e) {
    if (t.chunkSize > t.digitSize - 11) return "Error";
    for (var i = new Array, n = e.length, a = 0; a < n;) i[a] = e.charCodeAt(a), a++;
    for (var r, o = i.length, s = "", a = 0; a < o; a += t.chunkSize) {
        for (var l = new BigInt, u = 0, d = a + t.chunkSize > o ? o % t.chunkSize : t.chunkSize, c = new Array, h = 0; h < d; h++) c[h] = i[a + d - 1 - h];
        c[d] = 0;
        var f = Math.max(8, t.digitSize - 3 - d);
        for (h = 0; h < f; h++) c[d + 1 + h] = Math.floor(254 * Math.random()) + 1;
        for (c[t.digitSize - 2] = 2, r = c[t.digitSize - 1] = 0; r < t.digitSize; ++u) l.digits[u] = c[r++], l.digits[u] += c[r++] << 8;
        var p = t.barrett.powMod(l, t.e);
        s += (16 == t.radix ? biToHex(p) : biToString(p, t.radix)) + " "
    }
    return s.substring(0, s.length - 1)
}

function decryptedString(t, e) {
    for (var i = e.split(" "), n = "", a = 0; a < i.length; ++a)
        for (var r = 16 == t.radix ? biFromHex(i[a]) : biFromString(i[a], t.radix), o = t.barrett.powMod(r, t.d), s = 0; s <= biHighIndex(o); ++s) n += String.fromCharCode(255 & o.digits[s], o.digits[s] >> 8);
    return n = 0 == n.charCodeAt(n.length - 1) ? n.substring(0, n.length - 1) : n
}

function callSecret(t) {
    setMaxDigits(1290);
    var e = new RSAKeyPair("010001", "", "FD3BB26136C3D36E78505E3924135CC000C167DB90B98C93187178D70C6AC838388582A4B42CD9EBF92323B8B6A3AC142630EBFA7553655C4B96E03C29B8DE39F902AC7C188D1032F7227FAE7E5DC74377975B4812AA35A5F3083CEF48C84EC2686EE5D4BB5CD4EE75158188C3FFD60B53ED2D5B3C2DDA582793837E37E0F4C1A8364221CD385937A10C0A2BD0831B43D81C55DF4CA1C3799B0FD7057CFEE592BD8C6CCA57606B986D7317CCA410C39E9938D9779DC6DCAFD4FD218E51138CA73698533F3240651566E1136A03A5506EB2104D9B654D9B9871C7827A6F13D83DB931ACC93B121ACDB6617847BE11058E4DFC72B3DC61D4F2EF159E18502A21F1");
    return encryptedString(e, t)
}

function goto_accountlist() {
    G.util.setHash("#!account.list?" + G.account_list_url_param)
}

function ValdiateError(t) {
    return $.alert(t), $(".fn-submit").prop("disabled", !1), !1
}! function(p) {
    "use strict";
    var m, u, t, i = p.layui && layui.define,
        d = {
            getPath: (t = document.currentScript ? document.currentScript.src : function() {
                for (var t, e = document.scripts, i = e.length - 1, n = i; 0 < n; n--)
                    if ("interactive" === e[n].readyState) {
                        t = e[n].src;
                        break
                    } return t || e[i].src
            }()).substring(0, t.lastIndexOf("/") + 1),
            config: {},
            end: {},
            minIndex: 0,
            minLeft: [],
            btn: ["&#x786E;&#x5B9A;", "&#x53D6;&#x6D88;"],
            type: ["dialog", "page", "iframe", "loading", "tips"],
            getStyle: function(t, e) {
                t = t.currentStyle || p.getComputedStyle(t, null);
                return t[t.getPropertyValue ? "getPropertyValue" : "getAttribute"](e)
            },
            link: function(t, e, i) {
                var n, a, r, o;
                g.path && (n = document.getElementsByTagName("head")[0], a = document.createElement("link"), r = "layuicss-" + ((i = "string" == typeof e ? e : i) || t).replace(/\.|\//g, ""), o = 0, a.rel = "stylesheet", a.href = t, a.id = r, document.getElementById(r) || n.appendChild(a), "function" == typeof e) && ! function s() {
                    return 80 < ++o ? p.console && console.error("layer.css: Invalid") : void(1989 === parseInt(d.getStyle(document.getElementById(r), "width")) ? e() : setTimeout(s, 100))
                }()
            }
        },
        g = {
            v: "3.1.1",
            ie: (t = navigator.userAgent.toLowerCase(), !!(p.ActiveXObject || "ActiveXObject" in p) && ((t.match(/msie\s(\d+)/) || [])[1] || "11")),
            index: p.layer && p.layer.v ? 1e5 : 0,
            path: d.getPath,
            config: function(t, e) {
                return g.cache = d.config = m.extend({}, d.config, t = t || {}), g.path = d.config.path || g.path, "string" == typeof t.extend && (t.extend = [t.extend]), d.config.path && g.ready(), t.extend && (i ? layui.addcss("modules/layer/" + t.extend) : d.link("theme/" + t.extend)), this
            },
            ready: function(t) {
                var e = (i ? "modules/layer/" : "/Scripts/App/Plugins/Layer/theme/") + "default/layer.css?v=" + g.v;
                return i ? layui.addcss(e, t, "layer") : d.link(e, t, "layer"), this
            },
            alert: function(t, e, i) {
                var n = "function" == typeof e;
                return g.open(m.extend({
                    content: t,
                    yes: i = n ? e : i
                }, n ? {} : e))
            },
            confirm: function(t, e, i, n) {
                var a = "function" == typeof e;
                return a && (n = i, i = e), g.open(m.extend({
                    content: t,
                    btn: d.btn,
                    yes: i,
                    btn2: n
                }, a ? {} : e))
            },
            msg: function(t, e, i) {
                var n = "function" == typeof e,
                    a = d.config.skin,
                    a = (a ? a + " " + a + "-msg" : "") || "layui-layer-msg",
                    r = c.anim.length - 1;
                return n && (i = e), g.open(m.extend({
                    content: t,
                    time: 3e3,
                    shade: !1,
                    skin: a,
                    title: !1,
                    closeBtn: !1,
                    btn: !1,
                    resize: !1,
                    end: i
                }, n && !d.config.skin ? {
                    skin: a + " layui-layer-hui",
                    anim: r
                } : (-1 !== (e = e || {}).icon && (void 0 !== e.icon || d.config.skin) || (e.skin = a + " " + (e.skin || "layui-layer-hui")), e)))
            },
            load: function(t, e) {
                return g.open(m.extend({
                    type: 3,
                    icon: t || 0,
                    resize: !1,
                    shade: .01
                }, e))
            },
            tips: function(t, e, i) {
                return g.open(m.extend({
                    type: 4,
                    content: [t, e],
                    closeBtn: !1,
                    time: 3e3,
                    shade: !1,
                    resize: !1,
                    fixed: !1,
                    maxWidth: 210
                }, i))
            }
        },
        e = function(t) {
            var e = this;
            e.index = ++g.index, e.config = m.extend({}, e.config, d.config, t), document.body ? e.creat() : setTimeout(function() {
                e.creat()
            }, 30)
        },
        c = (e.pt = e.prototype, ["layui-layer", ".layui-layer-title", ".layui-layer-main", ".layui-layer-dialog", "layui-layer-iframe", "layui-layer-content", "layui-layer-btn", "layui-layer-close"]),
        n = (c.anim = ["layer-anim-00", "layer-anim-01", "layer-anim-02", "layer-anim-03", "layer-anim-04", "layer-anim-05", "layer-anim-06"], e.pt.config = {
            type: 0,
            shade: .3,
            fixed: !0,
            move: c[1],
            title: "&#x4FE1;&#x606F;",
            offset: "auto",
            area: "auto",
            closeBtn: 1,
            time: 0,
            zIndex: 19891014,
            maxWidth: 360,
            anim: 0,
            isOutAnim: !0,
            icon: -1,
            moveType: 1,
            resize: !0,
            scrollbar: !0,
            tips: 2
        }, e.pt.vessel = function(t, e) {
            var i = this.index,
                n = this.config,
                a = n.zIndex + i,
                r = "object" == typeof n.title,
                o = n.maxmin && (1 === n.type || 2 === n.type),
                r = n.title ? '<div class="layui-layer-title" style="' + (r ? n.title[1] : "") + '">' + (r ? n.title[0] : n.title) + "</div>" : "";
            return n.zIndex = a, e([n.shade ? '<div class="layui-layer-shade" id="layui-layer-shade' + i + '" times="' + i + '" style="z-index:' + (a - 1) + '; "></div>' : "", '<div class="' + c[0] + " layui-layer-" + d.type[n.type] + (0 != n.type && 2 != n.type || n.shade ? "" : " layui-layer-border") + " " + (n.skin || "") + '" id="' + c[0] + i + '" type="' + d.type[n.type] + '" times="' + i + '" showtime="' + n.time + '" conType="' + (t ? "object" : "string") + '" style="z-index: ' + a + "; width:" + n.area[0] + ";height:" + n.area[1] + (n.fixed ? "" : ";position:absolute;") + '">' + (t && 2 != n.type ? "" : r) + '<div id="' + (n.id || "") + '" class="layui-layer-content' + (0 == n.type && -1 !== n.icon ? " layui-layer-padding" : "") + (3 == n.type ? " layui-layer-loading" + n.icon : "") + '">' + (0 == n.type && -1 !== n.icon ? '<i class="layui-layer-ico layui-layer-ico' + n.icon + '"></i>' : "") + ((1 != n.type || !t) && n.content || "") + '</div><span class="layui-layer-setwin">' + (i = o ? '<a class="layui-layer-min" href="javascript:;"><cite></cite></a><a class="layui-layer-ico layui-layer-max" href="javascript:;"></a>' : "", n.closeBtn && (i += '<a class="layui-layer-ico ' + c[7] + " " + c[7] + (n.title ? n.closeBtn : 4 == n.type ? "1" : "2") + '" href="javascript:;"></a>'), i) + "</span>" + (n.btn ? function() {
                var t = "";
                "string" == typeof n.btn && (n.btn = [n.btn]);
                for (var e = 0, i = n.btn.length; e < i; e++) t += '<a href="javascript:///" class="' + c[6] + e + '">' + n.btn[e] + "</a>";
                return '<div class="' + c[6] + " layui-layer-btn-" + (n.btnAlign || "") + '">' + t + "</div>"
            }() : "") + (n.resize ? '<span class="layui-layer-resize"></span>' : "") + "</div>"], r, m('<div class="layui-layer-move"></div>')), this
        }, e.pt.creat = function() {
            var t, n = this,
                a = n.config,
                r = n.index,
                o = "object" == typeof(l = a.content),
                s = m("body");
            if (!a.id || !m("#" + a.id)[0]) {
                switch ("string" == typeof a.area && (a.area = "auto" === a.area ? ["", ""] : [a.area, ""]), a.shift && (a.anim = a.shift), 6 == g.ie && (a.fixed = !1), a.type) {
                    case 0:
                        a.btn = "btn" in a ? a.btn : d.btn[0], g.closeAll("dialog");
                        break;
                    case 2:
                        var l = a.content = o ? a.content : [a.content || "http://layer.layui.com", "auto"];
                        a.content = '<iframe scrolling="' + (a.content[1] || "auto") + '" allowtransparency="true" id="' + c[4] + r + '" name="' + c[4] + r + '" onload="this.className=\'\';" class="layui-layer-load" frameborder="0" src="' + a.content[0] + '"></iframe>';
                        break;
                    case 3:
                        delete a.title, delete a.closeBtn, -1 === a.icon && a.icon, g.closeAll("loading");
                        break;
                    case 4:
                        o || (a.content = [a.content, "body"]), a.follow = a.content[1], a.content = a.content[0] + '<i class="layui-layer-TipsG"></i>', delete a.title, a.tips = "object" == typeof a.tips ? a.tips : [a.tips, !0], a.tipsMore || g.closeAll("tips")
                }
                n.vessel(o, function(t, e, i) {
                    s.append(t[0]), o ? 2 == a.type || 4 == a.type ? m("body").append(t[1]) : l.parents("." + c[0])[0] || (l.data("display", l.css("display")).show().addClass("layui-layer-wrap").wrap(t[1]), m("#" + c[0] + r).find("." + c[5]).before(e)) : s.append(t[1]), m(".layui-layer-move")[0] || s.append(d.moveElem = i), n.layero = m("#" + c[0] + r), a.scrollbar || c.html.css("overflow", "hidden").attr("layer-full", r)
                }).auto(r), m("#layui-layer-shade" + n.index).css({
                    "background-color": a.shade[1] || "#000",
                    opacity: a.shade[0] || a.shade
                }), 2 == a.type && 6 == g.ie && n.layero.find("iframe").attr("src", l[0]), 4 == a.type ? n.tips() : n.offset(), a.fixed && u.on("resize", function() {
                    n.offset(), (/^\d+%$/.test(a.area[0]) || /^\d+%$/.test(a.area[1])) && n.auto(r), 4 == a.type && n.tips()
                }), a.time <= 0 || setTimeout(function() {
                    g.close(n.index)
                }, a.time), n.move().callback(), c.anim[a.anim] && (t = "layer-anim " + c.anim[a.anim], n.layero.addClass(t).one("webkitAnimationEnd mozAnimationEnd MSAnimationEnd oanimationend animationend", function() {
                    m(this).removeClass(t)
                })), a.isOutAnim && n.layero.data("isOutAnim", !0)
            }
        }, e.pt.auto = function(t) {
            var e = this.config,
                i = m("#" + c[0] + t),
                n = ("" === e.area[0] && 0 < e.maxWidth && (g.ie && g.ie < 8 && e.btn && i.width(i.innerWidth()), i.outerWidth() > e.maxWidth) && i.width(e.maxWidth), [i.innerWidth(), i.innerHeight()]),
                a = i.find(c[1]).outerHeight() || 0,
                r = i.find("." + c[6]).outerHeight() || 0,
                t = function(t) {
                    (t = i.find(t)).height(n[1] - a - r - 2 * (0 | parseFloat(t.css("padding-top"))))
                };
            return 2 === e.type ? t("iframe") : "" === e.area[1] ? 0 < e.maxHeight && i.outerHeight() > e.maxHeight ? (n[1] = e.maxHeight, t("." + c[5])) : e.fixed && n[1] >= u.height() && (n[1] = u.height(), t("." + c[5])) : t("." + c[5]), this
        }, e.pt.offset = function() {
            var t = this,
                e = t.config,
                i = t.layero,
                n = [i.outerWidth(), i.outerHeight()],
                a = "object" == typeof e.offset;
            t.offsetTop = (u.height() - n[1]) / 2, t.offsetLeft = (u.width() - n[0]) / 2, a ? (t.offsetTop = e.offset[0], t.offsetLeft = e.offset[1] || t.offsetLeft) : "auto" !== e.offset && ("t" === e.offset ? t.offsetTop = 0 : "r" === e.offset ? t.offsetLeft = u.width() - n[0] : "b" === e.offset ? t.offsetTop = u.height() - n[1] : "l" === e.offset ? t.offsetLeft = 0 : "lt" === e.offset ? (t.offsetTop = 0, t.offsetLeft = 0) : "lb" === e.offset ? (t.offsetTop = u.height() - n[1], t.offsetLeft = 0) : "rt" === e.offset ? (t.offsetTop = 0, t.offsetLeft = u.width() - n[0]) : "rb" === e.offset ? (t.offsetTop = u.height() - n[1], t.offsetLeft = u.width() - n[0]) : t.offsetTop = e.offset), e.fixed || (t.offsetTop = /%$/.test(t.offsetTop) ? u.height() * parseFloat(t.offsetTop) / 100 : parseFloat(t.offsetTop), t.offsetLeft = /%$/.test(t.offsetLeft) ? u.width() * parseFloat(t.offsetLeft) / 100 : parseFloat(t.offsetLeft), t.offsetTop += u.scrollTop(), t.offsetLeft += u.scrollLeft()), i.attr("minLeft") && (t.offsetTop = u.height() - (i.find(c[1]).outerHeight() || 0), t.offsetLeft = i.css("left")), i.css({
                top: t.offsetTop,
                left: t.offsetLeft
            })
        }, e.pt.tips = function() {
            var t = this.config,
                e = this.layero,
                i = [e.outerWidth(), e.outerHeight()],
                n = m(t.follow),
                a = {
                    width: (n = n[0] ? n : m("body")).outerWidth(),
                    height: n.outerHeight(),
                    top: n.offset().top,
                    left: n.offset().left
                },
                r = e.find(".layui-layer-TipsG"),
                n = t.tips[0];
            t.tips[1] || r.remove(), a.autoLeft = function() {
                0 < a.left + i[0] - u.width() ? (a.tipLeft = a.left + a.width - i[0], r.css({
                    right: 12,
                    left: "auto"
                })) : a.tipLeft = a.left
            }, a.where = [function() {
                a.autoLeft(), a.tipTop = a.top - i[1] - 10, r.removeClass("layui-layer-TipsB").addClass("layui-layer-TipsT").css("border-right-color", t.tips[1])
            }, function() {
                a.tipLeft = a.left + a.width + 10, a.tipTop = a.top, r.removeClass("layui-layer-TipsL").addClass("layui-layer-TipsR").css("border-bottom-color", t.tips[1])
            }, function() {
                a.autoLeft(), a.tipTop = a.top + a.height + 10, r.removeClass("layui-layer-TipsT").addClass("layui-layer-TipsB").css("border-right-color", t.tips[1])
            }, function() {
                a.tipLeft = a.left - i[0] - 10, a.tipTop = a.top, r.removeClass("layui-layer-TipsR").addClass("layui-layer-TipsL").css("border-bottom-color", t.tips[1])
            }], a.where[n - 1](), 1 === n ? a.top - (u.scrollTop() + i[1] + 16) < 0 && a.where[2]() : 2 === n ? 0 < u.width() - (a.left + a.width + i[0] + 16) || a.where[3]() : 3 === n ? 0 < a.top - u.scrollTop() + a.height + i[1] + 16 - u.height() && a.where[0]() : 4 === n && 0 < i[0] + 16 - a.left && a.where[1](), e.find("." + c[5]).css({
                "background-color": t.tips[1],
                "padding-right": t.closeBtn ? "30px" : ""
            }), e.css({
                left: a.tipLeft - (t.fixed ? u.scrollLeft() : 0),
                top: a.tipTop - (t.fixed ? u.scrollTop() : 0)
            })
        }, e.pt.move = function() {
            var r = this,
                o = r.config,
                t = m(document),
                s = r.layero,
                e = s.find(o.move),
                i = s.find(".layui-layer-resize"),
                l = {};
            return o.move && e.css("cursor", "move"), e.on("mousedown", function(t) {
                t.preventDefault(), o.move && (l.moveStart = !0, l.offset = [t.clientX - parseFloat(s.css("left")), t.clientY - parseFloat(s.css("top"))], d.moveElem.css("cursor", "move").show())
            }), i.on("mousedown", function(t) {
                t.preventDefault(), l.resizeStart = !0, l.offset = [t.clientX, t.clientY], l.area = [s.outerWidth(), s.outerHeight()], d.moveElem.css("cursor", "se-resize").show()
            }), t.on("mousemove", function(t) {
                var e, i, n, a;
                l.moveStart && (n = t.clientX - l.offset[0], a = t.clientY - l.offset[1], e = "fixed" === s.css("position"), t.preventDefault(), l.stX = e ? 0 : u.scrollLeft(), l.stY = e ? 0 : u.scrollTop(), o.moveOut || (e = u.width() - s.outerWidth() + l.stX, i = u.height() - s.outerHeight() + l.stY, e < (n = n < l.stX ? l.stX : n) && (n = e), i < (a = a < l.stY ? l.stY : a) && (a = i)), s.css({
                    left: n,
                    top: a
                })), o.resize && l.resizeStart && (n = t.clientX - l.offset[0], a = t.clientY - l.offset[1], t.preventDefault(), g.style(r.index, {
                    width: l.area[0] + n,
                    height: l.area[1] + a
                }), l.isResize = !0, o.resizing) && o.resizing(s)
            }).on("mouseup", function(t) {
                l.moveStart && (delete l.moveStart, d.moveElem.hide(), o.moveEnd) && o.moveEnd(s), l.resizeStart && (delete l.resizeStart, d.moveElem.hide())
            }), r
        }, e.pt.callback = function() {
            var e = this,
                i = e.layero,
                n = e.config;
            e.openLayer(), n.success && (2 == n.type ? i.find("iframe").on("load", function() {
                n.success(i, e.index)
            }) : n.success(i, e.index)), 6 == g.ie && e.IE6(i), i.find("." + c[6]).children("a").on("click", function() {
                var t = m(this).index();
                0 === t ? n.yes ? n.yes(e.index, i) : n.btn1 ? n.btn1(e.index, i) : g.close(e.index) : !1 !== (n["btn" + (t + 1)] && n["btn" + (t + 1)](e.index, i)) && g.close(e.index)
            }), i.find("." + c[7]).on("click", function() {
                !1 !== (n.cancel && n.cancel(e.index, i)) && g.close(e.index)
            }), n.shadeClose && m("#layui-layer-shade" + e.index).on("click", function() {
                g.close(e.index)
            }), i.find(".layui-layer-min").on("click", function() {
                !1 !== (n.min && n.min(i)) && g.min(e.index, n)
            }), i.find(".layui-layer-max").on("click", function() {
                m(this).hasClass("layui-layer-maxmin") ? (g.restore(e.index), n.restore && n.restore(i)) : (g.full(e.index, n), setTimeout(function() {
                    n.full && n.full(i)
                }, 100))
            }), n.end && (d.end[e.index] = n.end)
        }, d.reselect = function() {
            m.each(m("select"), function(t, e) {
                var i = m(this);
                i.parents("." + c[0])[0] || 1 == i.attr("layer") && m("." + c[0]).length < 1 && i.removeAttr("layer").show()
            })
        }, e.pt.IE6 = function(t) {
            m("select").each(function(t, e) {
                var i = m(this);
                i.parents("." + c[0])[0] || "none" !== i.css("display") && i.attr({
                    layer: "1"
                }).hide()
            })
        }, e.pt.openLayer = function() {
            g.zIndex = this.config.zIndex, g.setTop = function(t) {
                return g.zIndex = parseInt(t[0].style.zIndex), t.on("mousedown", function() {
                    g.zIndex++, t.css("z-index", g.zIndex + 1)
                }), g.zIndex
            }
        }, d.record = function(t) {
            var e = [t.width(), t.height(), t.position().top, t.position().left + parseFloat(t.css("margin-left"))];
            t.find(".layui-layer-max").addClass("layui-layer-maxmin"), t.attr({
                area: e
            })
        }, d.rescollbar = function(t) {
            c.html.attr("layer-full") == t && (c.html[0].style.removeProperty ? c.html[0].style.removeProperty("overflow") : c.html[0].style.removeAttribute("overflow"), c.html.removeAttr("layer-full"))
        }, (p.layer = g).getChildFrame = function(t, e) {
            return e = e || m("." + c[4]).attr("times"), m("#" + c[0] + e).find("iframe").contents().find(t)
        }, g.getFrameIndex = function(t) {
            return m("#" + t).parents("." + c[4]).attr("times")
        }, g.iframeAuto = function(t) {
            var e, i, n;
            t && (e = g.getChildFrame("html", t).outerHeight(), i = (t = m("#" + c[0] + t)).find(c[1]).outerHeight() || 0, n = t.find("." + c[6]).outerHeight() || 0, t.css({
                height: e + i + n
            }), t.find("iframe").css({
                height: e
            }))
        }, g.iframeSrc = function(t, e) {
            m("#" + c[0] + t).find("iframe").attr("src", e)
        }, g.style = function(t, e, i) {
            var t = m("#" + c[0] + t),
                n = t.find(".layui-layer-content"),
                a = t.attr("type"),
                r = t.find(c[1]).outerHeight() || 0,
                o = t.find("." + c[6]).outerHeight() || 0;
            t.attr("minLeft");
            a !== d.type[3] && a !== d.type[4] && (i || (parseFloat(e.width) <= 260 && (e.width = 260), parseFloat(e.height) - r - o <= 64 && (e.height = 64 + r + o)), t.css(e), o = t.find("." + c[6]).outerHeight(), a === d.type[2] ? t.find("iframe").css({
                height: parseFloat(e.height) - r - o
            }) : n.css({
                height: parseFloat(e.height) - r - o - parseFloat(n.css("padding-top")) - parseFloat(n.css("padding-bottom"))
            }))
        }, g.min = function(t, e) {
            var i = m("#" + c[0] + t),
                n = i.find(c[1]).outerHeight() || 0,
                a = i.attr("minLeft") || 181 * d.minIndex + "px",
                r = i.css("position");
            d.record(i), d.minLeft[0] && (a = d.minLeft[0], d.minLeft.shift()), i.attr("position", r), g.style(t, {
                width: 180,
                height: n,
                left: a,
                top: u.height() - n,
                position: "fixed",
                overflow: "hidden"
            }, !0), i.find(".layui-layer-min").hide(), "page" === i.attr("type") && i.find(c[4]).hide(), d.rescollbar(t), i.attr("minLeft") || d.minIndex++, i.attr("minLeft", a)
        }, g.restore = function(t) {
            var e = m("#" + c[0] + t),
                i = e.attr("area").split(",");
            e.attr("type");
            g.style(t, {
                width: parseFloat(i[0]),
                height: parseFloat(i[1]),
                top: parseFloat(i[2]),
                left: parseFloat(i[3]),
                position: e.attr("position"),
                overflow: "visible"
            }, !0), e.find(".layui-layer-max").removeClass("layui-layer-maxmin"), e.find(".layui-layer-min").show(), "page" === e.attr("type") && e.find(c[4]).show(), d.rescollbar(t)
        }, g.full = function(e) {
            var i = m("#" + c[0] + e);
            d.record(i), c.html.attr("layer-full") || c.html.css("overflow", "hidden").attr("layer-full", e), clearTimeout(void 0), setTimeout(function() {
                var t = "fixed" === i.css("position");
                g.style(e, {
                    top: t ? 0 : u.scrollTop(),
                    left: t ? 0 : u.scrollLeft(),
                    width: u.width(),
                    height: u.height()
                }, !0), i.find(".layui-layer-min").hide()
            }, 100)
        }, g.title = function(t, e) {
            m("#" + c[0] + (e || g.index)).find(c[1]).html(t)
        }, g.close = function(a) {
            var r, t, o = m("#" + c[0] + a),
                s = o.attr("type");
            o[0] && (d.config.beforeClose && d.config.beforeClose(o), r = "layui-layer-wrap", t = function() {
                if (s === d.type[1] && "object" === o.attr("conType")) {
                    o.children(":not(." + c[5] + ")").remove();
                    for (var t = o.find("." + r), e = 0; e < 2; e++) t.unwrap();
                    t.css("display", t.data("display")).removeClass(r)
                } else {
                    if (s === d.type[2]) try {
                        var i = m("#" + c[4] + a)[0];
                        i.contentWindow.document.write(""), i.contentWindow.close(), o.find("." + c[5])[0].removeChild(i)
                    } catch (n) {}
                    o[0].innerHTML = "", o.remove()
                }
                "function" == typeof d.end[a] && d.end[a](), delete d.end[a]
            }, o.data("isOutAnim") && o.addClass("layer-anim layer-anim-close"), m("#layui-layer-moves, #layui-layer-shade" + a).remove(), 6 == g.ie && d.reselect(), d.rescollbar(a), o.attr("minLeft") && (d.minIndex--, d.minLeft.push(o.attr("minLeft"))), g.ie && g.ie < 10 || !o.data("isOutAnim") ? t() : setTimeout(function() {
                t()
            }, 200))
        }, g.closeAll = function(i) {
            m.each(m("." + c[0]), function() {
                var t = m(this),
                    e = i ? t.attr("type") === i : 1;
                e && g.close(t.attr("times"))
            })
        }, g.cache || {}),
        y = function(t) {
            return n.skin ? " " + n.skin + " " + n.skin + "-" + t : ""
        };
    g.prompt = function(i, n) {
        var t = "";
        "function" == typeof(i = i || {}) && (n = i), i.area && (t = 'style="width: ' + (e = i.area)[0] + "; height: " + e[1] + ';"', delete i.area);
        var a, e = 2 == i.formType ? '<textarea class="layui-layer-input"' + t + ">" + (i.value || "") + "</textarea>" : '<input type="' + (1 == i.formType ? "password" : "text") + '" class="layui-layer-input" value="' + (i.value || "") + '">',
            r = i.success;
        return delete i.success, g.open(m.extend({
            type: 1,
            btn: ["&#x786E;&#x5B9A;", "&#x53D6;&#x6D88;"],
            content: e,
            skin: "layui-layer-prompt" + y("prompt"),
            maxWidth: u.width(),
            success: function(t) {
                (a = t.find(".layui-layer-input")).focus(), "function" == typeof r && r(t)
            },
            resize: !1,
            yes: function(t) {
                var e = a.val();
                "" === e ? a.focus() : e.length > (i.maxlength || 500) ? g.tips("&#x6700;&#x591A;&#x8F93;&#x5165;" + (i.maxlength || 500) + "&#x4E2A;&#x5B57;&#x6570;", a, {
                    tips: 1
                }) : n && n(e, t, a)
            }
        }, i))
    }, g.tab = function(n) {
        var a = (n = n || {}).tab || {},
            r = "layui-this",
            o = n.success;
        return delete n.success, g.open(m.extend({
            type: 1,
            skin: "layui-layer-tab" + y("tab"),
            resize: !1,
            title: function() {
                var t = a.length,
                    e = 1,
                    i = "";
                if (0 < t)
                    for (i = '<span class="' + r + '">' + a[0].title + "</span>"; e < t; e++) i += "<span>" + a[e].title + "</span>";
                return i
            }(),
            content: '<ul class="layui-layer-tabmain">' + function() {
                var t = a.length,
                    e = 1,
                    i = "";
                if (0 < t)
                    for (i = '<li class="layui-layer-tabli ' + r + '">' + (a[0].content || "no content") + "</li>"; e < t; e++) i += '<li class="layui-layer-tabli">' + (a[e].content || "no  content") + "</li>";
                return i
            }() + "</ul>",
            success: function(t) {
                var e = t.find(".layui-layer-title").children(),
                    i = t.find(".layui-layer-tabmain").children();
                e.on("mousedown", function(t) {
                    t.stopPropagation ? t.stopPropagation() : t.cancelBubble = !0;
                    var t = m(this),
                        e = t.index();
                    t.addClass(r).siblings().removeClass(r), i.eq(e).show().siblings().hide(), "function" == typeof n.change && n.change(e)
                }), "function" == typeof o && o(t)
            }
        }, n))
    }, g.photos = function(i, t, n) {
        var a = {};
        if ((i = i || {}).photos) {
            var e = i.photos.constructor === Object,
                r = e ? i.photos : {},
                o = r.data || [],
                s = r.start || 0,
                l = (a.imgIndex = 1 + (0 | s), i.img = i.img || "img", i.success);
            if (delete i.success, e) {
                if (0 === o.length) return g.msg("&#x6CA1;&#x6709;&#x56FE;&#x7247;")
            } else {
                var u = m(i.photos),
                    d = function() {
                        o = [], u.find(i.img).each(function(t) {
                            var e = m(this);
                            e.attr("layer-index", t), o.push({
                                alt: e.attr("alt"),
                                pid: e.attr("layer-pid"),
                                src: e.attr("layer-src") || e.attr("src"),
                                thumb: e.attr("src")
                            })
                        })
                    };
                if (d(), 0 === o.length) return;
                if (t || u.on("click", i.img, function() {
                        var t = m(this).attr("layer-index");
                        g.photos(m.extend(i, {
                            photos: {
                                start: t,
                                data: o,
                                tab: i.tab
                            },
                            full: i.full
                        }), !0), d()
                    }), !t) return
            }
            a.imgprev = function(t) {
                a.imgIndex--, a.imgIndex < 1 && (a.imgIndex = o.length), a.tabimg(t)
            }, a.imgnext = function(t, e) {
                a.imgIndex++, a.imgIndex > o.length && (a.imgIndex = 1, e) || a.tabimg(t)
            }, a.keyup = function(t) {
                var e;
                a.end || (e = t.keyCode, t.preventDefault(), 37 === e ? a.imgprev(!0) : 39 === e ? a.imgnext(!0) : 27 === e && g.close(a.index))
            }, a.tabimg = function(t) {
                if (!(o.length <= 1)) return r.start = a.imgIndex - 1, g.close(a.index), g.photos(i, !0, t)
            }, a.event = function() {
                a.bigimg.hover(function() {
                    a.imgsee.show()
                }, function() {
                    a.imgsee.hide()
                }), a.bigimg.find(".layui-layer-imgprev").on("click", function(t) {
                    t.preventDefault(), a.imgprev()
                }), a.bigimg.find(".layui-layer-imgnext").on("click", function(t) {
                    t.preventDefault(), a.imgnext()
                }), m(document).on("keyup", a.keyup)
            }, a.loadi = g.load(1, {
                shade: !("shade" in i) && .9,
                scrollbar: !1
            });
            var e = o[s].src,
                c = function(t) {
                    var e;
                    g.close(a.loadi), a.index = g.open(m.extend({
                        type: 1,
                        id: "layui-layer-photos",
                        area: (t = [t.width, t.height], e = [m(p).width() - 100, m(p).height() - 100], !i.full && (e[0] < t[0] || e[1] < t[1]) && ((e = [t[0] / e[0], t[1] / e[1]])[1] < e[0] ? (t[0] = t[0] / e[0], t[1] = t[1] / e[0]) : e[0] < e[1] && (t[0] = t[0] / e[1], t[1] = t[1] / e[1])), [t[0] + "px", t[1] + "px"]),
                        title: !1,
                        shade: .9,
                        shadeClose: !0,
                        closeBtn: !1,
                        move: ".layui-layer-phimg img",
                        moveType: 1,
                        scrollbar: !1,
                        moveOut: !0,
                        isOutAnim: !1,
                        skin: "layui-layer-photos" + y("photos"),
                        content: '<div class="layui-layer-phimg"><img src="' + o[s].src + '" alt="' + (o[s].alt || "") + '" layer-pid="' + o[s].pid + '"><div class="layui-layer-imgsee">' + (1 < o.length ? '<span class="layui-layer-imguide"><a href="javascript:;" class="layui-layer-iconext layui-layer-imgprev"></a><a href="javascript:;" class="layui-layer-iconext layui-layer-imgnext"></a></span>' : "") + '<div class="layui-layer-imgbar" style="display:' + (n ? "block" : "") + '"><span class="layui-layer-imgtit"><a href="javascript:;">' + (o[s].alt || "") + "</a><em>" + a.imgIndex + "/" + o.length + "</em></span></div></div></div>",
                        success: function(t, e) {
                            a.bigimg = t.find(".layui-layer-phimg"), a.imgsee = t.find(".layui-layer-imguide,.layui-layer-imgbar"), a.event(t), i.tab && i.tab(o[s], t), "function" == typeof l && l(t)
                        },
                        end: function() {
                            a.end = !0, m(document).off("keyup", a.keyup)
                        }
                    }, i))
                },
                h = function() {
                    g.close(a.loadi), g.msg("&#x5F53;&#x524D;&#x56FE;&#x7247;&#x5730;&#x5740;&#x5F02;&#x5E38;<br>&#x662F;&#x5426;&#x7EE7;&#x7EED;&#x67E5;&#x770B;&#x4E0B;&#x4E00;&#x5F20;&#xFF1F;", {
                        time: 3e4,
                        btn: ["&#x4E0B;&#x4E00;&#x5F20;", "&#x4E0D;&#x770B;&#x4E86;"],
                        yes: function() {
                            1 < o.length && a.imgnext(!0, !0)
                        }
                    })
                },
                f = new Image;
            (f.src = e, f.complete) ? c(f): (f.onload = function() {
                f.onload = null, c(f)
            }, f.onerror = function(t) {
                f.onerror = null, h(t)
            })
        }
    }, d.run = function(t) {
        u = (m = t)(p), c.html = m("html"), g.open = function(t) {
            return new e(t).index
        }
    }, p.layui && layui.define ? (g.ready(), layui.define("jquery", function(t) {
        g.path = layui.cache.dir, d.run(layui.$), t("layer", p.layer = g)
    })) : "function" == typeof define && define.amd ? define(["jquery"], function() {
        return d.run(p.jQuery), g
    }) : (d.run(p.jQuery), g.ready())
}(window), ! function() {
    var f = function(t, e) {
            return "string" == typeof e ? d(e, {
                filename: t
            }) : i(t, e)
        },
        s = (f.version = "3.0.0", f.config = function(t, e) {
            s[t] = e
        }, f.defaults = {
            openTag: "<%",
            closeTag: "%>",
            escape: !0,
            cache: !0,
            compress: !1,
            parser: null
        }),
        l = f.cache = {},
        i = (f.render = function(t, e) {
            return d(t, e)
        }, f.renderFile = function(t, e) {
            t = f.get(t) || u({
                filename: t,
                name: "Render Error",
                message: "Template not found"
            });
            return e ? t(e) : t
        }),
        n = (f.get = function(t) {
            var e, i;
            return l[t] ? i = l[t] : "object" == typeof document && (e = document.getElementById(t)) && (e = (e.value || e.innerHTML).replace(/^\s*|\s*$/g, ""), i = d(e, {
                filename: t
            })), i
        }, function(t, e) {
            return "string" != typeof t && ("number" == (e = typeof t) ? t += "" : t = "function" == e ? n(t.call(t)) : ""), t
        }),
        e = {
            "<": "&#60;",
            ">": "&#62;",
            '"': "&#34;",
            "'": "&#39;",
            "&": "&#38;"
        },
        a = function(t) {
            return e[t]
        },
        r = Array.isArray || function(t) {
            return "[object Array]" === {}.toString.call(t)
        },
        b = f.utils = {
            $helpers: {},
            $include: i,
            $string: n,
            $escape: function(t) {
                return n(t).replace(/&(?![\w#]+;)|[<>"']/g, a)
            },
            $each: function(t, e) {
                var i, n;
                if (r(t))
                    for (i = 0, n = t.length; i < n; i++) e.call(t, t[i], i, t);
                else
                    for (i in t) e.call(t, t[i], i)
            }
        },
        x = (f.helper = function(t, e) {
            x[t] = e
        }, f.helpers = b.$helpers),
        u = (f.onerror = function(t) {
            var e, i = "Template Error\n\n";
            for (e in t) i += "<" + e + ">\n" + t[e] + "\n\n";
            "object" == typeof console && console.error(i)
        }, function(t) {
            return f.onerror(t),
                function() {
                    return "{Template Error}"
                }
        }),
        d = f.compile = function(e, i) {
            for (var t in i = i || {}, s) i[t] === undefined && (i[t] = s[t]);
            var n = i.filename;
            try {
                var a = c(e, i)
            } catch (o) {
                return o.filename = n || "anonymous", o.name = "Syntax Error", u(o)
            }

            function r(t) {
                try {
                    return new a(t, n) + ""
                } catch (o) {
                    return i.debug ? u(o)() : (i.debug = !0, d(e, i)(t))
                }
            }
            return r.prototype = a.prototype, r.toString = function() {
                return a.toString()
            }, n && i.cache && (l[n] = r), r
        },
        w = b.$each,
        S = /\/\*[\w\W]*?\*\/|\/\/[^\n]*\n|\/\/[^\n]*$|"(?:[^"\\]|\\[\w\W])*"|'(?:[^'\\]|\\[\w\W])*'|\s*\.\s*[$\w\.]+/g,
        M = /[^\w$]+/g,
        C = new RegExp(["\\b" + "break,case,catch,continue,debugger,default,delete,do,else,false,finally,for,function,if,in,instanceof,new,null,return,switch,this,throw,true,try,typeof,var,void,while,with,abstract,boolean,byte,char,class,const,double,enum,export,extends,final,float,goto,implements,import,int,interface,long,native,package,private,protected,public,short,static,super,synchronized,throws,transient,volatile,arguments,let,yield,undefined".replace(/,/g, "\\b|\\b") + "\\b"].join("|"), "g"),
        D = /^\d[^,]*|,\d[^,]*/g,
        k = /^,+|,+$/g,
        T = /^$|,+/;

    function R(t) {
        return "'" + t.replace(/('|\\)/g, "\\$1").replace(/\r/g, "\\r").replace(/\n/g, "\\n") + "'"
    }

    function c(t, n) {
        var a = n.debug,
            e = n.openTag,
            r = n.closeTag,
            o = n.parser,
            i = n.compress,
            s = n.escape,
            l = 1,
            u = {
                $data: 1,
                $filename: 1,
                $utils: 1,
                $helpers: 1,
                $out: 1,
                $line: 1
            },
            d = "".trim,
            c = d ? ["$out='';", "$out+=", ";", "$out"] : ["$out=[];", "$out.push(", ");", "$out.join('')"],
            d = d ? "$out+=text;return $out;" : "$out.push(text);",
            h = "function(){var text=''.concat.apply('',arguments);" + d + "}",
            f = "function(filename,data){data=data||$data;var text=$utils.$include(filename,data,$filename);" + d + "}",
            p = "'use strict';var $utils=this,$helpers=$utils.$helpers," + (a ? "$line=0," : ""),
            m = c[0],
            d = "return new String(" + c[3] + ");",
            e = (w(t.split(e), function(t) {
                var e = (t = t.split(r))[0],
                    i = t[1];
                1 === t.length ? m += y(e) : (m += function(t) {
                    var e = l;
                    o ? t = o(t, n) : a && (t = t.replace(/\n/g, function() {
                        return "$line=" + ++l + ";"
                    }));
                    {
                        var i;
                        0 === t.indexOf("=") && (i = s && !/^=[=#]/.test(t), t = t.replace(/^=[=#]?|[\s;]*$/g, ""), i ? (i = t.replace(/\s*\([^\)]+\)/, ""), b[i] || /^(include|print)$/.test(i) || (t = "$escape(" + t + ")")) : t = "$string(" + t + ")", t = c[1] + t + c[2])
                    }
                    a && (t = "$line=" + e + ";" + t);
                    return w(function(t) {
                        return t.replace(S, "").replace(M, ",").replace(C, "").replace(D, "").replace(k, "").split(T)
                    }(t), function(t) {
                        var e;
                        t && !u[t] && (e = "print" === t ? h : "include" === t ? f : b[t] ? "$utils." + t : x[t] ? "$helpers." + t : "$data." + t, p += t + "=" + e + ",", u[t] = !0)
                    }), t + "\n"
                }(e), i && (m += y(i)))
            }), p + m + d);
        a && (e = "try{" + e + "}catch(e){throw {filename:$filename,name:'Render Error',message:e.message,line:$line,source:" + R(t) + ".split(/\\n/)[$line-1].replace(/^\\s+/,'')};}");
        try {
            var g = new Function("$data", "$filename", e);
            return g.prototype = b, g
        } catch (v) {
            throw v.temp = "function anonymous($data,$filename) {" + e + "}", v
        }

        function y(t) {
            return l += t.split(/\n/).length - 1, t = (t = i ? t.replace(/\s+/g, " ").replace(/<!--[\w\W]*?-->/g, "") : t) && c[1] + R(t) + c[2] + "\n"
        }
    }
    s.openTag = "{{", s.closeTag = "}}";
    s.parser = function(t, e) {
        var i, n, a, r = (t = t.replace(/^\s/, "")).split(" "),
            o = r.shift(),
            s = r.join(" ");
        switch (o) {
            case "if":
                t = "if(" + s + "){";
                break;
            case "else":
                t = "}else" + (r = "if" === r.shift() ? " if(" + r.join(" ") + ")" : "") + "{";
                break;
            case "/if":
                t = "}";
                break;
            case "each":
                var l = r[0] || "$data";
                t = "$each(" + (l = "as" !== (r[1] || "as") ? "[]" : l) + ",function(" + ((r[2] || "$value") + "," + (r[3] || "$index")) + "){";
                break;
            case "/each":
                t = "});";
                break;
            case "echo":
                t = "print(" + s + ");";
                break;
            case "print":
            case "include":
                t = o + "(" + r.join(",") + ");";
                break;
            case "var":
                t = "var " + s + ";";
                break;
            default:
                if (/^\s*\|\s*[\w\$]/.test(s)) {
                    for (var l = !0, u = (0 === t.indexOf("#") && (t = t.substr(1), l = !1), 0), d = t.split("|"), c = d.length, h = d[u++]; u < c; u++) i = h, n = d[u], a = void 0, n = n.split(":"), a = n.shift(), n = n.join(":") || "", h = "$helpers." + a + "(" + i + (n = n && ", " + n) + ")";
                    t = (l ? "=" : "=#") + h
                } else t = f.helpers[o] ? "=#" + o + "(" + r.join(",") + ");" : "=" + t
        }
        return t
    }, "function" == typeof define ? define(function() {
        return f
    }) : "undefined" != typeof exports ? module.exports = f : this.template = f
}(), ! function(a, i) {
    var t, n, r, e, o, s, l, u = "hashchange",
        d = document,
        c = a.event.special,
        h = d.documentMode,
        f = "on" + u in i && (void 0 === h || 7 < h);

    function p(t) {
        return "#" + (t = t || location.href).replace(/^[^#]*#?(.*)$/, "$1")
    }

    function m() {
        var t = p(),
            e = l(o);
        t !== o ? (s(o = t, e), a(i).trigger(u)) : e !== o && (location.href = location.href.replace(/#.*/, "") + e), n = setTimeout(m, a.fn[u].delay)
    }
    a.fn[u] = function(t) {
            return t ? this.bind(u, t) : this.trigger(u)
        }, a.fn[u].delay = 50, c[u] = a.extend(c[u], {
            setup: function() {
                if (f) return !1;
                a(t.start)
            },
            teardown: function() {
                if (f) return !1;
                a(t.stop)
            }
        }), h = {}, o = p(), l = s = c = function(t) {
            return t
        }, h.start = function() {
            n || m()
        }, h.stop = function() {
            n && clearTimeout(n), n = void 0
        },
        function() {
            for (var t = 3, e = document.createElement("div"), i = e.getElementsByTagName("i"); e.innerHTML = "\x3c!--[if gt IE " + ++t + "]><i></i><![endif]--\x3e", i[0];);
            return 4 < t ? t : void 0
        }() && !f && (h.start = function() {
            r || (e = (e = a.fn[u].src) && e + p(), r = a('<iframe tabindex="-1" title="empty"/>').hide().one("load", function() {
                e || s(p()), m()
            }).attr("src", e || "javascript:0").insertAfter("body")[0].contentWindow, d.onpropertychange = function() {
                try {
                    "title" === event.propertyName && (r.document.title = d.title)
                } catch (t) {}
            })
        }, h.stop = c, l = function() {
            return p(r.location.href)
        }, s = function(t, e) {
            var i = r.document,
                n = a.fn[u].domain;
            t !== e && (i.title = d.title, i.open(), n && i.write('<script>document.domain="' + n + '"<\/script>'), i.close(), r.location.hash = t)
        }), t = h
}(jQuery, this), ! function(t) {
    "function" == typeof define && define.amd ? define(["jquery"], t) : "object" == typeof module && module.exports ? module.exports = t(require("jquery")) : t(jQuery)
}(function(d) {
    d.extend(d.fn, {
        validate: function(t) {
            var n;
            if (this.length) return (n = d.data(this[0], "validator")) || (this.attr("novalidate", "novalidate"), n = new d.validator(t, this[0]), d.data(this[0], "validator", n), n.settings.onsubmit && (this.on("click.validate", ":submit", function(t) {
                n.submitButton = t.currentTarget, d(this).hasClass("cancel") && (n.cancelSubmit = !0), d(this).attr("formnovalidate") !== undefined && (n.cancelSubmit = !0)
            }), this.on("submit.validate", function(i) {
                function t() {
                    var t, e;
                    return n.submitButton && (n.settings.submitHandler || n.formSubmitted) && (t = d("<input type='hidden'/>").attr("name", n.submitButton.name).val(d(n.submitButton).val()).appendTo(n.currentForm)), !(n.settings.submitHandler && !n.settings.debug) || (e = n.settings.submitHandler.call(n, n.currentForm, i), t && t.remove(), e !== undefined && e)
                }
                return n.settings.debug && i.preventDefault(), n.cancelSubmit ? (n.cancelSubmit = !1, t()) : n.form() ? n.pendingRequest ? !(n.formSubmitted = !0) : t() : (n.focusInvalid(), !1)
            }))), n;
            t && t.debug && window.console && console.warn("Nothing selected, can't validate, returning nothing.")
        },
        valid: function() {
            var t, e, i;
            return d(this[0]).is("form") ? t = this.validate().form() : (i = [], t = !0, e = d(this[0].form).validate(), this.each(function() {
                (t = e.element(this) && t) || (i = i.concat(e.errorList))
            }), e.errorList = i), t
        },
        rules: function(t, e) {
            var i, n, a, r, o, s = this[0],
                l = void 0 !== this.attr("contenteditable") && "false" !== this.attr("contenteditable");
            if (null != s && (!s.form && l && (s.form = this.closest("form")[0], s.name = this.attr("name")), null != s.form)) {
                if (t) switch (n = (i = d.data(s.form, "validator").settings).rules, a = d.validator.staticRules(s), t) {
                    case "add":
                        d.extend(a, d.validator.normalizeRule(e)), delete a.messages, n[s.name] = a, e.messages && (i.messages[s.name] = d.extend(i.messages[s.name], e.messages));
                        break;
                    case "remove":
                        return e ? (o = {}, d.each(e.split(/\s/), function(t, e) {
                            o[e] = a[e], delete a[e]
                        }), o) : (delete n[s.name], a)
                }
                return (l = d.validator.normalizeRules(d.extend({}, d.validator.classRules(s), d.validator.attributeRules(s), d.validator.dataRules(s), d.validator.staticRules(s)), s)).required && (r = l.required, delete l.required, l = d.extend({
                    required: r
                }, l)), l.remote && (r = l.remote, delete l.remote, l = d.extend(l, {
                    remote: r
                })), l
            }
        }
    }), d.extend(d.expr.pseudos || d.expr[":"], {
        blank: function(t) {
            return !d.trim("" + d(t).val())
        },
        filled: function(t) {
            t = d(t).val();
            return null !== t && !!d.trim("" + t)
        },
        unchecked: function(t) {
            return !d(t).prop("checked")
        }
    }), d.validator = function(t, e) {
        this.settings = d.extend(!0, {}, d.validator.defaults, t), this.currentForm = e, this.init()
    }, d.validator.format = function(i, t) {
        return 1 === arguments.length ? function() {
            var t = d.makeArray(arguments);
            return t.unshift(i), d.validator.format.apply(this, t)
        } : (t !== undefined && ((t = 2 < arguments.length && t.constructor !== Array ? d.makeArray(arguments).slice(1) : t).constructor !== Array && (t = [t]), d.each(t, function(t, e) {
            i = i.replace(new RegExp("\\{" + t + "\\}", "g"), function() {
                return e
            })
        })), i)
    }, d.extend(d.validator, {
        defaults: {
            messages: {},
            groups: {},
            rules: {},
            errorClass: "error",
            pendingClass: "pending",
            validClass: "valid",
            errorElement: "label",
            focusCleanup: !1,
            focusInvalid: !0,
            errorContainer: d([]),
            errorLabelContainer: d([]),
            onsubmit: !0,
            ignore: ":hidden",
            ignoreTitle: !1,
            onfocusin: function(t) {
                this.lastActive = t, this.settings.focusCleanup && (this.settings.unhighlight && this.settings.unhighlight.call(this, t, this.settings.errorClass, this.settings.validClass), this.hideThese(this.errorsFor(t)))
            },
            onfocusout: function(t) {
                this.checkable(t) || !(t.name in this.submitted) && this.optional(t) || this.element(t)
            },
            onkeyup: function(t, e) {
                9 === e.which && "" === this.elementValue(t) || -1 !== d.inArray(e.keyCode, [16, 17, 18, 20, 35, 36, 37, 38, 39, 40, 45, 144, 225]) || (t.name in this.submitted || t.name in this.invalid) && this.element(t)
            },
            onclick: function(t) {
                t.name in this.submitted ? this.element(t) : t.parentNode.name in this.submitted && this.element(t.parentNode)
            },
            highlight: function(t, e, i) {
                ("radio" === t.type ? this.findByName(t.name) : d(t)).addClass(e).removeClass(i)
            },
            unhighlight: function(t, e, i) {
                ("radio" === t.type ? this.findByName(t.name) : d(t)).removeClass(e).addClass(i)
            }
        },
        setDefaults: function(t) {
            d.extend(d.validator.defaults, t)
        },
        messages: {
            required: "这是必填字段",
            remote: "请修正此字段",
            email: "请输入有效的电子邮件地址",
            url: "请输入有效的网址",
            date: "请输入有效的日期",
            dateISO: "请输入有效的日期 (YYYY-MM-DD)",
            number: "请输入有效的数字",
            digits: "请输入非负整数",
            creditcard: "请输入有效的信用卡号码",
            equalTo: "你的输入不相同",
            extension: "请输入有效的后缀",
            maxlength: d.validator.format("最多可以输入 {0} 个字符"),
            minlength: d.validator.format("最少要输入 {0} 个字符"),
            rangelength: d.validator.format("请输入长度在 {0} 到 {1} 之间的字符串"),
            range: d.validator.format("请输入范围在 {0} 到 {1} 之间的数值"),
            step: d.validator.format("请输入 {0} 的整数倍值"),
            max: d.validator.format("请输入不大于 {0} 的数值"),
            min: d.validator.format("请输入不小于 {0} 的数值")
        },
        autoCreateRanges: !1,
        prototype: {
            init: function() {
                this.labelContainer = d(this.settings.errorLabelContainer), this.errorContext = this.labelContainer.length && this.labelContainer || d(this.currentForm), this.containers = d(this.settings.errorContainer).add(this.settings.errorLabelContainer), this.submitted = {}, this.valueCache = {}, this.pendingRequest = 0, this.pending = {}, this.invalid = {}, this.reset();
                var i, a = this.currentForm,
                    n = this.groups = {};

                function t(t) {
                    var e, i, n = void 0 !== d(this).attr("contenteditable") && "false" !== d(this).attr("contenteditable");
                    !this.form && n && (this.form = d(this).closest("form")[0], this.name = d(this).attr("name")), a === this.form && (n = d.data(this.form, "validator"), e = "on" + t.type.replace(/^validate/, ""), (i = n.settings)[e]) && !d(this).is(i.ignore) && i[e].call(n, this, t)
                }
                d.each(this.settings.groups, function(i, t) {
                    "string" == typeof t && (t = t.split(/\s/)), d.each(t, function(t, e) {
                        n[e] = i
                    })
                }), i = this.settings.rules, d.each(i, function(t, e) {
                    i[t] = d.validator.normalizeRule(e)
                }), d(this.currentForm).on("focusin.validate focusout.validate keyup.validate", ":text, [type='password'], [type='file'], select, textarea, [type='number'], [type='search'], [type='tel'], [type='url'], [type='email'], [type='datetime'], [type='date'], [type='month'], [type='week'], [type='time'], [type='datetime-local'], [type='range'], [type='color'], [type='radio'], [type='checkbox'], [contenteditable], [type='button']", t).on("click.validate", "select, option, [type='radio'], [type='checkbox']", t), this.settings.invalidHandler && d(this.currentForm).on("invalid-form.validate", this.settings.invalidHandler)
            },
            form: function() {
                return this.checkForm(), d.extend(this.submitted, this.errorMap), this.invalid = d.extend({}, this.errorMap), this.valid() || d(this.currentForm).triggerHandler("invalid-form", [this]), this.showErrors(), this.valid()
            },
            checkForm: function() {
                this.prepareForm();
                for (var t = 0, e = this.currentElements = this.elements(); e[t]; t++) this.check(e[t]);
                return this.valid()
            },
            element: function(t) {
                var e, i, n = this.clean(t),
                    a = this.validationTargetFor(n),
                    r = this,
                    o = !0;
                return a === undefined ? delete this.invalid[n.name] : (this.prepareElement(a), this.currentElements = d(a), (i = this.groups[a.name]) && d.each(this.groups, function(t, e) {
                    e === i && t !== a.name && (n = r.validationTargetFor(r.clean(r.findByName(t)))) && n.name in r.invalid && (r.currentElements.push(n), o = r.check(n) && o)
                }), e = !1 !== this.check(a), o = o && e, this.invalid[a.name] = !e, this.numberOfInvalids() || (this.toHide = this.toHide.add(this.containers)), this.showErrors(), d(t).attr("aria-invalid", !e)), o
            },
            showErrors: function(e) {
                var i;
                e && (d.extend((i = this).errorMap, e), this.errorList = d.map(this.errorMap, function(t, e) {
                    return {
                        message: t,
                        element: i.findByName(e)[0]
                    }
                }), this.successList = d.grep(this.successList, function(t) {
                    return !(t.name in e)
                })), this.settings.showErrors ? this.settings.showErrors.call(this, this.errorMap, this.errorList) : this.defaultShowErrors()
            },
            resetForm: function() {
                d.fn.resetForm && d(this.currentForm).resetForm(), this.invalid = {}, this.submitted = {}, this.prepareForm(), this.hideErrors();
                var t = this.elements().removeData("previousValue").removeAttr("aria-invalid");
                this.resetElements(t)
            },
            resetElements: function(t) {
                var e;
                if (this.settings.unhighlight)
                    for (e = 0; t[e]; e++) this.settings.unhighlight.call(this, t[e], this.settings.errorClass, ""), this.findByName(t[e].name).removeClass(this.settings.validClass);
                else t.removeClass(this.settings.errorClass).removeClass(this.settings.validClass)
            },
            numberOfInvalids: function() {
                return this.objectLength(this.invalid)
            },
            objectLength: function(t) {
                var e, i = 0;
                for (e in t) t[e] !== undefined && null !== t[e] && !1 !== t[e] && i++;
                return i
            },
            hideErrors: function() {
                this.hideThese(this.toHide)
            },
            hideThese: function(t) {
                t.not(this.containers).text(""), this.addWrapper(t).hide()
            },
            valid: function() {
                return 0 === this.size()
            },
            size: function() {
                return this.errorList.length
            },
            focusInvalid: function() {
                if (this.settings.focusInvalid) try {
                    d(this.findLastActive() || this.errorList.length && this.errorList[0].element || []).filter(":visible").trigger("focus").trigger("focusin")
                } catch (t) {}
            },
            findLastActive: function() {
                var e = this.lastActive;
                return e && 1 === d.grep(this.errorList, function(t) {
                    return t.element.name === e.name
                }).length && e
            },
            elements: function() {
                var i = this,
                    n = {};
                return d(this.currentForm).find("input, select, textarea, [contenteditable]").not(":submit, :reset, :image, :disabled").not(this.settings.ignore).filter(function() {
                    var t = this.id || this.name || d(this).attr("name"),
                        e = void 0 !== d(this).attr("contenteditable") && "false" !== d(this).attr("contenteditable");
                    return !t && i.settings.debug && window.console && console.error("%o has no name assigned", this), e && (this.form = d(this).closest("form")[0], this.name = t), this.form === i.currentForm && !(t in n || !i.objectLength(d(this).rules())) && (n[t] = !0)
                })
            },
            clean: function(t) {
                return d(t)[0]
            },
            errors: function() {
                var t = this.settings.errorClass.split(" ").join(".");
                return d(this.settings.errorElement + "." + t, this.errorContext)
            },
            resetInternals: function() {
                this.successList = [], this.errorList = [], this.errorMap = {}, this.toShow = d([]), this.toHide = d([])
            },
            reset: function() {
                this.resetInternals(), this.currentElements = d([])
            },
            prepareForm: function() {
                this.reset(), this.toHide = this.errors().add(this.containers)
            },
            prepareElement: function(t) {
                this.reset(), this.toHide = this.errorsFor(t)
            },
            elementValue: function(t) {
                var e = d(t),
                    i = t.type,
                    n = void 0 !== e.attr("contenteditable") && "false" !== e.attr("contenteditable");
                return "radio" === i || "checkbox" === i ? this.findByName(t.name).filter(":checked").val() : "number" === i && "undefined" != typeof t.validity ? t.validity.badInput ? "NaN" : e.val() : (t = n ? e.text() : e.val(), "file" === i ? "C:\\fakepath\\" === t.substr(0, 12) ? t.substr(12) : 0 <= (n = t.lastIndexOf("/")) || 0 <= (n = t.lastIndexOf("\\")) ? t.substr(n + 1) : t : "string" == typeof t ? t.replace(/\r/g, "") : t)
            },
            check: function(t) {
                t = this.validationTargetFor(this.clean(t));
                var e, i, n, a, r = d(t).rules(),
                    o = d.map(r, function(t, e) {
                        return e
                    }).length,
                    s = !1,
                    l = this.elementValue(t);
                for (i in "function" == typeof r.normalizer ? a = r.normalizer : "function" == typeof this.settings.normalizer && (a = this.settings.normalizer), a && (l = a.call(t, l), delete r.normalizer), r) {
                    n = {
                        method: i,
                        parameters: r[i]
                    };
                    try {
                        if ("dependency-mismatch" === (e = d.validator.methods[i].call(this, l, t, n.parameters)) && 1 === o) s = !0;
                        else {
                            if (s = !1, "pending" === e) return void(this.toHide = this.toHide.not(this.errorsFor(t)));
                            if (!e) return this.formatAndAdd(t, n), !1
                        }
                    } catch (u) {
                        throw this.settings.debug && window.console && console.log("Exception occurred when checking element " + t.id + ", check the '" + n.method + "' method.", u), u instanceof TypeError && (u.message += ".  Exception occurred when checking element " + t.id + ", check the '" + n.method + "' method."), u
                    }
                }
                if (!s) return this.objectLength(r) && this.successList.push(t), !0
            },
            customDataMessage: function(t, e) {
                return d(t).data("msg" + e.charAt(0).toUpperCase() + e.substring(1).toLowerCase()) || d(t).data("msg")
            },
            customMessage: function(t, e) {
                t = this.settings.messages[t];
                return t && (t.constructor === String ? t : t[e])
            },
            findDefined: function() {
                for (var t = 0; t < arguments.length; t++)
                    if (arguments[t] !== undefined) return arguments[t];
                return undefined
            },
            defaultMessage: function(t, e) {
                var i = this.findDefined(this.customMessage(t.name, (e = "string" == typeof e ? {
                        method: e
                    } : e).method), this.customDataMessage(t, e.method), !this.settings.ignoreTitle && t.title || undefined, d.validator.messages[e.method], "<strong>Warning: No message defined for " + t.name + "</strong>"),
                    n = /\$?\{(\d+)\}/g;
                return "function" == typeof i ? i = i.call(this, e.parameters, t) : n.test(i) && (i = d.validator.format(i.replace(n, "{$1}"), e.parameters)), i
            },
            formatAndAdd: function(t, e) {
                var i = this.defaultMessage(t, e);
                this.errorList.push({
                    message: i,
                    element: t,
                    method: e.method
                }), this.errorMap[t.name] = i, this.submitted[t.name] = i
            },
            addWrapper: function(t) {
                return t = this.settings.wrapper ? t.add(t.parent(this.settings.wrapper)) : t
            },
            defaultShowErrors: function() {
                for (var t, e, i = 0; this.errorList[i]; i++) e = this.errorList[i], this.settings.highlight && this.settings.highlight.call(this, e.element, this.settings.errorClass, this.settings.validClass), this.showLabel(e.element, e.message);
                if (this.errorList.length && (this.toShow = this.toShow.add(this.containers)), this.settings.success)
                    for (i = 0; this.successList[i]; i++) this.showLabel(this.successList[i]);
                if (this.settings.unhighlight)
                    for (i = 0, t = this.validElements(); t[i]; i++) this.settings.unhighlight.call(this, t[i], this.settings.errorClass, this.settings.validClass);
                this.toHide = this.toHide.not(this.toShow), this.hideErrors(), this.addWrapper(this.toShow).show()
            },
            validElements: function() {
                return this.currentElements.not(this.invalidElements())
            },
            invalidElements: function() {
                return d(this.errorList).map(function() {
                    return this.element
                })
            },
            showLabel: function(t, e) {
                var i, n, a, r = this.errorsFor(t),
                    o = this.idOrName(t),
                    s = d(t).attr("aria-describedby");
                r.length ? (r.removeClass(this.settings.validClass).addClass(this.settings.errorClass), r.html(e)) : (n = r = d("<" + this.settings.errorElement + ">").attr("id", o + "-error").addClass(this.settings.errorClass).html(e || ""), this.settings.wrapper && (n = r.hide().show().wrap("<" + this.settings.wrapper + "/>").parent()), this.labelContainer.length ? this.labelContainer.append(n) : this.settings.errorPlacement ? this.settings.errorPlacement.call(this, n, d(t)) : n.insertAfter(t), r.is("label") ? r.attr("for", o) : 0 === r.parents("label[for='" + this.escapeCssMeta(o) + "']").length && (n = r.attr("id"), s ? s.match(new RegExp("\\b" + this.escapeCssMeta(n) + "\\b")) || (s += " " + n) : s = n, d(t).attr("aria-describedby", s), i = this.groups[t.name]) && d.each((a = this).groups, function(t, e) {
                    e === i && d("[name='" + a.escapeCssMeta(t) + "']", a.currentForm).attr("aria-describedby", r.attr("id"))
                })), !e && this.settings.success && (r.text(""), "string" == typeof this.settings.success ? r.addClass(this.settings.success) : this.settings.success(r, t)), this.toShow = this.toShow.add(r)
            },
            errorsFor: function(t) {
                var e = this.escapeCssMeta(this.idOrName(t)),
                    t = d(t).attr("aria-describedby"),
                    e = "label[for='" + e + "'], label[for='" + e + "'] *";
                return t && (e = e + ", #" + this.escapeCssMeta(t).replace(/\s+/g, ", #")), this.errors().filter(e)
            },
            escapeCssMeta: function(t) {
                return t.replace(/([\\!"#$%&'()*+,./:;<=>?@\[\]^`{|}~])/g, "\\$1")
            },
            idOrName: function(t) {
                return this.groups[t.name] || !this.checkable(t) && t.id || t.name
            },
            validationTargetFor: function(t) {
                return this.checkable(t) && (t = this.findByName(t.name)), d(t).not(this.settings.ignore)[0]
            },
            checkable: function(t) {
                return /radio|checkbox/i.test(t.type)
            },
            findByName: function(t) {
                return d(this.currentForm).find("[name='" + this.escapeCssMeta(t) + "']")
            },
            getLength: function(t, e) {
                switch (e.nodeName.toLowerCase()) {
                    case "select":
                        return d("option:selected", e).length;
                    case "input":
                        if (this.checkable(e)) return this.findByName(e.name).filter(":checked").length
                }
                return t.length
            },
            depend: function(t, e) {
                return !this.dependTypes[typeof t] || this.dependTypes[typeof t](t, e)
            },
            dependTypes: {
                "boolean": function(t) {
                    return t
                },
                string: function(t, e) {
                    return !!d(t, e.form).length
                },
                "function": function(t, e) {
                    return t(e)
                }
            },
            optional: function(t) {
                var e = this.elementValue(t);
                return !d.validator.methods.required.call(this, e, t) && "dependency-mismatch"
            },
            startRequest: function(t) {
                this.pending[t.name] || (this.pendingRequest++, d(t).addClass(this.settings.pendingClass), this.pending[t.name] = !0)
            },
            stopRequest: function(t, e) {
                this.pendingRequest--, this.pendingRequest < 0 && (this.pendingRequest = 0), delete this.pending[t.name], d(t).removeClass(this.settings.pendingClass), e && 0 === this.pendingRequest && this.formSubmitted && this.form() ? (d(this.currentForm).submit(), this.submitButton && d("input:hidden[name='" + this.submitButton.name + "']", this.currentForm).remove(), this.formSubmitted = !1) : !e && 0 === this.pendingRequest && this.formSubmitted && (d(this.currentForm).triggerHandler("invalid-form", [this]), this.formSubmitted = !1)
            },
            previousValue: function(t, e) {
                return e = "string" == typeof e && e || "remote", d.data(t, "previousValue") || d.data(t, "previousValue", {
                    old: null,
                    valid: !0,
                    message: this.defaultMessage(t, {
                        method: e
                    })
                })
            },
            destroy: function() {
                this.resetForm(), d(this.currentForm).off(".validate").removeData("validator").find(".validate-equalTo-blur").off(".validate-equalTo").removeClass("validate-equalTo-blur").find(".validate-lessThan-blur").off(".validate-lessThan").removeClass("validate-lessThan-blur").find(".validate-lessThanEqual-blur").off(".validate-lessThanEqual").removeClass("validate-lessThanEqual-blur").find(".validate-greaterThanEqual-blur").off(".validate-greaterThanEqual").removeClass("validate-greaterThanEqual-blur").find(".validate-greaterThan-blur").off(".validate-greaterThan").removeClass("validate-greaterThan-blur")
            }
        },
        classRuleSettings: {
            required: {
                required: !0
            },
            email: {
                email: !0
            },
            url: {
                url: !0
            },
            date: {
                date: !0
            },
            dateISO: {
                dateISO: !0
            },
            number: {
                number: !0
            },
            digits: {
                digits: !0
            },
            creditcard: {
                creditcard: !0
            }
        },
        addClassRules: function(t, e) {
            t.constructor === String ? this.classRuleSettings[t] = e : d.extend(this.classRuleSettings, t)
        },
        classRules: function(t) {
            var e = {},
                t = d(t).attr("class");
            return t && d.each(t.split(" "), function() {
                this in d.validator.classRuleSettings && d.extend(e, d.validator.classRuleSettings[this])
            }), e
        },
        normalizeAttributeRule: function(t, e, i, n) {
            (n = /min|max|step/.test(i) && (null === e || /number|range|text/.test(e)) && (n = Number(n), isNaN(n)) ? undefined : n) || 0 === n ? t[i] = n : e === i && "range" !== e && (t[i] = !0)
        },
        attributeRules: function(t) {
            var e, i, n = {},
                a = d(t),
                r = t.getAttribute("type");
            for (e in d.validator.methods) i = "required" === e ? !!(i = "" === (i = t.getAttribute(e)) ? !0 : i) : a.attr(e), this.normalizeAttributeRule(n, r, e, i);
            return n.maxlength && /-1|2147483647|524288/.test(n.maxlength) && delete n.maxlength, n
        },
        dataRules: function(t) {
            var e, i, n = {},
                a = d(t),
                r = t.getAttribute("type");
            for (e in d.validator.methods) "" === (i = a.data("rule" + e.charAt(0).toUpperCase() + e.substring(1).toLowerCase())) && (i = !0), this.normalizeAttributeRule(n, r, e, i);
            return n
        },
        staticRules: function(t) {
            var e = {},
                i = d.data(t.form, "validator");
            return e = i.settings.rules ? d.validator.normalizeRule(i.settings.rules[t.name]) || {} : e
        },
        normalizeRules: function(n, a) {
            return d.each(n, function(t, e) {
                if (!1 === e) delete n[t];
                else if (e.param || e.depends) {
                    var i = !0;
                    switch (typeof e.depends) {
                        case "string":
                            i = !!d(e.depends, a.form).length;
                            break;
                        case "function":
                            i = e.depends.call(a, a)
                    }
                    i ? n[t] = e.param === undefined || e.param : (d.data(a.form, "validator").resetElements(d(a)), delete n[t])
                }
            }), d.each(n, function(t, e) {
                n[t] = d.isFunction(e) && "normalizer" !== t ? e(a) : e
            }), d.each(["minlength", "maxlength"], function() {
                n[this] && (n[this] = Number(n[this]))
            }), d.each(["rangelength", "range"], function() {
                var t;
                n[this] && (d.isArray(n[this]) ? n[this] = [Number(n[this][0]), Number(n[this][1])] : "string" == typeof n[this] && (t = n[this].replace(/[\[\]]/g, "").split(/[\s,]+/), n[this] = [Number(t[0]), Number(t[1])]))
            }), d.validator.autoCreateRanges && (null != n.min && null != n.max && (n.range = [n.min, n.max], delete n.min, delete n.max), null != n.minlength) && null != n.maxlength && (n.rangelength = [n.minlength, n.maxlength], delete n.minlength, delete n.maxlength), n
        },
        normalizeRule: function(t) {
            var e;
            return "string" == typeof t && (e = {}, d.each(t.split(/\s/), function() {
                e[this] = !0
            }), t = e), t
        },
        addMethod: function(t, e, i) {
            d.validator.methods[t] = e, d.validator.messages[t] = i !== undefined ? i : d.validator.messages[t], e.length < 3 && d.validator.addClassRules(t, d.validator.normalizeRule(t))
        },
        methods: {
            required: function(t, e, i) {
                return this.depend(i, e) ? "select" === e.nodeName.toLowerCase() ? (i = d(e).val()) && 0 < i.length : this.checkable(e) ? 0 < this.getLength(t, e) : t !== undefined && null !== t && 0 < t.length : "dependency-mismatch"
            },
            email: function(t, e) {
                return this.optional(e) || /^[a-zA-Z0-9.!#$%&'*+\/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*$/.test(t)
            },
            url: function(t, e) {
                return this.optional(e) || /^(?:(?:(?:https?|ftp):)?\/\/)(?:\S+(?::\S*)?@)?(?:(?!(?:10|127)(?:\.\d{1,3}){3})(?!(?:169\.254|192\.168)(?:\.\d{1,3}){2})(?!172\.(?:1[6-9]|2\d|3[0-1])(?:\.\d{1,3}){2})(?:[1-9]\d?|1\d\d|2[01]\d|22[0-3])(?:\.(?:1?\d{1,2}|2[0-4]\d|25[0-5])){2}(?:\.(?:[1-9]\d?|1\d\d|2[0-4]\d|25[0-4]))|(?:(?:[a-z\u00a1-\uffff0-9]-*)*[a-z\u00a1-\uffff0-9]+)(?:\.(?:[a-z\u00a1-\uffff0-9]-*)*[a-z\u00a1-\uffff0-9]+)*(?:\.(?:[a-z\u00a1-\uffff]{2,})).?)(?::\d{2,5})?(?:[/?#]\S*)?$/i.test(t)
            },
            date: (i = !1, function(t, e) {
                return i || (i = !0, this.settings.debug && window.console && console.warn("The `date` method is deprecated and will be removed in version '2.0.0'.\nPlease don't use it, since it relies on the Date constructor, which\nbehaves very differently across browsers and locales. Use `dateISO`\ninstead or one of the locale specific methods in `localizations/`\nand `additional-methods.js`.")), this.optional(e) || !/Invalid|NaN/.test(new Date(t).toString())
            }),
            dateISO: function(t, e) {
                return this.optional(e) || /^\d{4}[\/\-](0?[1-9]|1[012])[\/\-](0?[1-9]|[12][0-9]|3[01])$/.test(t)
            },
            number: function(t, e) {
                return this.optional(e) || /^(?:-?\d+|-?\d{1,3}(?:,\d{3})+)?(?:\.\d+)?$/.test(t)
            },
            digits: function(t, e) {
                return this.optional(e) || /^\d+$/.test(t)
            },
            minlength: function(t, e, i) {
                t = d.isArray(t) ? t.length : this.getLength(t, e);
                return this.optional(e) || i <= t
            },
            maxlength: function(t, e, i) {
                t = d.isArray(t) ? t.length : this.getLength(t, e);
                return this.optional(e) || t <= i
            },
            rangelength: function(t, e, i) {
                t = d.isArray(t) ? t.length : this.getLength(t, e);
                return this.optional(e) || t >= i[0] && t <= i[1]
            },
            min: function(t, e, i) {
                return this.optional(e) || i <= t
            },
            max: function(t, e, i) {
                return this.optional(e) || t <= i
            },
            range: function(t, e, i) {
                return this.optional(e) || t >= i[0] && t <= i[1]
            },
            step: function(t, e, i) {
                var n, a = d(e).attr("type"),
                    r = "Step attribute on input type " + a + " is not supported.",
                    o = new RegExp("\\b" + a + "\\b"),
                    s = function(t) {
                        t = ("" + t).match(/(?:\.(\d+))?$/);
                        return t && t[1] ? t[1].length : 0
                    },
                    l = function(t) {
                        return Math.round(t * Math.pow(10, n))
                    },
                    u = !0;
                if (a && !o.test(["text", "number", "range"].join())) throw new Error(r);
                return n = s(i), (s(t) > n || l(t) % l(i) != 0) && (u = !1), this.optional(e) || u
            },
            equalTo: function(t, e, i) {
                i = d(i);
                return this.settings.onfocusout && i.not(".validate-equalTo-blur").length && i.addClass("validate-equalTo-blur").on("blur.validate-equalTo", function() {
                    d(e).valid()
                }), t === i.val()
            },
            remote: function(n, a, t, r) {
                if (this.optional(a)) return "dependency-mismatch";
                r = "string" == typeof r && r || "remote";
                var o, e, s = this.previousValue(a, r);
                return this.settings.messages[a.name] || (this.settings.messages[a.name] = {}), s.originalMessage = s.originalMessage || this.settings.messages[a.name][r], this.settings.messages[a.name][r] = s.message, e = d.param(d.extend({
                    data: n
                }, (t = "string" == typeof t ? {
                    url: t
                } : t).data)), s.old === e ? s.valid : (s.old = e, (o = this).startRequest(a), (e = {})[a.name] = n, d.ajax(d.extend(!0, {
                    mode: "abort",
                    port: "validate" + a.name,
                    dataType: "json",
                    data: e,
                    context: o.currentForm,
                    success: function(t) {
                        var e, i = !0 === t || "true" === t;
                        o.settings.messages[a.name][r] = s.originalMessage, i ? (e = o.formSubmitted, o.resetInternals(), o.toHide = o.errorsFor(a), o.formSubmitted = e, o.successList.push(a), o.invalid[a.name] = !1, o.showErrors()) : (e = {}, t = t || o.defaultMessage(a, {
                            method: r,
                            parameters: n
                        }), e[a.name] = s.message = t, o.invalid[a.name] = !0, o.showErrors(e)), s.valid = i, o.stopRequest(a, i)
                    }
                }, t)), "pending")
            }
        }
    });
    var i, n, a = {};
    return d.ajaxPrefilter ? d.ajaxPrefilter(function(t, e, i) {
        var n = t.port;
        "abort" === t.mode && (a[n] && a[n].abort(), a[n] = i)
    }) : (n = d.ajax, d.ajax = function(t) {
        var e = ("mode" in t ? t : d.ajaxSettings).mode,
            i = ("port" in t ? t : d.ajaxSettings).port;
        return "abort" === e ? (a[i] && a[i].abort(), a[i] = n.apply(this, arguments), a[i]) : n.apply(this, arguments)
    }), d
}), ! function(t) {
    "function" == typeof define && define.amd ? define(["jquery"], t) : "object" == typeof module && module.exports ? module.exports = t(require("jquery")) : t(jQuery)
}(function(n) {
    function i(t, e, i) {
        this.d = t, this.$d = i, this.pageIndex = e.data.pageIndex || 1, this.size = e.data.pageSize || 30, this.pageCount = Math.ceil(e.data.recordCount / this.size), 1 == this.pageIndex && 0 == this.pageCount && (this.pageCount = 1), this.done = e.done || n.noop(), this.render(e.data), this.init(e)
    }
    return i.prototype.render = function(t) {
        t = '<div class="pagination">            <select class="pagesize">    <option value="10">10</option>  <option value="20">20</option>  <option value="30" selected>30</option>  <option value="60">60</option>  <option value="100">100</option>  </select>            第 <span class="pageindex">' + this.pageIndex + '</span> 页             共 <span class="pagecount">' + this.pageCount + '</span> 页             共 <span class="recordcount">' + t.recordCount + '</span> 条             <a href="javascript:void(0)" class="btn-first">首页</a>             <a href="javascript:void(0)" class="btn-prev">上一页</a>             <a href="javascript:void(0)" class="btn-next">下一页</a>             <a href="javascript:void(0)" class="btn-last">尾页</a>             <input type="text" class="input-index">             <input type="button" class="btn btn-go" value="GO">         </div>';
        this.d.innerHTML = t
    }, i.prototype.init = function(t) {
        var e = this;
        this.$index = n(".pageindex", this.d), this.$count = n(".pagecount", this.d), this.$total = n(".recordcount", this.d), this.$pagesize = n(".pagesize", this.d).val(this.size).change(function() {
            var t = this.value;
            return e.$d.each(function() {
                this.pagination.size = t, this.pagination.$pagesize.val(t)
            }), e.done(1, e.size), !1
        }), this.input_index = n(".input-index", this.d).on("blur", function() {
            var t = parseInt(this.value, 10);
            isNaN(t) || t <= 0 ? this.value = "" : t > e.pageCount && (this.value = e.pageCount)
        }).on("keydown", function(t) {
            if (13 === t.keyCode) return n(this).triggerHandler("blur"), e.go.trigger("click"), !1
        }), this.go = n(".btn-go", this.d).on("click", function() {
            /\s*\d+\s*/.test(e.input_index.val()) && (e.pageIndex = parseInt(e.input_index.val(), 10), e.$index.html(e.pageIndex), e.done(e.pageIndex, e.size))
        }), this.fnFirst = n(".btn-first", this.d).on("click", function() {
            1 != e.pageIndex && (e.pageIndex = 1, e.$index.html(e.pageIndex), e.done(1, e.size))
        }), this.fnPrev = n(".btn-prev", this.d).on("click", function() {
            1 < e.pageIndex && (--e.pageIndex, e.$index.html(e.pageIndex), e.done(e.pageIndex, e.size))
        }), this.fnNext = n(".btn-next", this.d).on("click", function() {
            e.pageIndex < e.pageCount && (e.pageIndex += 1, e.$index.html(e.pageIndex), e.done(e.pageIndex, e.size))
        }), this.fnLast = n(".btn-last", this.d).on("click", function() {
            e.pageIndex != e.pageCount && (e.pageIndex = e.pageCount, e.$index.html(e.pageIndex), e.done(e.pageIndex, e.size))
        })
    }, i.prototype.update = function(t) {
        this.pageIndex = t.data.pageIndex || 1, this.pageCount = t.data.pageCount || Math.ceil(t.data.recordCount / this.size), this.$index.html(this.pageIndex), this.$count.html(this.pageCount), this.$total.html(t.data.recordCount), this.$pagesize.val(this.size)
    }, n.fn.pagination = function(t) {
        t = t || {};
        var e = this;
        return this.each(function() {
            this.pagination ? this.pagination.update(t) : this.pagination = new i(this, t, e)
        })
    }, n
}), window.console || (window.console = {
    log: function() {}
}), $.support.boxSizing || document.execCommand("BackgroundImageCache", !1, !0), SESSIONID = SID ? "/" + SID : "", ! function(window, $) {
    var win = $(window),
        doc = $(document),
        ie9 = -1 < navigator.userAgent.indexOf("MSIE 9.0"),
        reg_include = /#include\s+([a-zA-Z0-9_\-\/]+)/g,
        reg_template = /#template\s+([a-zA-Z0-9_-]+)/,
        tpl_id, match_tpl, Requesting = {};

    function Loader(t, e) {
        t = t || {}, this.template = null, this.jsondata = t.jsondata || {
            Status: 1,
            Data: {}
        }, this.bd = t.bd || null, this.timer_html = null, this.timer_bind = null, this.success = t.success || null, this.renderSuccess = t.renderSuccess || null, this.compile = t.compile || null, this.loadid = e, this.flag = 0, this.loadcount = 2, this.hash = t.hash, this.loadPage(t, e)
    }
    $.ajaxSetup({
        global: !1,
        cache: !1
    }), Loader.prototype.loadPage = function(t, e) {
        this.getHTML(t = t || {}), this.getJSON(t, e)
    }, Loader.prototype.render = function(t) {
        ie9 && (t = t.replace(/\/td>\s+<td/g, "/td><td"));
        var e = this;
        this.success ? this.success(t, this.jsondata) : (this.unbind(this.bd), this.bd.html(t), this.renderElement(), this.renderSuccess && this.renderSuccess(this.jsondata)), this.timer_bind = setTimeout(function() {
            e.bind(e.bd, e.jsondata), e.destroy()
        }, 0), G.iclick && this.hash && doc.triggerHandler("setHash")
    }, Loader.prototype.renderElement = function(bd) {
        var action, param, template, _bd = bd || this.bd;
        $("[async]", _bd).each(function() {
            action = this.getAttribute("action"), this.format = this.getAttribute("format") ? eval(this.getAttribute("format")) : null, this.removeAttribute("async"), param = $.unparam(this.getAttribute("param")), template = $("#" + this.getAttribute("template")).html(), loadModule({
                html: template,
                json: action,
                bd: $(this),
                param: param,
                jsonSuccess: $.proxy(function(t) {
                    return this.format ? this.format(t) : t
                }, this)
            })
        })
    }, Loader.prototype.destroy = function() {
        this.timer_bind && clearTimeout(this.timer_bind), this.template = null, this.jsondata = null, this.bd = null, this.timer_html = null, this.timer_bind = null, this.flag = null, this.loadcount = null, G[this.loadid] = null, delete G[this.loadid], this.success = null, this.renderSuccess = null, this.compile = null, this.hash = null
    }, Loader.prototype.getHTML = function(e) {
        var i, n = this;
        /<\w+.*?>/.test(e.html) ? (this.template = e.html, this.flag += 1, this.flashHTML(e)) : (i = e.html ? /\.html$/.test(e.html) ? e.html : G.map[e.module][e.html][0] : (G.map[e.module] instanceof Array ? G.map : G.map[e.module])[e.module][0], G.cache[i] ? (this.template = G.cache[i], this.flag += 1, this.flashHTML(e)) : G.util.getHTML({
            url: i,
            success: function(t) {
                n.template = G.cache[i] = t, n.flag += 1, e.hash && e.hash != G.util.getHash() && e.hash != G.tmp_hash || n.flashHTML(e, n.jsondata)
            },
            error: function() {}
        }))
    }, Loader.prototype.getJSON = function(e, t) {
        var i, n = this,
            a = [];
        if (e.json ? /^\/.+/.test(e.json) ? i = e.json : "object" != typeof e.json && (i = (a = G.map[e.module][e.json])[1]) : e.module && (i = (a = G.map[e.module] instanceof Array ? G.map[e.module] : G.map[e.module][e.html || e.module])[1]), i) {
            if (a[3])
                for (var r in a[3]) e.param[r] || (e.param[r] = a[3][r]);
            G.get({
                url: i,
                data: e.param,
                "async": e["async"],
                success: function(t) {
                    n.flag += 1, n.jsondata = t, e.jsonSuccess ? n.jsondata = e.jsonSuccess(t) || t : a[2] && (n.jsondata = a[2](t, e.param)), e.hash && e.hash != G.util.getHash() && e.hash != G.tmp_hash || n.flashHTML(e)
                },
                error: function() {
                    e.jsonError && e.jsonError()
                },
                business: e.business
            })
        } else this.jsondata = a[2] ? a[2](this.jsondata, e.param) : e.json || this.jsondata, this.flag += 1, this.flashHTML(e)
    }, Loader.prototype.flashHTML = function(r) {
        if (this.jsondata && this.jsondata.isCanceled) return !1;
        var t, e, i, o, s = this;
        if (!(this.flag < this.loadcount)) {
            var n, a = "";
            if (reg_include.test(this.template)) {
                for (t = this.template.match(reg_include), this.loadcount += t.length, e = 0, i = t.length; e < i; e++) o = t[e].split(/\s+/)[1], ! function() {
                    var i, e = o,
                        n = "",
                        a = new RegExp("#include\\s+" + o);
                    G.cache[e] ? (n = G.cache[e], s.template = s.template.replace(a, n), n = null, s.flag++, s.flashHTML(r)) : i = G.util.getHTML({
                        url: "/Htmls/" + e + ".html",
                        timeout: 5e3,
                        success: function(t) {
                            G.cache[e] = n = t
                        },
                        complete: function(t, e) {
                            "timeout" == e && i.abort(), s.template = s.template.replace(a, n), n = null, s.flag++, s.flashHTML(r)
                        }
                    })
                }();
                return !1
            }
            for (; reg_template.test(this.template);) tpl_id = this.template.match(reg_template)[1], match_tpl = (match_tpl = this.template.match(new RegExp("<script.*id=['\"]" + tpl_id + "['\"][^>]*?>([\\s\\S]*?)<\\/script>"))) && match_tpl[1] ? match_tpl[1] : "", this.template = this.template.replace(reg_template, match_tpl);
            this.template = this.template.replace(new RegExp("<script[^>]*?>[\\s\\S]*?<\\/script>", "ig"), function(t) {
                return a += t, ""
            }), this.jsondata.Param = r.param || {}, $.extend(this.jsondata, window.Global), n = G.util.compile(this.template, this.jsondata), n += a, this.render(n), a = null
        }
    }, Loader.prototype.bind = function(t, n) {
        t && t.length && $("div[name=module]", t).each(function() {
            var e = this,
                i = (this.json = n, this.id);
            require([$(this).attr("use")], function(t) {
                G.instance[i] = new t(e), G.instance[i].init()
            })
        })
    }, Loader.prototype.unbind = function(t) {
        t && t.length && $("div[name=module]", t).each(function() {
            var t = this.id;
            G.instance[t] && (G.instance[t].destroy && G.instance[t].destroy(), this.json = null, G.util.destroy(G.instance[t]), G.instance[t] = null, delete G.instance[t])
        })
    };
    var G = {
        cache: {},
        instance: {},
        modules: {},
        iclick: !1,
        tmp_hash: "",
        format: {}
    };
    G.util = {
        compile: function(t, e) {
            return template.compile(t)(e)
        },
        load: function(t) {
            var e = $.now();
            G[e] = new Loader(t, e)
        },
        destroy: function(t) {
            var e, i;
            for (i in t.d && (e = t.d[0].id, t.d.off(), doc.off("." + e)), t) t[i] instanceof jQuery && (t[i].off(), t[i] = null, delete t[i])
        },
        getHTML: function(i) {
            return $.ajax({
                url: i.url + "?v=" + VERSION,
                timeout: i.timeout,
                dataType: "html",
                cache: i.cache || !0,
                success: function(t) {
                    i.success && i.success(t)
                },
                error: function() {
                    i.error && i.error()
                },
                complete: function(t, e) {
                    i.complete && i.complete(t, e)
                }
            })
        },
        setCookie: function(t, e) {
            var i = new Date;
            i.setTime(i.getTime() + 2592e6), document.cookie = t + "=" + escape(e) + ";expires=" + i.toGMTString()
        },
        getCookie: function(t) {
            t = new RegExp("(^| )" + t + "=([^;]*)(;|$)"), t = document.cookie.match(t);
            return t ? unescape(t[2]) : null
        },
        delCookie: function(t) {
            var e = new Date,
                i = (e.setTime(e.getTime() - 1), G.util.getCookie(t));
            null != i && (document.cookie = t + "=" + i + ";expires=" + e.toGMTString())
        },
        formatHash: function() {
            var s = ["^#!([a-zA-Z0-9_]+).?", "#![a-zA-Z0-9_]+\\.([a-zA-Z0-9_]+)", "\\|([a-zA-Z0-9_]+)", "\\?(.+)"],
                l = ["module", "html", "json", "param"];
            return function(t) {
                for (var e, i, n, a = 0, r = {}, o = {}; s[a];) e = t.match(new RegExp(s[a])), r[l[a]] = e ? e[1] : undefined, a++;
                return r.param && (i = r.param.split("&"), $.each(i, function(t, e) {
                    n = e.split("="), o[n[0]] = n[1]
                }), r.param = o), r
            }
        }(),
        getHash: function(t) {
            return "#" + decodeURIComponent(t || location.href).replace(/^[^#]*#?(.*)$/, "$1")
        },
        setHash: function(t) {
            G.iclick = !0, G.tmp_hash = decodeURIComponent(t), G.util.reload(G.tmp_hash)
        },
        reload: function(t) {
            var t = G.util.getHash(t),
                e = G.util.formatHash(t),
                i = e.module;
            e.hash = t, e.refresh = !0, G.hashFn[i] && G.hashFn[i](e)
        },
        getQueryString: function(t) {
            t = new RegExp("(^|&)" + t + "=([^&]*)(&|$)", "i"), t = window.location.search.substr(1).match(t);
            return null != t ? unescape(t[2]) : null
        },
        key_digit: function(t) {
            var e = t.keyCode;
            return (!t.shiftKey && (47 < e && e < 58 || 95 < e && e < 106 || 46 == e || 8 == e || 9 == e || 13 == e || 37 == e || 39 == e) || 229 == e || 190 == e || 110 == e || 231 == e) && ("" != t.target.value || 48 != e && 96 != e)
        },
        debounce: function(n, a, r) {
            var o;
            return a = a || 500, r = r || !0,
                function() {
                    var t, e = this,
                        i = arguments;
                    o && clearTimeout(o), r ? (t = !o, o = setTimeout(function() {
                        o = null
                    }, a), t && n.apply(e, i)) : o = setTimeout(function() {
                        n.apply(e, i)
                    }, a)
                }
        },
        emit: function(t, e) {
            parent.doc.triggerHandler(t, [e])
        }
    }, $(["get", "post"]).each(function(t, e) {
        G[e] = function(n) {
            $.ajax({
                url: SESSIONID + n.url,
                data: n.data,
                type: e,
                dataType: "json",
                cache: n.cache,
                "async": n["async"],
                success: function(t) {
                    switch (t.Status) {
                        case 2:
                            n.bussiness ? n.bussiness(t.Data) : parent.$.alert(t.Data.replace(/\\r\\n/g, "<br>"));
                            break;
                        case 3:
                            parent.location.reload();
                            break;
                        case 8:
                            G.util.set_usesafepassword(n.fn);
                            break;
                        case 500:
                            $.alert(t.Data.replace(/\\r\\n/g, "<br>"));
                            break;
                        default:
                            n.success && n.success(t, n.data)
                    }
                },
                error: function(t, e, i) {
                    n.error && n.error(t, e, i), t.responseText && -1 < t.responseText.indexOf("tn_code") && window.top.location.reload()
                },
                complete: function(t, e) {
                    n.complete && n.complete(t, e)
                }
            })
        }
    }), $.extend(window, {
        Loader: Loader,
        G: G,
        main: $("#main"),
        loadModule: G.util.load,
        doc: $(document)
    }), doc.on("click", "a", function() {
        var t;
        if (!this.target && /#!/.test(this.href)) return t = G.util.getHash(this.href), G.iclick = !0, G.tmp_hash = t, G.util.reload(G.tmp_hash), !1
    }).on("setHash", function() {
        G.util.getHash(location.hash) == G.tmp_hash && (G.iclick = !1), location.hash = "#" + encodeURIComponent(G.tmp_hash.substring(1))
    })
}(window, jQuery), $(function() {
    G.hash = G.InitHash, $.fn.hashchange.src = "/Htmls/domain.html", $.fn.hashchange.domain = document.domain, $(window).hashchange(function() {
        var t, e, i;
        G.iclick ? (G.tmp_hash = null, G.iclick = !1) : (t = G.util.getHash(), i = (e = G.util.formatHash(t)).module, e.hash = t, G.hashFn[i] && G.hashFn[i](e), $.closeAll())
    }), /#!\w+/.test(location.hash) ? main.length && G.util.setHash(G.util.getHash(location.hash)) : main.length && G.util.setHash(G.InitHash), Loader.prototype.bind($(document.body))
}), ! function() {
    function e(t, e, i) {
        var n, a, r;
        if (0 == e && 4 == i) return 0;
        switch (a = String(t), r = String(e), t = a.split(".")[1] ? a.split(".")[1].length : 0, t = (e = r.split(".")[1] ? r.split(".")[1].length : 0) < t ? t : e, a = Math.round(a * Math.pow(10, t)), r = Math.round(r * Math.pow(10, t)), i) {
            case 1:
                n = a + r;
                break;
            case 2:
                n = a - r;
                break;
            case 3:
                n = a * r;
                break;
            case 4:
                n = a / r
        }
        return e = 1 == i || 2 == i ? t : 3 == i ? 2 * t : 0, n / Math.pow(10, e)
    }
    Number.prototype.add = function(t) {
        return e.apply(null, [this, t, 1])
    }, String.prototype.add = Number.prototype.add, Number.prototype.sub = function(t) {
        return e.apply(null, [this, t, 2])
    }, String.prototype.sub = Number.prototype.sub, Number.prototype.mul = function(t) {
        return e.apply(null, [this, t, 3])
    }, String.prototype.mul = Number.prototype.mul, Number.prototype.div = function(t) {
        return e.apply(null, [this, t, 4])
    }, String.prototype.div = Number.prototype.div, Number.prototype.toFixed1 = function(t) {
        var e = 0,
            i = "",
            n = (this + "").split(".");
        if (n[1] = n[1] || "", t <= 0) return n[0];
        for (e = 0; e < t; e++) n[1][e] && (i += n[1][e]);
        return 0 < n[1].length ? n[0] + "." + i : n[0]
    }, String.prototype.toFixed1 = Number.prototype.toFixed1, Array.prototype.indexOf || (Array.prototype.indexOf = function(t, e) {
        var i;
        if (null == this) throw new TypeError('"this" is null or not defined');
        var n = Object(this),
            a = n.length >>> 0;
        if (0 != a) {
            e = +e || 0;
            if (!(a <= (e = Math.abs(e) === Infinity ? 0 : e)))
                for (i = Math.max(0 <= e ? e : a - Math.abs(e), 0); i < a;) {
                    if (i in n && n[i] === t) return i;
                    i++
                }
        }
        return -1
    })
}(), $.extend(G.format, {
    oddsdata: function(t, e, i) {
        var n, a = {},
            r = [],
            o = [],
            s = 0;
        for (len = t.length; s < len; s++) a[n = t[s].MarketTypeId] ? a[n].push(t[s]) : a[n] = [t[s]];
        for (s = 0, len = e.length; s < len; s++) {
            for (var o = [], l = 0, u = e[s].length; l < u; l++) a[e[s][l]] && (o = o.concat(a[e[s][l]]));
            r.push(o)
        }
        return r
    },
    monitor: function(t, e, i) {
        var n = t.Data.MainData.OddsData,
            n = G.format.oddsdata(n, i, e),
            a = 0;
        return t.Data.TodayProfit = Math.round(t.Data.TodayProfit), $.each(t.Data.MainData.TotalStatData, function(t, e) {
            a += e.SumMoney
        }), t.Data.TotalSumMoney = a, t.Data.SumMoneyData = $.map(t.Data.MainData.SumMoney, function(t, e) {
            return $.extend(G.dict.monitor[e], {
                sum: t
            })
        }), t.Data.Status = 0 < t.Data.ActualCloseTime, t.defaultTimespan = G.monitor_timespan || 5, t.currentModule = "monitor", t.Data.Odds = t.Data.MainData.OddsData, t.Data.OddsData = n, t.Data.PrevPeriod = t.Data.PrevPeriod || {}, t
    },
    tiaopei: function(t, e) {
        var i, n, a;
        return t.Data.RowItems = G.tiaoPeiListRow, t.Data.BetItems = G.tiaoPeiListItem, t.Data.OpenSelectedBetNos = (i = {}, a = t.Data.OpenSelectedBetNo, $.each(a, function(t, e) {
            i[e] = !0
        }), i), t.Data.DrawSelectedBetNos = (n = {}, a = t.Data.DrawSelectedBetNo, $.each(a, function(t, e) {
            n[e] = !0
        }), n), t.Data.tiaopei_DeltaList = G.tiaopei_DeltaList, t
    },
    stat: function(t) {
        return t.currentModule = "liability", t.defaultTimespan = G.liability_timespan, t.Data.TodayProfit = Math.round(t.Data.TodayProfit), t.Data.Status = 0 < t.Data.ActualCloseTime, t
    },
    setting_odds: function(t) {
        var i = [];
        return $.each(t.Data.SettingOddsWaterRate, function(t, e) {
            i[e.HandicapId] != undefined ? i[e.HandicapId].push(e) : i[e.HandicapId] = [e]
        }), t.Data.SettingOddsWaterRate = $.grep(i, function(t) {
            return null != t && "" != t
        }), t
    },
    sufname: function(t, e) {
        t = G.betnoMapping[t] ? G.betnoMapping[t][1] : "";
        return 1 == e && /\d/.test(t) ? "<i class='ball-pk10 ball-" + t + "'></i>" : t
    },
    prename: function(t) {
        return G.betnoMapping[t] ? G.betnoMapping[t][0] : ""
    },
    oddsreduce: function(e) {
        e.Data.Main.length = 2;
        var n = [],
            a = [];
        return $.each(["2011", "2021", "2031", "2041", "2051", "2061", "2071", "2081", "2091", "2101"], function(t, i) {
            $.each(e.Data.Details, function(t, e) {
                if (e.ItemValue == i) return n.push(e), !1
            })
        }), $.each(["20121", "20122", "2014", "2002", "2003", "2001"], function(t, i) {
            $.each(e.Data.Details, function(t, e) {
                if (e.ItemValue == i) return a.push(e), !1
            })
        }), e.Data.Details1 = n, e.Data.Details2 = a, delete e.Data.Details, e
    },
    account_basic: function(i, t) {
        if (1 == t.MemberLevel) {
            for (var n = 0; n < i.Data.BalanceGroupSetting.length; n++) i.Data.BalanceGroupSetting[n].FixateHoldRateLimit = 100 - i.Data.BalanceGroupSetting[n].CompanyHoldRate, 0 < i.Data.BalanceGroupSetting[n].MaxFixateHoldRate && i.Data.BalanceGroupSetting[n].FixateHoldRateLimit > i.Data.BalanceGroupSetting[n].MaxFixateHoldRate && (i.Data.BalanceGroupSetting[n].FixateHoldRateLimit = i.Data.BalanceGroupSetting[n].MaxFixateHoldRate), i.Data.BalanceGroupSetting[n].CompanyHoldRateLimit = 100 - i.Data.BalanceGroupSetting[n].FixateHoldRate;
            if (i.Data.CompetitionSetting)
                for (n = 0; n < i.Data.CompetitionSetting.length; n++) i.Data.CompetitionSetting[n].FixateHoldRateLimit = 100 - i.Data.CompetitionSetting[n].CompanyHoldRate, 0 < i.Data.CompetitionSetting[n].MaxFixateHoldRate && i.Data.CompetitionSetting[n].FixateHoldRateLimit > i.Data.CompetitionSetting[n].MaxFixateHoldRate && (i.Data.CompetitionSetting[n].FixateHoldRateLimit = i.Data.CompetitionSetting[n].MaxFixateHoldRate), i.Data.CompetitionSetting[n].CompanyHoldRateLimit = 100 - i.Data.CompetitionSetting[n].FixateHoldRate, (!i.Data.CompanyMinHoldRateLimit || i.Data.CompanyMinHoldRateLimit > i.Data.CompetitionSetting[n].CompanyHoldRateLimit) && (i.Data.CompanyMinHoldRateLimit = i.Data.CompetitionSetting[n].CompanyHoldRateLimit), (!i.Data.CompanyMinHoldRateBegin || i.Data.CompanyMinHoldRateBegin < i.Data.CompetitionSetting[n].CompanyHoldRate) && (i.Data.CompanyMinHoldRateBegin = i.Data.CompetitionSetting[n].CompanyHoldRate)
        } else {
            if ("add" === t.type) {
                if ("11" === t.MemberLevel && (0 === i.Data.MemberLevel || 1 === i.Data.MemberLevel)) return i;
                for (n = 0; n < i.Data.BalanceGroupSetting.length; n++) $.each(i.Data.HoldSetting, function(t, e) {
                    e.BalanceGroup === i.Data.BalanceGroupSetting[n].BalanceGroup && (e.MaxTotalHoldRate = i.Data.BalanceGroupSetting[n].TotalHoldRate)
                }), i.Data.BalanceGroupSetting[n].TotalHoldRateLimit = i.Data.BalanceGroupSetting[n].TotalHoldRate, 2 < t.MemberLevel && (i.Data.BalanceGroupSetting[n].ParentHoldRateQuickLimit = i.Data.BalanceGroupSetting[n].TotalHoldRate);
                if (i.Data.CompetitionSetting)
                    for (n = 0; n < i.Data.CompetitionSetting.length; n++) {
                        if (i.Data.CompetitionSetting[n].TotalHoldRateLimit = i.Data.CompetitionSetting[n].TotalHoldRate, i.Data.CompetitionSetting[n].MaxTotalHoldRate = i.Data.CompetitionSetting[n].TotalHoldRate, 2 < t.MemberLevel) {
                            let e = i.Data.CompetitionSetting[n].BalanceGroup;
                            var a = i.Data.BalanceGroupSetting.filter(function(t) {
                                return t.BalanceGroup === e
                            })[0];
                            a && a.ParentHoldRateQuickLimit < i.Data.CompetitionSetting[n].TotalHoldRate && (a.ParentHoldRateQuickLimit = i.Data.CompetitionSetting[n].TotalHoldRate)
                        }
                        2 == t.MemberLevel && (i.Data.CompetitionSetting[n].ParentHoldRateMinLimit = i.Data.CompetitionSetting[n].ParentHoldRate, i.Data.CompetitionSetting[n].ParentHoldRateLimit = i.Data.CompetitionSetting[n].ParentHoldRate + i.Data.CompetitionSetting[n].TotalHoldRate)
                    }
            } else {
                for (n = 0; n < i.Data.BalanceGroupSetting.length; n++) {
                    var r = [];
                    2 !== i.Data.MemberLevel && r.push(i.Data.BalanceGroupSetting[n].ParentHoldRateQuick), $.each(i.Data.HoldSetting, function(t, e) {
                        e.BalanceGroup === i.Data.BalanceGroupSetting[n].BalanceGroup && (r.push(e.HoldRate || 0), e.MaxTotalHoldRate = i.Data.BalanceGroupSetting[n].MaxTotalHoldRate, e.TotalHoldRate = i.Data.BalanceGroupSetting[n].TotalHoldRate)
                    }), i.Data.BalanceGroupSetting[n].TotalHoldRateLimit = i.Data.BalanceGroupSetting[n].MaxTotalHoldRate - Math.max.apply(Math, r), i.Data.BalanceGroupSetting[n].ParentHoldRateQuickLimit = i.Data.BalanceGroupSetting[n].MaxTotalHoldRate - i.Data.BalanceGroupSetting[n].TotalHoldRate
                }
                if (i.Data.CompetitionSetting)
                    for (n = 0; n < i.Data.CompetitionSetting.length; n++) {
                        i.Data.CompetitionSetting[n].TotalHoldRateLimit = i.Data.CompetitionSetting[n].MaxTotalHoldRate - ("2" === t.MemberLevel ? 0 : i.Data.CompetitionSetting[n].ParentHoldRate);
                        let e = i.Data.CompetitionSetting[n].BalanceGroup;
                        var o = i.Data.BalanceGroupSetting.filter(function(t) {
                            return t.BalanceGroup === e
                        })[0];
                        o && (o.TotalHoldRate = i.Data.CompetitionSetting[n].TotalHoldRate, o.ParentHoldRateQuickLimit = i.Data.CompetitionSetting[n].MaxTotalHoldRate - i.Data.CompetitionSetting[n].TotalHoldRate)
                    }
            }
            var s = {},
                l = ($.each(i.Data.HoldSetting, function(t, e) {
                    s[e.BalanceGroup] == undefined && (s[e.BalanceGroup] = []), s[e.BalanceGroup].push(e)
                }), $.each(i.Data.CompetitionSetting, function(t, e) {
                    s[7] == undefined && (s[7] = []), s[7].push(e)
                }), []),
                u = 0;
            $.each(s, function(t, e) {
                $.each(e, function(t, e) {
                    e.GameName && (0 < t && t % 10 == 0 && u++, l[u] == undefined && (l[u] = []), l[u].push(e))
                })
            }), $.each(s, function(t, e) {
                $.each(e, function(t, e) {
                    e.CompetitionName && (0 < t && t % 10 == 0 && u++, l[u] == undefined && (l[u] = []), l[u].push(e))
                })
            }), i.Data.HoldSettingArr = l
        }
        return i
    },
    account_returnwater: function(i) {
        return i.Data.quicklimit_name = G.dict.quicklimit_name, i.Data.MarketTypeSubFlag = !1, $.each(i.Data.LimitWaterSetting, function(t, e) {
            if ("" != e.MarketTypeSubName) return !(i.Data.MarketTypeSubFlag = !0)
        }), i
    }
}), $.extend(G.util, {
    now: function() {
        var t = new Date,
            e = (t.getHours() < 6 && t.setDate(t.getDate() - 1), t.getFullYear()),
            i = (i = t.getMonth() + 1) < 10 ? "0" + i : i,
            t = t.getDate();
        return e + "-" + i + "-" + (t < 10 ? "0" + t : t)
    },
    joinMarketTypeId: function(t) {
        for (var e = [], i = 0, n = t.length; i < n; i++) e = e.concat(t[i]);
        return JSON.stringify(e)
    },
    format_thousands: function(t) {
        for (var e = (t = (t + "").split("."))[0];
            /\d{4}/.test(e);) e = e.replace(/(\d+)(\d{3})/, "$1,$2");
        return e + (t[1] ? "." + t[1] : "")
    },
    evenRound: function(t, e) {
        var e = e || 0,
            i = Math.pow(10, e),
            t = +(e ? t * i : t).toFixed(10),
            n = Math.floor(t),
            a = t - n,
            a = .5 - 1e-8 < a && a < .5 + 1e-8 ? n % 2 == 0 ? n : n + 1 : Math.round(t);
        return e ? a / i : a
    },
    formatSecond: function(t, e, i) {
        t = t || 0;
        for (var n, a, r = [{
                num: 86400,
                str: "天",
                str2: ":"
            }, {
                num: 3600,
                str: "时",
                str2: ":"
            }, {
                num: 60,
                str: "分",
                str2: ":"
            }, {
                num: 1,
                str: "秒",
                str2: ""
            }], o = e = e || 0, s = []; r[o];) a = (n = Math.floor(t / r[o].num)) < 10 ? "0" + n : n + "", s.push(1 == i ? a + " " + r[o].str2 : a + " " + r[o].str), t -= n * r[o].num, o++;
        return s.join(" ")
    },
    format_mathround: function(t, e) {
        e = e || 0, t = parseFloat(t), t = t < 0 ? -1 * G.util.evenRound(Math.abs(t), e) : G.util.evenRound(t, e);
        return G.util.format_thousands(t)
    },
    round: function(t, e) {
        var i = Math.abs(t),
            t = 0 <= t ? 1 : -1;
        return G.util.evenRound(i, e) * t
    },
    format_profit_color: function(t) {
        return "<span class='" + (t < 0 ? "red" : "green") + "'>" + G.util.format_thousands(t) + "</span>"
    },
    set_usesafepassword: function(t) {
        $.dialog({
            title: "设定安全设置密码",
            html: "/Htmls/SetUserSafePassword/SetUserSafePassword.html",
            param: {
                fn: t
            }
        })
    },
    usesafepassword: function(t) {
        $.dialog({
            title: "安全设置密码",
            html: $("#tpl_safepassword").html(),
            param: {
                fn: t
            }
        })
    },
    chineseDigits: function(t) {
        var e = "",
            t = (t += "").replace("-", "");
        return e = /\d+$/.test(t) ? G.dict.digits[t.length] : e
    },
    global_prop: function(t) {
        if (window.parent != window) return t.val ? void G.util.emit("update_prop", t) : window.parent.G.util.prop(t)
    }
}), $.extend($.fn, {
    selectExpand: function(t) {
        var s = t || {},
            l = $.isFunction(s.change) ? s.change : function() {};
        return this.each(function() {
            this.original = this.value;
            var t, e = $(this),
                i = $("<div class='select-list hide'><div class='select-bd'></div></div>"),
                n = "undefined" != typeof s.start ? s.start : e.attr("start") || 0,
                a = "undefined" != typeof s.end ? s.end : e.attr("end") || 100,
                r = e.attr("step") || e.attr("stepNotValid") || 5,
                o = "";
            if (s.selected && e.val(s.selected), a < n) return !0;
            for (e.closest(".select-wrap").length && (e.next().remove(), e.unwrap(".select-wrap")), e.wrap("<div class='select-wrap'>").on("focus click", function() {
                    i.removeClass("hide")
                }).on("blur", function() {
                    setTimeout(function() {
                        i.addClass("hide")
                    }, 500)
                }).on("keyup", function(t) {
                    $(this).trigger("change", this.value), 13 == t.keyCode && (i.addClass("hide"), this.value != this.original) && (l.apply(this, [this.value]), this.original = this.value)
                }), t = this.parentNode, i.appendTo(t).css("top", e.outerHeight()); n <= a;) o += "<div class='select-list-item'>" + n + "</div>", n = n.add(r);
            return n - a < r && (o += "<div class='select-list-item'>" + a + "</div>"), i.on("click", ".select-list-item", function() {
                e.val(this.innerHTML).trigger("change"), i.addClass("hide"), this.innerHTML != e[0].original && (l.apply(e[0], [this.innerHTML]), e[0].original = this.innerHTML)
            }).on("wheel", function(t) {
                var e = this.firstChild;
                return !(e.scrollTop + e.clientHeight >= e.scrollHeight && 0 < t.originalEvent.deltaY || 0 === e.scrollTop && t.originalEvent.deltaY < 0)
            }).on("mousewheel", function(t) {
                var e = $(this).children()[0];
                return !(e.scrollTop + e.clientHeight >= e.scrollHeight && t.originalEvent.wheelDelta < 0 || 0 === e.scrollTop && 0 < t.originalEvent.wheelDelta)
            }), i[0].firstChild.innerHTML = o, i
        })
    }
}), template.helper("format_memberlist", function(t, e, i) {
    for (var n = "", a = 11 == i || 10 == e ? 10 : 11, r = 0 == e ? e : e - 1, o = r; r < a; r++) 1 <= r && r < 10 && r >= parent.Global.LevelLimit || (n += "<td class='" + (r != o ? "follow" : "switch") + "'>" + G.dict.level_name[r + 1] + (r == o ? "<span class='switch-open'>(展开)</span><span class='switch-close'>(收起)</span>" : "") + "</td>");
    return n
}), template.helper("format_level_name", function(t, e) {
    return G.dict.level_name[e || t]
}), template.helper("format_member_level", function(t, e, i) {
    for (var n = e, a = ""; n < 11; n++) 1 <= n && n < 10 && n >= parent.Global.LevelLimit || (a += '<div class="item ' + (i.MemberLevel == n + 1 || !i.MemberLevel && n == e ? "active" : "") + '">                    <a class="fn-reset-history" href="#!account.list?MemberLevel=' + (n + 1) + "&status=" + (i.status || "") + '">' + G.dict.level_name[n + 1] + '</a>                    <span class="more red" level="' + (n + 1) + '"></span>                </div>');
    return a
}), template.helper("format_handicap_name", function(t) {
    var e = G.dict.handicap_name[t];
    return e || t
}), template.helper("format_marketcategory_name", function(t) {
    return G.dict.market_category_id[t]
}), template.helper("format_markettype_name", function(t) {
    return G.dict.market_type_id[t]
}), template.helper("format_water_markettype_name", function(t) {
    return G.dict.water_market_type_id[t]
}), template.helper("format_typeid_name", function(t) {
    return G.dict.type_id[t]
}), template.helper("format_thousands", function(t) {
    return G.util.format_thousands(t)
}), template.helper("format_mathround", function(t, e) {
    return G.util.format_mathround(t, e)
}), template.helper("format_sufname", function(t, e) {
    return G.format.sufname(t, e)
}), template.helper("format_prename", function(t) {
    return G.format.prename(t)
}), template.helper("format_betno_name", function(t) {
    return G.betnoMapping[t].join("-")
}), template.helper("format_color", function(t) {
    return /大|单|龙/.test(t) ? "red" : ""
}), template.helper("format_result_color", function(t) {
    return "<span class='" + ("赢" == t ? "green" : "red") + "'>" + t + "</span>"
}), template.helper("format_tiaopeiPrename", function(t) {
    return G.dict.tiaoPeiPre[t]
}), template.helper("format_value_general", function(t, e, i, n, a) {
    return i ? !a || a - 1 <= n ? "" : "-" : e < -1 ? G.util.evenRound(t.mul(100), Math.abs(e)) + "%" : -1 == e ? G.util.evenRound(t.mul(100), 0) + "%" : (e = e || 0, showval = G.util.format_thousands(G.util.evenRound(t, e)), t < 0 ? "<span class='red'>" + showval + "</span>" : showval)
}), template.helper("format_value_green", function(t, e, i, n, a) {
    return i ? !a || n == a - 1 ? "" : "-" : e < -1 ? G.util.evenRound(t.mul(100), Math.abs(e)) + "%" : -1 == e ? G.util.evenRound(t.mul(100), 0) + "%" : (e = e || 0, showval = G.util.format_thousands(G.util.evenRound(t, e)), t < 0 ? "<span class='red'>" + showval + "</span>" : 0 < t ? "<span class='green'>" + showval + "</span>" : showval)
}), template.helper("format_profit_color", function(t) {
    return G.util.format_profit_color(t)
}), template.helper("format_parent_item", function(t, e, i) {
    return 0 < t ? e + "<br/>" + i : "-"
}), template.helper("format_oddslog", function(t, e) {
    return "SettingTypeId" == e ? {
        0: "平台总控模块设置",
        1: "基本设定",
        2: "独立控赔公司",
        3: "水位设置",
        4: "自动跳水设定",
        5: "投注限制",
        6: "自降赔率",
        7: "公司设置",
        8: "补货设定",
        9: "总控间补货",
        10: "杂项设定",
        11: "快速调赔"
    } [t] : "MemberLevel" == e ? G.dict.level_name[t] : t
}), template.helper("format_chineseDigits", function(t) {
    return G.util.chineseDigits(t)
}), $.validator.addMethod("odds", function(t, e, i) {
    t = t.split(",");
    var n = (i = i ? i.split("|") : null) && /^\d+$/.test(i[0]) ? i[0] : 4,
        i = i[1] ? new RegExp("^\\d{1,}(.\\d{1," + n + "})?(\\,\\d{1,}(.\\d{1," + n + "})?)$") : new RegExp("^\\d{1,}(.\\d{1," + n + "})?$");
    return this.optional(e) || i.test(t) && 1 <= t[0] && (!t[1] || 1 <= t[1])
}, function(t) {
    return "请输入正确的赔率，最多 " + (t = /^\d+$/.test(t) ? t : 4) + " 位小数（>=1）"
}), $.validator.addMethod("multidiceodds", function(t, e, i) {
    t = t.split(",");
    var n = (i = i ? i.split("|") : null) && /^\d+$/.test(i[0]) ? i[0] : 4,
        i = i[1] ? new RegExp("^\\d{1,}(.\\d{1," + n + "})?(\\,\\d{1,}(.\\d{1," + n + "})?)$") : new RegExp("^\\d{1,}(.\\d{1," + n + "})?$");
    return this.optional(e) || i.test(t) && 0 <= t[0] && (!t[1] || 0 <= t[1])
}, function(t) {
    return "请输入正确的赔率，最多 " + (t = /^\d+$/.test(t) ? t : 4) + " 位小数（>=0）"
}), $.validator.addMethod("waterrate", function(t, e) {
    return this.optional(e) || /^\d+(\.\d{1,3})?$/.test(t)
}, "请输入正确的退水值，最多三位小数"), $.validator.addMethod("oddsGap", function(t, e, i) {
    i = i && /^\d+$/.test(i) ? i : 4;
    i = new RegExp("^([1-9][0-9]*)+(.[0-9]{1,4})?$");
    return this.optional(e) || i.test(t)
}, "请输入正确的赔率，最多四位小数(>=1)"), $.validator.addMethod("oddsReduce", function(t, e, i) {
    i = i && /^\d+$/.test(i) ? i : 4;
    i = new RegExp("^-?\\d{1,}(.\\d{1," + i + "})?$");
    return this.optional(e) || i.test(t)
}, "请输入正确的差分，最多四位小数"), $.validator.addMethod("oddsdrop", function(t, e) {
    return this.optional(e) || /^\d+(\.\d{1,4})?$/.test(t)
}, "请输入正确的赔率，最多四位小数(>=0)"), $.validator.addMethod("specialAbAdjustRate", function(t, e, i) {
    i = i && /^\d+$/.test(i) ? i : 5;
    i = new RegExp("^\\d{1,}(.\\d{1," + i + "})?$");
    return this.optional(e) || i.test(t)
}, "请输入正确的联调比例，最多五位小数"), $.validator.addMethod("separate", function(t, e) {
    return this.optional(e) || /^\d+((\|\d+)+)?$/.test(t)
}, "请输入正确的格式，多个注单号以 '|' 号隔开"), $.validator.addMethod("positive", function(t, e) {
    return this.optional(e) || /^\d+(\.\d+)?$/.test(t) && 0 < t
}, "请输入大于0的数"), $.validator.addMethod("positivedigits", function(t, e) {
    return this.optional(e) || /^\d+$/.test(t) && 0 < t
}, "请输入大于0的整数"), $.validator.addMethod("nonnegative", function(t, e, i) {
    return this.optional(e) || /^\d+(\.\d+)?$/.test(t) && 0 <= t
}, "请输入一个非负数"), $.validator.addMethod("lessthan", function(t, e, i) {
    i = (i = $.trim($(i).val())) ? parseFloat(i) : null;
    return t = parseFloat(t), this.optional(e) || !i || t <= i
}, "搜索的最小值不能超过最大值！"), $.validator.addMethod("digitonly", function(t, e) {
    return this.optional(e) || /^\d+$/.test(t)
}, "只能输入数字"), $.validator.addMethod("integer", function(t, e) {
    return this.optional(e) || /^-?\d+$/.test(t)
}, "请输入整数"), $.validator.addMethod("lessthan20", function(t, e, i) {
    return this.optional(e) || /^([0-9]|1[0-9]|20)$/.test(t)
}, "请输入数字0-20"), $.validator.addMethod("RateSetting", function(t, e, i) {
    var n = $(e).attr("markeytypeid");
    if (t <= G.maxOddsSetting[n]) return this.optional(e) || t
}, function(t, e, i) {
    return $(e).attr("itemname") + "最高賠率不能大于" + G.maxOddsSetting[$(e).attr("markeytypeid")]
}), G.InitHash = $("#nav li:eq(1) a").attr("href"), G.audio = G.util.getCookie("audio") || 0, G.remindtime = G.util.getCookie("remindtime") || 10, G.marketTypeId = {
    guanyh: [
        ["2001"],
        ["2002", "2003"]
    ],
    liangm: [
        ["2012", "2013"],
        ["2032", "2033"],
        ["2052", "2053"],
        ["2072", "2073"],
        ["2092", "2093"],
        ["2022", "2023"],
        ["2042", "2043"],
        ["2062", "2063"],
        ["2082", "2083"],
        ["2102", "2103"],
        ["2002", "2003", "2014", "2024", "2034", "2044", "2054"]
    ],
    "1to5": [
        ["2012", "2013", "2014", "2011"],
        ["2042", "2043", "2044", "2041"],
        ["2022", "2023", "2024", "2021"],
        ["2052", "2053", "2054", "2051"],
        ["2032", "2033", "2034", "2031"]
    ],
    "6to10": [
        ["2062", "2063", "2061"],
        ["2092", "2093", "2091"],
        ["2072", "2073", "2071"],
        ["2102", "2103", "2101"],
        ["2082", "2083", "2081"]
    ]
}, G.betnoMapping = {
    200103: ["冠亚和", "3"],
    200104: ["冠亚和", "4"],
    200105: ["冠亚和", "5"],
    200106: ["冠亚和", "6"],
    200107: ["冠亚和", "7"],
    200108: ["冠亚和", "8"],
    200109: ["冠亚和", "9"],
    200110: ["冠亚和", "10"],
    200111: ["冠亚和", "11"],
    200112: ["冠亚和", "12"],
    200113: ["冠亚和", "13"],
    200114: ["冠亚和", "14"],
    200115: ["冠亚和", "15"],
    200116: ["冠亚和", "16"],
    200117: ["冠亚和", "17"],
    200118: ["冠亚和", "18"],
    200119: ["冠亚和", "19"],
    200201: ["冠亚和", "冠亚大"],
    200202: ["冠亚和", "冠亚小"],
    200301: ["冠亚和", "冠亚单"],
    200302: ["冠亚和", "冠亚双"],
    201101: ["冠军", "1"],
    201102: ["冠军", "2"],
    201103: ["冠军", "3"],
    201104: ["冠军", "4"],
    201105: ["冠军", "5"],
    201106: ["冠军", "6"],
    201107: ["冠军", "7"],
    201108: ["冠军", "8"],
    201109: ["冠军", "9"],
    201110: ["冠军", "10"],
    201201: ["冠军", "大"],
    201202: ["冠军", "小"],
    201301: ["冠军", "单"],
    201302: ["冠军", "双"],
    201401: ["冠军", "龙"],
    201402: ["冠军", "虎"],
    202101: ["亚军", "1"],
    202102: ["亚军", "2"],
    202103: ["亚军", "3"],
    202104: ["亚军", "4"],
    202105: ["亚军", "5"],
    202106: ["亚军", "6"],
    202107: ["亚军", "7"],
    202108: ["亚军", "8"],
    202109: ["亚军", "9"],
    202110: ["亚军", "10"],
    202201: ["亚军", "大"],
    202202: ["亚军", "小"],
    202301: ["亚军", "单"],
    202302: ["亚军", "双"],
    202401: ["亚军", "龙"],
    202402: ["亚军", "虎"],
    203101: ["第三名", "1"],
    203102: ["第三名", "2"],
    203103: ["第三名", "3"],
    203104: ["第三名", "4"],
    203105: ["第三名", "5"],
    203106: ["第三名", "6"],
    203107: ["第三名", "7"],
    203108: ["第三名", "8"],
    203109: ["第三名", "9"],
    203110: ["第三名", "10"],
    203201: ["第三名", "大"],
    203202: ["第三名", "小"],
    203301: ["第三名", "单"],
    203302: ["第三名", "双"],
    203401: ["第三名", "龙"],
    203402: ["第三名", "虎"],
    204101: ["第四名", "1"],
    204102: ["第四名", "2"],
    204103: ["第四名", "3"],
    204104: ["第四名", "4"],
    204105: ["第四名", "5"],
    204106: ["第四名", "6"],
    204107: ["第四名", "7"],
    204108: ["第四名", "8"],
    204109: ["第四名", "9"],
    204110: ["第四名", "10"],
    204201: ["第四名", "大"],
    204202: ["第四名", "小"],
    204301: ["第四名", "单"],
    204302: ["第四名", "双"],
    204401: ["第四名", "龙"],
    204402: ["第四名", "虎"],
    205101: ["第五名", "1"],
    205102: ["第五名", "2"],
    205103: ["第五名", "3"],
    205104: ["第五名", "4"],
    205105: ["第五名", "5"],
    205106: ["第五名", "6"],
    205107: ["第五名", "7"],
    205108: ["第五名", "8"],
    205109: ["第五名", "9"],
    205110: ["第五名", "10"],
    205201: ["第五名", "大"],
    205202: ["第五名", "小"],
    205301: ["第五名", "单"],
    205302: ["第五名", "双"],
    205401: ["第五名", "龙"],
    205402: ["第五名", "虎"],
    206101: ["第六名", "1"],
    206102: ["第六名", "2"],
    206103: ["第六名", "3"],
    206104: ["第六名", "4"],
    206105: ["第六名", "5"],
    206106: ["第六名", "6"],
    206107: ["第六名", "7"],
    206108: ["第六名", "8"],
    206109: ["第六名", "9"],
    206110: ["第六名", "10"],
    206201: ["第六名", "大"],
    206202: ["第六名", "小"],
    206301: ["第六名", "单"],
    206302: ["第六名", "双"],
    207101: ["第七名", "1"],
    207102: ["第七名", "2"],
    207103: ["第七名", "3"],
    207104: ["第七名", "4"],
    207105: ["第七名", "5"],
    207106: ["第七名", "6"],
    207107: ["第七名", "7"],
    207108: ["第七名", "8"],
    207109: ["第七名", "9"],
    207110: ["第七名", "10"],
    207201: ["第七名", "大"],
    207202: ["第七名", "小"],
    207301: ["第七名", "单"],
    207302: ["第七名", "双"],
    208101: ["第八名", "1"],
    208102: ["第八名", "2"],
    208103: ["第八名", "3"],
    208104: ["第八名", "4"],
    208105: ["第八名", "5"],
    208106: ["第八名", "6"],
    208107: ["第八名", "7"],
    208108: ["第八名", "8"],
    208109: ["第八名", "9"],
    208110: ["第八名", "10"],
    208201: ["第八名", "大"],
    208202: ["第八名", "小"],
    208301: ["第八名", "单"],
    208302: ["第八名", "双"],
    209101: ["第九名", "1"],
    209102: ["第九名", "2"],
    209103: ["第九名", "3"],
    209104: ["第九名", "4"],
    209105: ["第九名", "5"],
    209106: ["第九名", "6"],
    209107: ["第九名", "7"],
    209108: ["第九名", "8"],
    209109: ["第九名", "9"],
    209110: ["第九名", "10"],
    209201: ["第九名", "大"],
    209202: ["第九名", "小"],
    209301: ["第九名", "单"],
    209302: ["第九名", "双"],
    210101: ["第十名", "1"],
    210102: ["第十名", "2"],
    210103: ["第十名", "3"],
    210104: ["第十名", "4"],
    210105: ["第十名", "5"],
    210106: ["第十名", "6"],
    210107: ["第十名", "7"],
    210108: ["第十名", "8"],
    210109: ["第十名", "9"],
    210110: ["第十名", "10"],
    210201: ["第十名", "大"],
    210202: ["第十名", "小"],
    210301: ["第十名", "单"],
    210302: ["第十名", "双"],
    260101: ["番摊", "1番"],
    260102: ["番摊", "2番"],
    260103: ["番摊", "3番"],
    260104: ["番摊", "4番"],
    260201: ["番摊", "大"],
    260202: ["番摊", "小"],
    260301: ["番摊", "单"],
    260302: ["番摊", "双"],
    260611: ["番摊", "1正"],
    260612: ["番摊", "2正"],
    260613: ["番摊", "3正"],
    260614: ["番摊", "4正"],
    260812: ["番摊", "1-2角"],
    260823: ["番摊", "2-3角"],
    260834: ["番摊", "3-4角"],
    260841: ["番摊", "1-4角"],
    260911: ["番摊", "123中"],
    260912: ["番摊", "124中"],
    260913: ["番摊", "134中"],
    260914: ["番摊", "234中"],
    260712: ["番摊", "1念2"],
    260713: ["番摊", "1念3"],
    260714: ["番摊", "1念4"],
    260721: ["番摊", "2念1"],
    260723: ["番摊", "2念3"],
    260724: ["番摊", "2念4"],
    260731: ["番摊", "3念1"],
    260732: ["番摊", "3念2"],
    260734: ["番摊", "3念4"],
    260741: ["番摊", "4念1"],
    260742: ["番摊", "4念2"],
    260743: ["番摊", "4念3"]
}, G.monitorControlSelectedBet = {
    1: ["2001", "2011", "2021", "2031", "2041", "2051", "2061", "2071", "2081", "2091", "2101"],
    2: ["2002", "2003", "2012", "2013", "2014", "2024", "2034", "2044", "2054", "2032", "2033", "2052", "2053", "2072", "2073", "2092", "2093", "2022", "2023", "2042", "2043", "2062", "2063", "2082", "2083", "2102", "2103"],
    3: [],
    4: [],
    5: [],
    6: [],
    7: [],
    8: []
}, G.tiaopei_DeltaList = [1e-4, 2e-4, 3e-4, 5e-4, .001, .002, .003, .005, .01, .02, .03, .05, .1, .2, .3, .5, "0.0000", 1, 2, 3, 5], G.tiaoPeiListRow = [201, 202, 203, 204, 205, 206, 207, 208, 209, 210], G.tiaoPeiListItem = [201, 202, 301, 302, 401, 402, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110], G.dict = {
    level_name: {
        0: "总控",
        1: "公司",
        2: "一级代理",
        3: "二级代理",
        4: "三级代理",
        5: "四级代理",
        6: "五级代理",
        7: "六级代理",
        8: "七级代理",
        9: "八级代理",
        10: "九级代理",
        11: "会员"
    },
    handicap_name: {
        0: "赔差",
        1: "A",
        2: "B",
        3: "C",
        4: "D",
        5: "E",
        6: "F",
        7: "G",
        8: "H",
        9: "I"
    },
    market_category_id: {
        2001: "冠亚和",
        2002: "冠亚和大小",
        2003: "冠亚和单双",
        2011: "冠亚,3～10单码",
        2012: "1～10两面",
        2014: "1～5龙虎",
        2601: "番摊(番)",
        2606: "番摊(正)",
        2607: "番摊(念)",
        2608: "番摊(角)",
        2603: "番摊(单双)",
        2602: "番摊(大小)",
        2609: "番摊(三门)",
        21001: "冠亚,3～10单码",
        21002: "1～10两面",
        21003: "1～5龙虎",
        21004: "冠亚和大",
        21005: "冠亚和小",
        21006: "冠亚和单",
        21007: "冠亚和双",
        21008: "冠亚和3/4/18/19",
        21009: "冠亚和5/6/16/17",
        21010: "冠亚和7/8/14/15",
        21011: "冠亚和9/10/12/13",
        21012: "冠亚和11"
    },
    type_id: {
        2011: "冠军",
        2021: "亚军",
        2031: "第三名",
        2041: "第四名",
        2051: "第五名",
        2061: "第六名",
        2071: "第七名",
        2081: "第八名",
        2091: "第九名",
        2101: "第十名",
        20121: "1～10大小",
        20122: "1～10单双",
        2001: "冠亚和",
        2002: "冠亚和大小",
        2003: "冠亚和单双",
        2012: "1～10两面",
        2014: "1～5龙虎",
        2601: "番摊(番)",
        2606: "番摊(正)",
        2607: "番摊(念)",
        2608: "番摊(角)",
        2603: "番摊(单双)",
        2602: "番摊(大小)",
        2609: "番摊(三门)"
    },
    monitor: {
        0: {
            name: "冠亚和",
            link: "#!monitor",
            module: "guanyh"
        },
        1: {
            name: "两面盘",
            link: "#!monitor.liangm|liangm?link=liangm",
            module: "liangm"
        },
        2: {
            name: "1-5",
            link: "#!monitor.1to5|1to5?link=1to5",
            module: "1to5"
        },
        3: {
            name: "6-10",
            link: "#!monitor.6to10|6to10?link=6to10",
            module: "6to10"
        },
        4: {
            name: "番摊",
            link: "#!monitor",
            module: "fant"
        }
    },
    tiaoPeiPre: {
        101: "第一球",
        102: "第二球",
        103: "第三球",
        104: "第四球",
        105: "第五球",
        201: "冠军",
        202: "亚军",
        203: "第三名",
        204: "第四名",
        205: "第五名",
        206: "第六名",
        207: "第七名",
        208: "第八名",
        209: "第九名",
        210: "第十名",
        301: "第一球",
        302: "第二球",
        303: "第三球",
        304: "第四球",
        305: "第五球",
        306: "第六球",
        307: "第七球",
        308: "第八球",
        401: "第一球",
        402: "第二球",
        403: "第三球",
        404: "第四球",
        405: "第五球",
        406: "第六球",
        407: "第七球",
        408: "第八球",
        501: "冠军",
        502: "亚军",
        503: "第三名",
        504: "第四名",
        505: "第五名",
        506: "第六名",
        507: "第七名",
        508: "第八名",
        509: "第九名",
        510: "第十名",
        601: "第一球",
        602: "第二球",
        603: "第三球",
        604: "第四球",
        605: "第五球",
        701: "第一球",
        702: "第二球",
        703: "第三球",
        704: "第四球",
        705: "第五球",
        706: "第六球",
        707: "第七球",
        708: "第八球",
        801: "冠军",
        802: "亚军",
        803: "第三名",
        804: "第四名",
        805: "第五名",
        806: "第六名",
        807: "第七名",
        808: "第八名",
        809: "第九名",
        810: "第十名",
        901: "冠军",
        902: "亚军",
        903: "第三名",
        904: "第四名",
        905: "第五名",
        906: "第六名",
        907: "第七名",
        908: "第八名",
        909: "第九名",
        910: "第十名",
        1001: "第一球",
        1002: "第二球",
        1003: "第三球",
        1004: "第四球",
        1005: "第五球"
    },
    market_type_id: {
        21001: "冠亚,3～10单码",
        21002: "1～10两面",
        21003: "1～5龙虎",
        21004: "冠亚和大",
        21005: "冠亚和小",
        21006: "冠亚和单",
        21007: "冠亚和双",
        21008: "冠亚和3/4/18/19",
        21009: "冠亚和5/6/16/17",
        21010: "冠亚和7/8/14/15",
        21011: "冠亚和9/10/12/13",
        21012: "冠亚和11"
    },
    water_market_type_id: {
        21001: "冠亚,3～10单码",
        21002: "1～10两面",
        21003: "1～5龙虎",
        21004: "冠亚和大",
        21005: "冠亚和小",
        21006: "冠亚和单",
        21007: "冠亚和双",
        21008: "冠亚和",
        21009: "冠亚和5/6/16/17",
        21010: "冠亚和7/8/14/15",
        21011: "冠亚和9/10/12/13",
        21012: "冠亚和11"
    },
    quicklimit_name: {
        1: "单码项 ( 1~8单码、1~5单码、冠亚、3~10单码、长牌... )",
        2: "面项 ( 1~8两面、1~10两面、龙虎、三军... )",
        3: "连码项（任选二、任选三…）",
        4: "杂项 ( 方位、豹子、冠亚和、正码、全骰、围骰... )"
    },
    digits: {
        1: "个",
        2: "十",
        3: "百",
        4: "千",
        5: "万",
        6: "十万",
        7: "百万",
        8: "千万",
        9: "亿",
        10: "十亿",
        11: "百亿"
    }
}, G.map = {
    account: {
        list: ["/Htmls/Account/list.html", "/Member/GetMemberList"],
        account_basic: ["/Htmls/Account/account_basic.html", "/Member/GetMemberSetting", G.format.account_basic],
        account_returnwater: ["/Htmls/Account/account_returnwater.html", "/Member/GetMemberQuickLimitWater", G.format.account_returnwater]
    },
    monitor: {
        monitor: ["/Htmls/Monitor/monitor.html", "/Monitor/GetPageInit", function(t, e) {
            return G.format.monitor(t, e, G.marketTypeId.guanyh)
        }, {
            statMoney: 1,
            MarketTypeIds: G.util.joinMarketTypeId(G.marketTypeId.guanyh),
            Link: "guanyh"
        }],
        liangm: ["/Htmls/Monitor/liangm.html", "/Monitor/GetPageInit", function(t, e) {
            return G.format.monitor(t, e, G.marketTypeId.liangm)
        }, {
            statMoney: 1,
            MarketTypeIds: G.util.joinMarketTypeId(G.marketTypeId.liangm),
            Link: "liangm"
        }],
        "1to5": ["/Htmls/Monitor/ball.html", "/Monitor/GetPageInit", function(t, e) {
            return G.format.monitor(t, e, G.marketTypeId["1to5"])
        }, {
            statMoney: 1,
            MarketTypeIds: G.util.joinMarketTypeId(G.marketTypeId["1to5"]),
            Link: "6to10"
        }],
        "6to10": ["/Htmls/Monitor/ball.html", "/Monitor/GetPageInit", function(t, e) {
            return G.format.monitor(t, e, G.marketTypeId["6to10"])
        }, {
            statMoney: 1,
            MarketTypeIds: G.util.joinMarketTypeId(G.marketTypeId["6to10"]),
            Link: "1to5"
        }],
        detail: ["/Htmls/Monitor/betdetail.html", "/Monitor/GetBetList"],
        companysellbet: ["/Htmls/Monitor/company-sell.html", "/Monitor/GetSellOddsAndWater"],
        sellbet: ["/Htmls/Monitor/sell.html", "/Monitor/GetSellOddsAndWater"],
        tiaopei: ["/Htmls/Monitor/tiaopei.html", "/Monitor/GetQuickOdds", G.format.tiaopei],
        betlist: ["/Htmls/Monitor/betlist.html", "/Monitor/GetRealBetList"]
    },
    stat: {
        stat: ["/Htmls/Stat/stat.html", "/Stat/GetBetData", G.format.stat, {
            marketTypeIds: 2011,
            link: 1
        }],
        detail: ["/Htmls/Stat/detail.html", "/Stat/SellDetailInitial"]
    },
    oddslog: {
        oddslog: ["/Htmls/OddsLog/oddslog.html", ""],
        dialog_oddslog: ["/Htmls/OddsLog/dialog.oddslog.html", "/SystemLog/GetOddsChangeMarquee?isLatest=0"]
    },
    result: ["/Htmls/DrawResult/result.html", "/DrawResult/GetResultList"],
    setting: {
        basic: ["/Htmls/Setting/basic.html", "/SettingBasic/GetBasicSetting"],
        odds: ["/Htmls/Setting/odds.html", "/SettingOddsWater/GetSettingOdds", G.format.setting_odds],
        betlimit: ["/Htmls/Setting/betlimit.html", "/SettingBetLimit/GetSetting"],
        oddsdrop: ["/Htmls/Setting/oddsdrop.html", "/SettingOddsReduce/GetSettingOddsAutoReduce"],
        oddsreduce: ["/Htmls/Setting/oddsreduce.html", "/SettingOddsReduce/GetSettingOddsReduce", G.format.oddsreduce],
        oddsreduce2: ["/Htmls/Setting/oddsreduce2.html", "/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce", G.format.oddsreduce],
        sell: ["/Htmls/Setting/sell.html", "/SettingSell/GetSettingSellData"],
        other: ["/Htmls/Setting/other.html", "/SettingExtra/GetExtraSetting"],
        oddslog: ["/Htmls/OddsLog/oddslog.html", ""],
        blank: ["/Htmls/Setting/blank.html", ""]
    },
    rule: ["/" + SID + "/App/Rule"],
    info: ["/Htmls/info.html", "/Member/GetPersonalSettingInfo"],
    securityInfo: ["/Htmls/SecurityInfo/securityinfo.html", "/Member/GetMemberSecurityInfo"],
    betpackagelist: ["/Htmls/Report/betpackagelist.html", "/App/GetPackageBets"]
}, G.hashFn = {
    supper: function() {
        var i = $("#nav li");
        return function(t) {
            var e = t.module;
            G.util.load({
                bd: main.scrollTop(0),
                module: e,
                param: t.param || {},
                html: t.html,
                json: t.json,
                hash: t.hash
            }), i.filter("[name=" + e + "]").addClass("active").siblings().removeClass("active")
        }
    }()
}, $.each(G.map, function(t) {
    G.hashFn[t] = G.hashFn.supper
}), $.validator.setDefaults({
    focusInvalid: !1,
    onfocusout: !1,
    onkeyup: !1,
    showErrors: function(t, e) {
        e.length && (e[0].element.focus(), layer.tips(e[0].message, e[0].element))
    }
}), layer.config({
    anim: -1,
    success: function(t, e) {
        $(".layui-layer-btn a:eq(0)", t).focus()
    },
    beforeClose: function(t) {
        $("[name=module]", t).each(function() {
            G.util.destroy(G.instance[this.id])
        })
    }
}), $.each(layer, function(t, e) {
    $[t] || ($[t] = e)
}), $.extend($, {
    dialog: function(e) {
        G.util.load({
            module: e.module,
            param: e.param,
            html: e.html,
            json: e.json,
            jsonSuccess: e.jsonSuccess,
            success: function(t, a) {
                layer.open({
                    skin: "layer-custom",
                    type: 1,
                    title: e.title,
                    closeBtn: 1,
                    area: [e.width || "auto", e.height || "auto"],
                    shadeClose: !0,
                    content: t,
                    cancel: e.cancel,
                    success: function(t, n) {
                        $(".layui-layer-btn a:eq(0)", t).focus(), $("div[name=module]", t).each(function() {
                            var e = this,
                                i = (this.json = a, this.id);
                            require([$(this).attr("use")], function(t) {
                                G.instance[i] = new t(e), G.instance[i].INDEX = n, G.instance[i].init()
                            })
                        })
                    },
                    beforeClose: function(t) {
                        $("[name=module]", t).each(function() {
                            G.util.destroy(G.instance[this.id])
                        })
                    }
                })
            }
        })
    },
    unparam: function(t) {
        if ("" == t || t == undefined) return {};
        for (var e, i = t.split("&"), n = i.length, a = 0, r = {}; a < n; a++) r[(e = i[a].split("="))[0]] = e[1] ? decodeURIComponent(e[1]) : "";
        return r
    }
}), ! function(global, setTimeout) {
    var req, s, head, baseElement, dataMain, src, interactiveScript, currentlyAddingScript, mainScript, subPath, version = "2.3.6",
        commentRegExp = /\/\*[\s\S]*?\*\/|([^:"'=]|^)\/\/.*$/gm,
        cjsRequireRegExp = /[^.]\s*require\s*\(\s*["']([^'"\s]+)["']\s*\)/g,
        jsSuffixRegExp = /\.js$/,
        currDirRegExp = /^\.\//,
        op = Object.prototype,
        ostring = op.toString,
        hasOwn = op.hasOwnProperty,
        isBrowser = !("undefined" == typeof window || "undefined" == typeof navigator || !window.document),
        isWebWorker = !isBrowser && "undefined" != typeof importScripts,
        readyRegExp = isBrowser && "PLAYSTATION 3" === navigator.platform ? /^complete$/ : /^(complete|loaded)$/,
        defContextName = "_",
        isOpera = "undefined" != typeof opera && "[object Opera]" === opera.toString(),
        contexts = {},
        cfg = {},
        globalDefQueue = [],
        useInteractive = !1;

    function commentReplace(t, e) {
        return e || ""
    }

    function isFunction(t) {
        return "[object Function]" === ostring.call(t)
    }

    function isArray(t) {
        return "[object Array]" === ostring.call(t)
    }

    function each(t, e) {
        var i;
        if (t)
            for (i = 0; i < t.length && (!t[i] || !e(t[i], i, t)); i += 1);
    }

    function eachReverse(t, e) {
        var i;
        if (t)
            for (i = t.length - 1; - 1 < i && (!t[i] || !e(t[i], i, t)); --i);
    }

    function hasProp(t, e) {
        return hasOwn.call(t, e)
    }

    function getOwn(t, e) {
        return hasProp(t, e) && t[e]
    }

    function eachProp(t, e) {
        for (var i in t)
            if (hasProp(t, i) && e(t[i], i)) break
    }

    function mixin(i, t, n, a) {
        t && eachProp(t, function(t, e) {
            !n && hasProp(i, e) || (!a || "object" != typeof t || !t || isArray(t) || isFunction(t) || t instanceof RegExp ? i[e] = t : (i[e] || (i[e] = {}), mixin(i[e], t, n, a)))
        })
    }

    function bind(t, e) {
        return function() {
            return e.apply(t, arguments)
        }
    }

    function scripts() {
        return document.getElementsByTagName("script")
    }

    function defaultOnError(t) {
        throw t
    }

    function getGlobal(t) {
        var e;
        return t && (e = global, each(t.split("."), function(t) {
            e = e[t]
        }), e)
    }

    function makeError(t, e, i, n) {
        e = new Error(e + "\nhttps://requirejs.org/docs/errors.html#" + t);
        return e.requireType = t, e.requireModules = n, i && (e.originalError = i), e
    }
    if (void 0 === define) {
        if (void 0 !== requirejs) {
            if (isFunction(requirejs)) return;
            cfg = requirejs, requirejs = void 0
        }
        void 0 === require || isFunction(require) || (cfg = require, require = void 0), req = requirejs = function(t, e, i, n) {
            var a, r = defContextName;
            return isArray(t) || "string" == typeof t || (a = t, isArray(e) ? (t = e, e = i, i = n) : t = []), a && a.context && (r = a.context), n = (n = getOwn(contexts, r)) || (contexts[r] = req.s.newContext(r)), a && n.configure(a), n.require(t, e, i)
        }, req.config = function(t) {
            return req(t)
        }, req.nextTick = void 0 !== setTimeout ? function(t) {
            setTimeout(t, 4)
        } : function(t) {
            t()
        }, require = require || req, req.version = version, req.jsExtRegExp = /^\/|:|\?|\.js$/, req.isBrowser = isBrowser, s = req.s = {
            contexts: contexts,
            newContext: newContext
        }, req({}), each(["toUrl", "undef", "defined", "specified"], function(e) {
            req[e] = function() {
                var t = contexts[defContextName];
                return t.require[e].apply(t, arguments)
            }
        }), isBrowser && (head = s.head = document.getElementsByTagName("head")[0], baseElement = document.getElementsByTagName("base")[0], baseElement) && (head = s.head = baseElement.parentNode), req.onError = defaultOnError, req.createNode = function(t, e, i) {
            var n = t.xhtml ? document.createElementNS("http://www.w3.org/1999/xhtml", "html:script") : document.createElement("script");
            return n.type = t.scriptType || "text/javascript", n.charset = "utf-8", n["async"] = !0, n
        }, req.load = function(t, e, i) {
            var n, a = t && t.config || {};
            if (isBrowser) return (n = req.createNode(a, e, i)).setAttribute("data-requirecontext", t.contextName), n.setAttribute("data-requiremodule", e), !n.attachEvent || n.attachEvent.toString && n.attachEvent.toString().indexOf("[native code") < 0 || isOpera ? (n.addEventListener("load", t.onScriptLoad, !1), n.addEventListener("error", t.onScriptError, !1)) : (useInteractive = !0, n.attachEvent("onreadystatechange", t.onScriptLoad)), n.src = i, a.onNodeCreated && a.onNodeCreated(n, a, e, i), currentlyAddingScript = n, baseElement ? head.insertBefore(n, baseElement) : head.appendChild(n), currentlyAddingScript = null, n;
            if (isWebWorker) try {
                setTimeout(function() {}, 0), importScripts(i), t.completeLoad(e)
            } catch (n) {
                t.onError(makeError("importscripts", "importScripts failed for " + e + " at " + i, n, [e]))
            }
        }, isBrowser && !cfg.skipDataMain && eachReverse(scripts(), function(t) {
            if (head = head || t.parentNode, dataMain = t.getAttribute("data-main")) return mainScript = dataMain, cfg.baseUrl || -1 !== mainScript.indexOf("!") || (mainScript = (src = mainScript.split("/")).pop(), subPath = src.length ? src.join("/") + "/" : "./", cfg.baseUrl = subPath), mainScript = mainScript.replace(jsSuffixRegExp, ""), req.jsExtRegExp.test(mainScript) && (mainScript = dataMain), cfg.deps = cfg.deps ? cfg.deps.concat(mainScript) : [mainScript], !0
        }), define = function(t, i, e) {
            var n, a;
            "string" != typeof t && (e = i, i = t, t = null), isArray(i) || (e = i, i = null), !i && isFunction(e) && (i = [], e.length) && (e.toString().replace(commentRegExp, commentReplace).replace(cjsRequireRegExp, function(t, e) {
                i.push(e)
            }), i = (1 === e.length ? ["require"] : ["require", "exports", "module"]).concat(i)), useInteractive && (n = currentlyAddingScript || getInteractiveScript()) && (t = t || n.getAttribute("data-requiremodule"), a = contexts[n.getAttribute("data-requirecontext")]), a ? (a.defQueue.push([t, i, e]), a.defQueueMap[t] = !0) : globalDefQueue.push([t, i, e])
        }, define.amd = {
            jQuery: !0
        }, req.exec = function(text) {
            return eval(text)
        }, req(cfg)
    }

    function newContext(l) {
        var e, t, h, u, i, v = {
                waitSeconds: 7,
                baseUrl: "./",
                paths: {},
                bundles: {},
                pkgs: {},
                shim: {},
                config: {}
            },
            d = {},
            c = {},
            n = {},
            f = [],
            p = {},
            a = {},
            m = {},
            g = 1,
            y = 1;

        function b(t, e, i) {
            var n, a, r, o, s, l, u, d, c, h = e && e.split("/"),
                f = v.map,
                p = f && f["*"];
            if (t) {
                e = (t = t.split("/")).length - 1, v.nodeIdCompat && jsSuffixRegExp.test(t[e]) && (t[e] = t[e].replace(jsSuffixRegExp, ""));
                for (var m = t = "." === t[0].charAt(0) && h ? h.slice(0, h.length - 1).concat(t) : t, g, y = 0; y < m.length; y++)
                    if ("." === (g = m[y])) m.splice(y, 1), --y;
                    else if (".." === g) {
                    if (0 === y || 1 === y && ".." === m[2] || ".." === m[y - 1]) continue;
                    0 < y && (m.splice(y - 1, 2), y -= 2)
                }
                t = t.join("/")
            }
            if (i && f && (h || p)) {
                t: for (r = (a = t.split("/")).length; 0 < r; --r) {
                    if (s = a.slice(0, r).join("/"), h)
                        for (o = h.length; 0 < o; --o)
                            if (n = (n = getOwn(f, h.slice(0, o).join("/"))) && getOwn(n, s)) {
                                l = n, u = r;
                                break t
                            }! d && p && getOwn(p, s) && (d = getOwn(p, s), c = r)
                }!l && d && (l = d, u = c),
                l && (a.splice(0, u, l), t = a.join("/"))
            }
            return getOwn(v.pkgs, t) || t
        }

        function x(e) {
            isBrowser && each(scripts(), function(t) {
                if (t.getAttribute("data-requiremodule") === e && t.getAttribute("data-requirecontext") === h.contextName) return t.parentNode.removeChild(t), !0
            })
        }

        function w(t) {
            var e = getOwn(v.paths, t);
            return e && isArray(e) && 1 < e.length && (e.shift(), h.require.undef(t), h.makeRequire(null, {
                skipMap: !0
            })([t]), 1)
        }

        function S(t) {
            var e, i = t ? t.indexOf("!") : -1;
            return -1 < i && (e = t.substring(0, i), t = t.substring(i + 1, t.length)), [e, t]
        }

        function M(t, e, i, n) {
            var a, r, o, s = null,
                l = e ? e.name : null,
                u = t,
                d = !0,
                c = "";
            return t || (d = !1, t = "_@r" + (g += 1)), s = (o = S(t))[0], t = o[1], s && (s = b(s, l, n), r = getOwn(p, s)), t && (s ? c = i ? t : r && r.normalize ? r.normalize(t, function(t) {
                return b(t, l, n)
            }) : -1 === t.indexOf("!") ? b(t, l, n) : t : (s = (o = S(c = b(t, l, n)))[0], c = o[1], i = !0, a = h.nameToUrl(c))), {
                prefix: s,
                name: c,
                parentMap: e,
                unnormalized: !!(t = !s || r || i ? "" : "_unnormalized" + (y += 1)),
                url: a,
                originalName: u,
                isDefine: d,
                id: (s ? s + "!" + c : c) + t
            }
        }

        function C(t) {
            var e = t.id;
            return getOwn(d, e) || (d[e] = new h.Module(t))
        }

        function D(t, e, i) {
            var n = t.id,
                a = getOwn(d, n);
            !hasProp(p, n) || a && !a.defineEmitComplete ? (a = C(t)).error && "error" === e ? i(a.error) : a.on(e, i) : "defined" === e && i(p[n])
        }

        function k(e, t) {
            var i = e.requireModules,
                n = !1;
            t ? t(e) : (each(i, function(t) {
                t = getOwn(d, t);
                t && (t.error = e, t.events.error) && (n = !0, t.emit("error", e))
            }), n || req.onError(e))
        }

        function T() {
            globalDefQueue.length && (each(globalDefQueue, function(t) {
                var e = t[0];
                "string" == typeof e && (h.defQueueMap[e] = !0), f.push(t)
            }), globalDefQueue = [])
        }

        function R(t) {
            delete d[t], delete c[t]
        }

        function G() {
            var n, t = 1e3 * v.waitSeconds,
                o = t && h.startTime + t < (new Date).getTime(),
                a = [],
                r = [],
                s = !1,
                l = !0;
            if (!e) {
                if (e = !0, eachProp(c, function(t) {
                        var e = t.map,
                            i = e.id;
                        if (t.enabled && (e.isDefine || r.push(t), !t.error))
                            if (!t.inited && o) w(i) ? s = n = !0 : (a.push(i), x(i));
                            else if (!t.inited && t.fetched && e.isDefine && (s = !0, !e.prefix)) return l = !1
                    }), o && a.length) return (t = makeError("timeout", "Load timeout for modules: " + a, null, a)).contextName = h.contextName, k(t);
                l && each(r, function(t) {
                    ! function o(n, a, r) {
                        var t = n.map.id;
                        n.error ? n.emit("error", n.error) : (a[t] = !0, each(n.depMaps, function(t, e) {
                            var t = t.id,
                                i = getOwn(d, t);
                            !i || n.depMatched[e] || r[t] || (getOwn(a, t) ? (n.defineDep(e, p[t]), n.check()) : o(i, a, r))
                        }), r[t] = !0)
                    }(t, {}, {})
                }), o && !n || !s || !isBrowser && !isWebWorker || (i = i || setTimeout(function() {
                    i = 0, G()
                }, 50)), e = !1
            }
        }

        function o(t) {
            hasProp(p, t[0]) || C(M(t[0], null, !0)).init(t[1], t[2])
        }

        function r(t, e, i, n) {
            t.detachEvent && !isOpera ? n && t.detachEvent(n, e) : t.removeEventListener(i, e, !1)
        }

        function s(t) {
            t = t.currentTarget || t.srcElement;
            return r(t, h.onScriptLoad, "load", "onreadystatechange"), r(t, h.onScriptError, "error"), {
                node: t,
                id: t && t.getAttribute("data-requiremodule")
            }
        }

        function $() {
            var t;
            for (T(); f.length;) {
                if (null === (t = f.shift())[0]) return k(makeError("mismatch", "Mismatched anonymous define() module: " + t[t.length - 1]));
                o(t)
            }
            h.defQueueMap = {}
        }
        return u = {
            require: function(t) {
                return t.require || (t.require = h.makeRequire(t.map))
            },
            exports: function(t) {
                if (t.usingExports = !0, t.map.isDefine) return t.exports ? p[t.map.id] = t.exports : t.exports = p[t.map.id] = {}
            },
            module: function(t) {
                return t.module || (t.module = {
                    id: t.map.id,
                    uri: t.map.url,
                    config: function() {
                        return getOwn(v.config, t.map.id) || {}
                    },
                    exports: t.exports || (t.exports = {})
                })
            }
        }, (t = function(t) {
            this.events = getOwn(n, t.id) || {}, this.map = t, this.shim = getOwn(v.shim, t.id), this.depExports = [], this.depMaps = [], this.depMatched = [], this.pluginMaps = {}, this.depCount = 0
        }).prototype = {
            init: function(t, e, i, n) {
                n = n || {}, this.inited || (this.factory = e, i ? this.on("error", i) : this.events.error && (i = bind(this, function(t) {
                    this.emit("error", t)
                })), this.depMaps = t && t.slice(0), this.errback = i, this.inited = !0, this.ignore = n.ignore, n.enabled || this.enabled ? this.enable() : this.check())
            },
            defineDep: function(t, e) {
                this.depMatched[t] || (this.depMatched[t] = !0, --this.depCount, this.depExports[t] = e)
            },
            fetch: function() {
                if (!this.fetched) {
                    this.fetched = !0, h.startTime = (new Date).getTime();
                    var t = this.map;
                    if (!this.shim) return t.prefix ? this.callPlugin() : this.load();
                    h.makeRequire(this.map, {
                        enableBuildCallback: !0
                    })(this.shim.deps || [], bind(this, function() {
                        return t.prefix ? this.callPlugin() : this.load()
                    }))
                }
            },
            load: function() {
                var t = this.map.url;
                a[t] || (a[t] = !0, h.load(this.map.id, t))
            },
            check: function() {
                if (this.enabled && !this.enabling) {
                    var t, e, i, n = this.map.id,
                        a = this.depExports,
                        r = this.exports,
                        o = this.factory;
                    if (this.inited) {
                        if (this.error) this.emit("error", this.error);
                        else if (!this.defining) {
                            if (this.defining = !0, this.depCount < 1 && !this.defined) {
                                if (isFunction(o)) {
                                    if (this.events.error && this.map.isDefine || req.onError !== defaultOnError) try {
                                        r = h.execCb(n, o, a, r)
                                    } catch (e) {
                                        t = e
                                    } else r = h.execCb(n, o, a, r);
                                    if (this.map.isDefine && void 0 === r && ((e = this.module) ? r = e.exports : this.usingExports && (r = this.exports)), t) return t.requireMap = this.map, t.requireModules = this.map.isDefine ? [this.map.id] : null, t.requireType = this.map.isDefine ? "define" : "require", k(this.error = t)
                                } else r = o;
                                this.exports = r, this.map.isDefine && !this.ignore && (p[n] = r, req.onResourceLoad) && (i = [], each(this.depMaps, function(t) {
                                    i.push(t.normalizedMap || t)
                                }), req.onResourceLoad(h, this.map, i)), R(n), this.defined = !0
                            }
                            this.defining = !1, this.defined && !this.defineEmitted && (this.defineEmitted = !0, this.emit("defined", this.exports), this.defineEmitComplete = !0)
                        }
                    } else hasProp(h.defQueueMap, n) || this.fetch()
                }
            },
            callPlugin: function() {
                var s = this.map,
                    l = s.id,
                    t = M(s.prefix);
                this.depMaps.push(t), D(t, "defined", bind(this, function(t) {
                    var r, e, i = getOwn(m, this.map.id),
                        n = this.map.name,
                        a = this.map.parentMap ? this.map.parentMap.name : null,
                        o = h.makeRequire(s.parentMap, {
                            enableBuildCallback: !0
                        });
                    return this.map.unnormalized ? (t.normalize && (n = t.normalize(n, function(t) {
                        return b(t, a, !0)
                    }) || ""), D(e = M(s.prefix + "!" + n, this.map.parentMap, !0), "defined", bind(this, function(t) {
                        this.map.normalizedMap = e, this.init([], function() {
                            return t
                        }, null, {
                            enabled: !0,
                            ignore: !0
                        })
                    })), void((n = getOwn(d, e.id)) && (this.depMaps.push(e), this.events.error && n.on("error", bind(this, function(t) {
                        this.emit("error", t)
                    })), n.enable()))) : i ? (this.map.url = h.nameToUrl(i), void this.load()) : ((r = bind(this, function(t) {
                        this.init([], function() {
                            return t
                        }, null, {
                            enabled: !0
                        })
                    })).error = bind(this, function(t) {
                        this.inited = !0, (this.error = t).requireModules = [l], eachProp(d, function(t) {
                            0 === t.map.id.indexOf(l + "_unnormalized") && R(t.map.id)
                        }), k(t)
                    }), r.fromText = bind(this, function(t, e) {
                        var i = s.name,
                            n = M(i),
                            a = useInteractive;
                        e && (t = e), a && (useInteractive = !1), C(n), hasProp(v.config, l) && (v.config[i] = v.config[l]);
                        try {
                            req.exec(t)
                        } catch (t) {
                            return k(makeError("fromtexteval", "fromText eval for " + l + " failed: " + t, t, [l]))
                        }
                        a && (useInteractive = !0), this.depMaps.push(n), h.completeLoad(i), o([i], r)
                    }), void t.load(s.name, o, r, v))
                })), h.enable(t, this), this.pluginMaps[t.id] = t
            },
            enable: function() {
                (c[this.map.id] = this).enabled = !0, this.enabling = !0, each(this.depMaps, bind(this, function(t, e) {
                    var i, n;
                    if ("string" == typeof t) {
                        if (t = M(t, this.map.isDefine ? this.map : this.map.parentMap, !1, !this.skipMap), this.depMaps[e] = t, n = getOwn(u, t.id)) return void(this.depExports[e] = n(this));
                        this.depCount += 1, D(t, "defined", bind(this, function(t) {
                            this.undefed || (this.defineDep(e, t), this.check())
                        })), this.errback ? D(t, "error", bind(this, this.errback)) : this.events.error && D(t, "error", bind(this, function(t) {
                            this.emit("error", t)
                        }))
                    }
                    n = t.id, i = d[n], hasProp(u, n) || !i || i.enabled || h.enable(t, this)
                })), eachProp(this.pluginMaps, bind(this, function(t) {
                    var e = getOwn(d, t.id);
                    e && !e.enabled && h.enable(t, this)
                })), this.enabling = !1, this.check()
            },
            on: function(t, e) {
                (this.events[t] || (this.events[t] = [])).push(e)
            },
            emit: function(t, e) {
                each(this.events[t], function(t) {
                    t(e)
                }), "error" === t && delete this.events[t]
            }
        }, (h = {
            config: v,
            contextName: l,
            registry: d,
            defined: p,
            urlFetched: a,
            defQueue: f,
            defQueueMap: {},
            Module: t,
            makeModuleMap: M,
            nextTick: req.nextTick,
            onError: k,
            configure: function(t) {
                t.baseUrl && "/" !== t.baseUrl.charAt(t.baseUrl.length - 1) && (t.baseUrl += "/"), "string" == typeof t.urlArgs && (i = t.urlArgs, t.urlArgs = function(t, e) {
                    return (-1 === e.indexOf("?") ? "?" : "&") + i
                });
                var i, n = v.shim,
                    a = {
                        paths: !0,
                        bundles: !0,
                        config: !0,
                        map: !0
                    };
                eachProp(t, function(t, e) {
                    a[e] ? (v[e] || (v[e] = {}), mixin(v[e], t, !0, !0)) : v[e] = t
                }), t.bundles && eachProp(t.bundles, function(t, e) {
                    each(t, function(t) {
                        t !== e && (m[t] = e)
                    })
                }), t.shim && (eachProp(t.shim, function(t, e) {
                    !(t = isArray(t) ? {
                        deps: t
                    } : t).exports && !t.init || t.exportsFn || (t.exportsFn = h.makeShimExports(t)), n[e] = t
                }), v.shim = n), t.packages && each(t.packages, function(t) {
                    var e = (t = "string" == typeof t ? {
                        name: t
                    } : t).name;
                    t.location && (v.paths[e] = t.location), v.pkgs[e] = t.name + "/" + (t.main || "main").replace(currDirRegExp, "").replace(jsSuffixRegExp, "")
                }), eachProp(d, function(t, e) {
                    t.inited || t.map.unnormalized || (t.map = M(e, null, !0))
                }), (t.deps || t.callback) && h.require(t.deps || [], t.callback)
            },
            makeShimExports: function(e) {
                return function() {
                    var t;
                    return (t = e.init ? e.init.apply(global, arguments) : t) || e.exports && getGlobal(e.exports)
                }
            },
            makeRequire: function(r, o) {
                function s(t, e, i) {
                    var n, a;
                    return o.enableBuildCallback && e && isFunction(e) && (e.__requireJsBuild = !0), "string" == typeof t ? isFunction(e) ? k(makeError("requireargs", "Invalid require call"), i) : r && hasProp(u, t) ? u[t](d[r.id]) : req.get ? req.get(h, t, r, s) : (n = M(t, r, !1, !0).id, hasProp(p, n) ? p[n] : k(makeError("notloaded", 'Module name "' + n + '" has not been loaded yet for context: ' + l + (r ? "" : ". Use require([])")))) : ($(), h.nextTick(function() {
                        $(), (a = C(M(null, r))).skipMap = o.skipMap, a.init(t, e, i, {
                            enabled: !0
                        }), G()
                    }), s)
                }
                return o = o || {}, mixin(s, {
                    isBrowser: isBrowser,
                    toUrl: function(t) {
                        var e, i = t.lastIndexOf("."),
                            n = t.split("/")[0];
                        return -1 !== i && ("." !== n && ".." !== n || 1 < i) && (e = t.substring(i, t.length), t = t.substring(0, i)), h.nameToUrl(b(t, r && r.id, !0), e, !0)
                    },
                    defined: function(t) {
                        return hasProp(p, M(t, r, !1, !0).id)
                    },
                    specified: function(t) {
                        return t = M(t, r, !1, !0).id, hasProp(p, t) || hasProp(d, t)
                    }
                }), r || (s.undef = function(i) {
                    T();
                    var t = M(i, r, !0),
                        e = getOwn(d, i);
                    e.undefed = !0, x(i), delete p[i], delete a[t.url], delete n[i], eachReverse(f, function(t, e) {
                        t[0] === i && f.splice(e, 1)
                    }), delete h.defQueueMap[i], e && (e.events.defined && (n[i] = e.events), R(i))
                }), s
            },
            enable: function(t) {
                getOwn(d, t.id) && C(t).enable()
            },
            completeLoad: function(t) {
                var e, i, n, a = getOwn(v.shim, t) || {},
                    r = a.exports;
                for (T(); f.length;) {
                    if (null === (i = f.shift())[0]) {
                        if (i[0] = t, e) break;
                        e = !0
                    } else i[0] === t && (e = !0);
                    o(i)
                }
                if (h.defQueueMap = {}, n = getOwn(d, t), !e && !hasProp(p, t) && n && !n.inited) {
                    if (!(!v.enforceDefine || r && getGlobal(r))) return w(t) ? void 0 : k(makeError("nodefine", "No define call for " + t, null, [t]));
                    o([t, a.deps || [], a.exportsFn])
                }
                G()
            },
            nameToUrl: function(t, e, i) {
                var n, a, r, o, s, l = getOwn(v.pkgs, t);
                if (l = getOwn(m, t = l ? l : t)) return h.nameToUrl(l, e, i);
                if (req.jsExtRegExp.test(t)) o = t + (e || "");
                else {
                    for (n = v.paths, r = (a = t.split("/")).length; 0 < r; --r)
                        if (s = getOwn(n, a.slice(0, r).join("/"))) {
                            isArray(s) && (s = s[0]), a.splice(0, r, s);
                            break
                        } o = a.join("/"), o = ("/" === (o += e || (/^data\:|^blob\:|\?/.test(o) || i ? "" : ".js")).charAt(0) || o.match(/^[\w\+\.\-]+:/) ? "" : v.baseUrl) + o
                }
                return v.urlArgs && !/^blob\:/.test(o) ? o + v.urlArgs(t, o) : o
            },
            load: function(t, e) {
                req.load(h, t, e)
            },
            execCb: function(t, e, i, n) {
                return e.apply(n, i)
            },
            onScriptLoad: function(t) {
                "load" !== t.type && !readyRegExp.test((t.currentTarget || t.srcElement).readyState) || (interactiveScript = null, t = s(t), h.completeLoad(t.id))
            },
            onScriptError: function(t) {
                var i, n = s(t);
                if (!w(n.id)) return i = [], eachProp(d, function(t, e) {
                    0 !== e.indexOf("_@r") && each(t.depMaps, function(t) {
                        if (t.id === n.id) return i.push(e), !0
                    })
                }), k(makeError("scripterror", 'Script error for "' + n.id + (i.length ? '", needed by: ' + i.join(", ") : '"'), t, [n.id]))
            }
        }).require = h.makeRequire(), h
    }

    function getInteractiveScript() {
        return interactiveScript && "interactive" === interactiveScript.readyState || eachReverse(scripts(), function(t) {
            if ("interactive" === t.readyState) return interactiveScript = t
        }), interactiveScript
    }
}(this, "undefined" == typeof setTimeout ? void 0 : setTimeout), define("jquery", [], function() {
    return jQuery
}), requirejs.config({
    baseUrl: "/Scripts",
    waitSeconds: 0,
    paths: {
        rcss: "App/Libs/require.css",
        jqueryuisource: "App/Plugins/DatePicker/jquery.ui.min",
        "jquery-timepicker": "App/Plugins/DatePicker/jquery-ui-timepicker.min",
        "jquery-autocomplete": "App/Plugins/Autocomplete/jquery.autocomplete.min",
        "jquery-ui": "App/Plugins/DatePicker/ui.config",
        "jquery-calendar": "App/Plugins/Calendar/jquery.calendar"
    },
    map: {
        "*": {
            css: "rcss"
        }
    },
    shim: {
        jqueryuisource: ["css!App/Plugins/DatePicker/jquery-ui.min.css"],
        "jquery-timepicker": ["css!App/Plugins/DatePicker/jquery-ui-timepicker.min.css"],
        "jquery-autocomplete": ["css!App/Plugins/Autocomplete/jquery.autocomplete.css"],
        "jquery-calendar": ["css!App/Plugins/Calendar/jquery.calendar.css"],
        "jquery-ui": {
            deps: ["jqueryuisource"]
        }
    }
});