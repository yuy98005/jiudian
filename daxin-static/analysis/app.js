function BarrettMu(e) {
    this.modulus = biCopy(e), this.k = biHighIndex(this.modulus) + 1;
    e = new BigInt;
    e.digits[2 * this.k] = 1, this.mu = biDivide(e, this.modulus), this.bkplus1 = new BigInt, this.bkplus1.digits[this.k + 1] = 1, this.modulo = BarrettMu_modulo, this.multiplyMod = BarrettMu_multiplyMod, this.powMod = BarrettMu_powMod
}

function BarrettMu_modulo(e) {
    for (var t = biDivideByRadixPower(e, this.k - 1), t = biDivideByRadixPower(biMultiply(t, this.mu), this.k + 1), i = biSubtract(biModuloByRadixPower(e, this.k + 1), biModuloByRadixPower(biMultiply(t, this.modulus), this.k + 1)), n = 0 <= biCompare(i = i.isNeg ? biAdd(i, this.bkplus1) : i, this.modulus); n;) n = 0 <= biCompare(i = biSubtract(i, this.modulus), this.modulus);
    return i
}

function BarrettMu_multiplyMod(e, t) {
    e = biMultiply(e, t);
    return this.modulo(e)
}

function BarrettMu_powMod(e, t) {
    for (var i = new BigInt, n = (i.digits[0] = 1, e), r = t; 0 != (1 & r.digits[0]) && (i = this.multiplyMod(i, n)), 0 != (r = biShiftRight(r, 1)).digits[0] || 0 != biHighIndex(r);) n = this.multiplyMod(n, n);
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

function setMaxDigits(e) {
    ZERO_ARRAY = new Array(maxDigits = e);
    for (var t = 0; t < ZERO_ARRAY.length; t++) ZERO_ARRAY[t] = 0;
    bigZero = new BigInt, (bigOne = new BigInt).digits[0] = 1
}
setMaxDigits(20);
var dpl10 = 15,
    lr10 = biFromNumber(1e15);

function BigInt(e) {
    this.digits = "boolean" == typeof e && 1 == e ? null : ZERO_ARRAY.slice(0), this.isNeg = !1
}

function biFromDecimal(e) {
    for (var t, i = "-" == e.charAt(0), n = i ? 1 : 0; n < e.length && "0" == e.charAt(n);) ++n;
    if (n == e.length) t = new BigInt;
    else {
        var r = (e.length - n) % dpl10;
        for (0 == r && (r = dpl10), t = biFromNumber(Number(e.substr(n, r))), n += r; n < e.length;) t = biAdd(biMultiply(t, lr10), biFromNumber(Number(e.substr(n, dpl10)))), n += dpl10;
        t.isNeg = i
    }
    return t
}

function biCopy(e) {
    var t = new BigInt(!0);
    return t.digits = e.digits.slice(0), t.isNeg = e.isNeg, t
}

function biFromNumber(e) {
    for (var t = new BigInt, i = (t.isNeg = e < 0, e = Math.abs(e), 0); 0 < e;) t.digits[i++] = e & maxDigitVal, e = Math.floor(e / biRadix);
    return t
}

function reverseStr(e) {
    for (var t = "", i = e.length - 1; - 1 < i; --i) t += e.charAt(i);
    return t
}
var hexatrigesimalToChar = new Array("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z");

function biToString(e, t) {
    for (var i = new BigInt, n = (i.digits[0] = t, biDivideModulo(e, i)), r = hexatrigesimalToChar[n[1].digits[0]]; 1 == biCompare(n[0], bigZero);) n = biDivideModulo(n[0], i), digit = n[1].digits[0], r += hexatrigesimalToChar[n[1].digits[0]];
    return (e.isNeg ? "-" : "") + reverseStr(r)
}

function biToDecimal(e) {
    for (var t = new BigInt, i = (t.digits[0] = 10, biDivideModulo(e, t)), n = String(i[1].digits[0]); 1 == biCompare(i[0], bigZero);) i = biDivideModulo(i[0], t), n += String(i[1].digits[0]);
    return (e.isNeg ? "-" : "") + reverseStr(n)
}
var hexToChar = new Array("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "a", "b", "c", "d", "e", "f");

function digitToHex(e) {
    var t = "";
    for (i = 0; i < 4; ++i) t += hexToChar[15 & e], e >>>= 4;
    return reverseStr(t)
}

function biToHex(e) {
    for (var t = "", i = (biHighIndex(e), biHighIndex(e)); - 1 < i; --i) t += digitToHex(e.digits[i]);
    return t
}

function charToHex(e) {
    e = 48 <= e && e <= 57 ? e - 48 : 65 <= e && e <= 90 ? 10 + e - 65 : 97 <= e && e <= 122 ? 10 + e - 97 : 0;
    return e
}

function hexToDigit(e) {
    for (var t = 0, i = Math.min(e.length, 4), n = 0; n < i; ++n) t = (t <<= 4) | charToHex(e.charCodeAt(n));
    return t
}

function biFromHex(e) {
    for (var t = new BigInt, i = e.length, n = 0; 0 < i; i -= 4, ++n) t.digits[n] = hexToDigit(e.substr(Math.max(i - 4, 0), Math.min(i, 4)));
    return t
}

function biFromString(e, t) {
    var i = "-" == e.charAt(0),
        n = i ? 1 : 0,
        r = new BigInt;
    (s = new BigInt).digits[0] = 1;
    for (var a = e.length - 1; n <= a; a--) var r = biAdd(r, biMultiplyDigit(s, charToHex(e.charCodeAt(a)))),
        s = biMultiplyDigit(s, t);
    return r.isNeg = i, r
}

function biDump(e) {
    return (e.isNeg ? "-" : "") + e.digits.join(" ")
}

function biAdd(e, t) {
    if (e.isNeg != t.isNeg) t.isNeg = !t.isNeg, n = biSubtract(e, t), t.isNeg = !t.isNeg;
    else {
        for (var i, n = new BigInt, r = 0, a = 0; a < e.digits.length; ++a) i = e.digits[a] + t.digits[a] + r, n.digits[a] = i % biRadix, r = Number(biRadix <= i);
        n.isNeg = e.isNeg
    }
    return n
}

function biSubtract(e, t) {
    if (e.isNeg != t.isNeg) t.isNeg = !t.isNeg, n = biAdd(e, t), t.isNeg = !t.isNeg;
    else {
        for (var i, n = new BigInt, r = a = 0; r < e.digits.length; ++r) i = e.digits[r] - t.digits[r] + a, n.digits[r] = i % biRadix, n.digits[r] < 0 && (n.digits[r] += biRadix), a = 0 - Number(i < 0);
        if (-1 == a) {
            for (var a = 0, r = 0; r < e.digits.length; ++r) i = 0 - n.digits[r] + a, n.digits[r] = i % biRadix, n.digits[r] < 0 && (n.digits[r] += biRadix), a = 0 - Number(i < 0);
            n.isNeg = !e.isNeg
        } else n.isNeg = e.isNeg
    }
    return n
}

function biHighIndex(e) {
    for (var t = e.digits.length - 1; 0 < t && 0 == e.digits[t];) --t;
    return t
}

function biNumBits(e) {
    for (var t = biHighIndex(e), i = e.digits[t], n = (t + 1) * bitsPerDigit, r = n; n - bitsPerDigit < r && 0 == (32768 & i); --r) i <<= 1;
    return r
}

function biMultiply(e, t) {
    for (var i, n, r, a = new BigInt, s = biHighIndex(e), o = biHighIndex(t), l = 0; l <= o; ++l) {
        for (r = l, j = i = 0; j <= s; ++j, ++r) n = a.digits[r] + e.digits[j] * t.digits[l] + i, a.digits[r] = n & maxDigitVal, i = n >>> biRadixBits;
        a.digits[l + s + 1] = i
    }
    return a.isNeg = e.isNeg != t.isNeg, a
}

function biMultiplyDigit(e, t) {
    var i;
    result = new BigInt;
    for (var n = biHighIndex(e), r = 0, a = 0; a <= n; ++a) i = result.digits[a] + e.digits[a] * t + r, result.digits[a] = i & maxDigitVal, r = i >>> biRadixBits;
    return result.digits[1 + n] = r, result
}

function arrayCopy(e, t, i, n, r) {
    for (var a = Math.min(t + r, e.length), s = t, o = n; s < a; ++s, ++o) i[o] = e[s]
}
var highBitMasks = new Array(0, 32768, 49152, 57344, 61440, 63488, 64512, 65024, 65280, 65408, 65472, 65504, 65520, 65528, 65532, 65534, 65535);

function biShiftLeft(e, t) {
    for (var i = Math.floor(t / bitsPerDigit), n = new BigInt, r = (arrayCopy(e.digits, 0, n.digits, i, n.digits.length - i), t % bitsPerDigit), a = bitsPerDigit - r, s = n.digits.length - 1, o = s - 1; 0 < s; --s, --o) n.digits[s] = n.digits[s] << r & maxDigitVal | (n.digits[o] & highBitMasks[r]) >>> a;
    return n.digits[0] = n.digits[s] << r & maxDigitVal, n.isNeg = e.isNeg, n
}
var lowBitMasks = new Array(0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023, 2047, 4095, 8191, 16383, 32767, 65535),
    requirejs, require, define;

function biShiftRight(e, t) {
    for (var i = Math.floor(t / bitsPerDigit), n = new BigInt, r = (arrayCopy(e.digits, i, n.digits, 0, e.digits.length - i), t % bitsPerDigit), a = bitsPerDigit - r, s = 0, o = s + 1; s < n.digits.length - 1; ++s, ++o) n.digits[s] = n.digits[s] >>> r | (n.digits[o] & lowBitMasks[r]) << a;
    return n.digits[n.digits.length - 1] >>>= r, n.isNeg = e.isNeg, n
}

function biMultiplyByRadixPower(e, t) {
    var i = new BigInt;
    return arrayCopy(e.digits, 0, i.digits, t, i.digits.length - t), i
}

function biDivideByRadixPower(e, t) {
    var i = new BigInt;
    return arrayCopy(e.digits, t, i.digits, 0, i.digits.length - t), i
}

function biModuloByRadixPower(e, t) {
    var i = new BigInt;
    return arrayCopy(e.digits, 0, i.digits, 0, t), i
}

function biCompare(e, t) {
    if (e.isNeg != t.isNeg) return 1 - 2 * Number(e.isNeg);
    for (var i = e.digits.length - 1; 0 <= i; --i)
        if (e.digits[i] != t.digits[i]) return e.isNeg ? 1 - 2 * Number(e.digits[i] > t.digits[i]) : 1 - 2 * Number(e.digits[i] < t.digits[i]);
    return 0
}

function biDivideModulo(e, t) {
    var i = biNumBits(e),
        n = biNumBits(t),
        r = t.isNeg;
    if (i < n) e.isNeg ? ((a = biCopy(bigOne)).isNeg = !t.isNeg, e.isNeg = !1, t.isNeg = !1, s = biSubtract(t, e), e.isNeg = !0, t.isNeg = r) : (a = new BigInt, s = biCopy(e));
    else {
        for (var a = new BigInt, s = e, o = Math.ceil(n / bitsPerDigit) - 1, l = 0; t.digits[o] < biHalfRadix;) t = biShiftLeft(t, 1), ++l, ++n, o = Math.ceil(n / bitsPerDigit) - 1;
        s = biShiftLeft(s, l), i += l;
        for (var u = Math.ceil(i / bitsPerDigit) - 1, d = biMultiplyByRadixPower(t, u - o); - 1 != biCompare(s, d);) ++a.digits[u - o], s = biSubtract(s, d);
        for (var c = u; o < c; --c) {
            for (var h = c >= s.digits.length ? 0 : s.digits[c], f = c - 1 >= s.digits.length ? 0 : s.digits[c - 1], p = c - 2 >= s.digits.length ? 0 : s.digits[c - 2], m = o >= t.digits.length ? 0 : t.digits[o], g = o - 1 >= t.digits.length ? 0 : t.digits[o - 1], y = (a.digits[c - o - 1] = h == m ? maxDigitVal : Math.floor((h * biRadix + f) / m), a.digits[c - o - 1] * (m * biRadix + g)), v = h * biRadixSquared + (f * biRadix + p); v < y;) --a.digits[c - o - 1], y = a.digits[c - o - 1] * (m * biRadix | g), v = h * biRadix * biRadix + (f * biRadix + p);
            (s = biSubtract(s, biMultiplyDigit(d = biMultiplyByRadixPower(t, c - o - 1), a.digits[c - o - 1]))).isNeg && (s = biAdd(s, d), --a.digits[c - o - 1])
        }
        s = biShiftRight(s, l), a.isNeg = e.isNeg != r, e.isNeg && (a = (r ? biAdd : biSubtract)(a, bigOne), s = biSubtract(t = biShiftRight(t, l), s)), 0 == s.digits[0] && 0 == biHighIndex(s) && (s.isNeg = !1)
    }
    return new Array(a, s)
}

function biDivide(e, t) {
    return biDivideModulo(e, t)[0]
}

function biModulo(e, t) {
    return biDivideModulo(e, t)[1]
}

function biMultiplyMod(e, t, i) {
    return biModulo(biMultiply(e, t), i)
}

function biPow(e, t) {
    for (var i = bigOne, n = e; 0 != (1 & t) && (i = biMultiply(i, n)), 0 != (t >>= 1);) n = biMultiply(n, n);
    return i
}

function biPowMod(e, t, i) {
    for (var n = bigOne, r = e, a = t; 0 != (1 & a.digits[0]) && (n = biMultiplyMod(n, r, i)), 0 != (a = biShiftRight(a, 1)).digits[0] || 0 != biHighIndex(a);) r = biMultiplyMod(r, r, i);
    return n
}

function RSAKeyPair(e, t, i) {
    this.e = biFromHex(e), this.d = biFromHex(t), this.m = biFromHex(i), this.digitSize = 2 * biHighIndex(this.m) + 2, this.chunkSize = this.digitSize - 11, this.radix = 16, this.barrett = new BarrettMu(this.m)
}

function twoDigit(e) {
    return (e < 10 ? "0" : "") + String(e)
}

function encryptedString(e, t) {
    if (e.chunkSize > e.digitSize - 11) return "Error";
    for (var i = new Array, n = t.length, r = 0; r < n;) i[r] = t.charCodeAt(r), r++;
    for (var a, s = i.length, o = "", r = 0; r < s; r += e.chunkSize) {
        for (var l = new BigInt, u = 0, d = r + e.chunkSize > s ? s % e.chunkSize : e.chunkSize, c = new Array, h = 0; h < d; h++) c[h] = i[r + d - 1 - h];
        c[d] = 0;
        var f = Math.max(8, e.digitSize - 3 - d);
        for (h = 0; h < f; h++) c[d + 1 + h] = Math.floor(254 * Math.random()) + 1;
        for (c[e.digitSize - 2] = 2, a = c[e.digitSize - 1] = 0; a < e.digitSize; ++u) l.digits[u] = c[a++], l.digits[u] += c[a++] << 8;
        var p = e.barrett.powMod(l, e.e);
        o += (16 == e.radix ? biToHex(p) : biToString(p, e.radix)) + " "
    }
    return o.substring(0, o.length - 1)
}

function decryptedString(e, t) {
    for (var i = t.split(" "), n = "", r = 0; r < i.length; ++r)
        for (var a = 16 == e.radix ? biFromHex(i[r]) : biFromString(i[r], e.radix), s = e.barrett.powMod(a, e.d), o = 0; o <= biHighIndex(s); ++o) n += String.fromCharCode(255 & s.digits[o], s.digits[o] >> 8);
    return n = 0 == n.charCodeAt(n.length - 1) ? n.substring(0, n.length - 1) : n
}

function callSecret(e) {
    setMaxDigits(1290);
    var t = new RSAKeyPair("010001", "", "FD3BB26136C3D36E78505E3924135CC000C167DB90B98C93187178D70C6AC838388582A4B42CD9EBF92323B8B6A3AC142630EBFA7553655C4B96E03C29B8DE39F902AC7C188D1032F7227FAE7E5DC74377975B4812AA35A5F3083CEF48C84EC2686EE5D4BB5CD4EE75158188C3FFD60B53ED2D5B3C2DDA582793837E37E0F4C1A8364221CD385937A10C0A2BD0831B43D81C55DF4CA1C3799B0FD7057CFEE592BD8C6CCA57606B986D7317CCA410C39E9938D9779DC6DCAFD4FD218E51138CA73698533F3240651566E1136A03A5506EB2104D9B654D9B9871C7827A6F13D83DB931ACC93B121ACDB6617847BE11058E4DFC72B3DC61D4F2EF159E18502A21F1");
    return encryptedString(t, e)
}! function(p) {
    "use strict";
    var m, u, e, i = p.layui && layui.define,
        d = {
            getPath: (e = document.currentScript ? document.currentScript.src : function() {
                for (var e, t = document.scripts, i = t.length - 1, n = i; 0 < n; n--)
                    if ("interactive" === t[n].readyState) {
                        e = t[n].src;
                        break
                    } return e || t[i].src
            }()).substring(0, e.lastIndexOf("/") + 1),
            config: {},
            end: {},
            minIndex: 0,
            minLeft: [],
            btn: ["&#x786E;&#x5B9A;", "&#x53D6;&#x6D88;"],
            type: ["dialog", "page", "iframe", "loading", "tips"],
            getStyle: function(e, t) {
                e = e.currentStyle || p.getComputedStyle(e, null);
                return e[e.getPropertyValue ? "getPropertyValue" : "getAttribute"](t)
            },
            link: function(e, t, i) {
                var n, r, a, s;
                g.path && (n = document.getElementsByTagName("head")[0], r = document.createElement("link"), a = "layuicss-" + ((i = "string" == typeof t ? t : i) || e).replace(/\.|\//g, ""), s = 0, r.rel = "stylesheet", r.href = e, r.id = a, document.getElementById(a) || n.appendChild(r), "function" == typeof t) && ! function o() {
                    return 80 < ++s ? p.console && console.error("layer.css: Invalid") : void(1989 === parseInt(d.getStyle(document.getElementById(a), "width")) ? t() : setTimeout(o, 100))
                }()
            }
        },
        g = {
            v: "3.1.1",
            ie: (e = navigator.userAgent.toLowerCase(), !!(p.ActiveXObject || "ActiveXObject" in p) && ((e.match(/msie\s(\d+)/) || [])[1] || "11")),
            index: p.layer && p.layer.v ? 1e5 : 0,
            path: d.getPath,
            config: function(e, t) {
                return g.cache = d.config = m.extend({}, d.config, e = e || {}), g.path = d.config.path || g.path, "string" == typeof e.extend && (e.extend = [e.extend]), d.config.path && g.ready(), e.extend && (i ? layui.addcss("modules/layer/" + e.extend) : d.link("theme/" + e.extend)), this
            },
            ready: function(e) {
                var t = (i ? "modules/layer/" : "/Scripts/App/Plugins/Layer/theme/") + "default/layer.css?v=" + g.v;
                return i ? layui.addcss(t, e, "layer") : d.link(t, e, "layer"), this
            },
            alert: function(e, t, i) {
                var n = "function" == typeof t;
                return g.open(m.extend({
                    content: e,
                    yes: i = n ? t : i
                }, n ? {} : t))
            },
            confirm: function(e, t, i, n) {
                var r = "function" == typeof t;
                return r && (n = i, i = t), g.open(m.extend({
                    content: e,
                    btn: d.btn,
                    yes: i,
                    btn2: n
                }, r ? {} : t))
            },
            msg: function(e, t, i) {
                var n = "function" == typeof t,
                    r = d.config.skin,
                    r = (r ? r + " " + r + "-msg" : "") || "layui-layer-msg",
                    a = c.anim.length - 1;
                return n && (i = t), g.open(m.extend({
                    content: e,
                    time: 3e3,
                    shade: !1,
                    skin: r,
                    title: !1,
                    closeBtn: !1,
                    btn: !1,
                    resize: !1,
                    end: i
                }, n && !d.config.skin ? {
                    skin: r + " layui-layer-hui",
                    anim: a
                } : (-1 !== (t = t || {}).icon && (void 0 !== t.icon || d.config.skin) || (t.skin = r + " " + (t.skin || "layui-layer-hui")), t)))
            },
            load: function(e, t) {
                return g.open(m.extend({
                    type: 3,
                    icon: e || 0,
                    resize: !1,
                    shade: .01
                }, t))
            },
            tips: function(e, t, i) {
                return g.open(m.extend({
                    type: 4,
                    content: [e, t],
                    closeBtn: !1,
                    time: 3e3,
                    shade: !1,
                    resize: !1,
                    fixed: !1,
                    maxWidth: 210
                }, i))
            }
        },
        t = function(e) {
            var t = this;
            t.index = ++g.index, t.config = m.extend({}, t.config, d.config, e), document.body ? t.creat() : setTimeout(function() {
                t.creat()
            }, 30)
        },
        c = (t.pt = t.prototype, ["layui-layer", ".layui-layer-title", ".layui-layer-main", ".layui-layer-dialog", "layui-layer-iframe", "layui-layer-content", "layui-layer-btn", "layui-layer-close"]),
        n = (c.anim = ["layer-anim-00", "layer-anim-01", "layer-anim-02", "layer-anim-03", "layer-anim-04", "layer-anim-05", "layer-anim-06"], t.pt.config = {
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
        }, t.pt.vessel = function(e, t) {
            var i = this.index,
                n = this.config,
                r = n.zIndex + i,
                a = "object" == typeof n.title,
                s = n.maxmin && (1 === n.type || 2 === n.type),
                a = n.title ? '<div class="layui-layer-title" style="' + (a ? n.title[1] : "") + '">' + (a ? n.title[0] : n.title) + "</div>" : "";
            return n.zIndex = r, t([n.shade ? '<div class="layui-layer-shade" id="layui-layer-shade' + i + '" times="' + i + '" style="z-index:' + (r - 1) + '; "></div>' : "", '<div class="' + c[0] + " layui-layer-" + d.type[n.type] + (0 != n.type && 2 != n.type || n.shade ? "" : " layui-layer-border") + " " + (n.skin || "") + '" id="' + c[0] + i + '" type="' + d.type[n.type] + '" times="' + i + '" showtime="' + n.time + '" conType="' + (e ? "object" : "string") + '" style="z-index: ' + r + "; width:" + n.area[0] + ";height:" + n.area[1] + (n.fixed ? "" : ";position:absolute;") + '">' + (e && 2 != n.type ? "" : a) + '<div id="' + (n.id || "") + '" class="layui-layer-content' + (0 == n.type && -1 !== n.icon ? " layui-layer-padding" : "") + (3 == n.type ? " layui-layer-loading" + n.icon : "") + '">' + (0 == n.type && -1 !== n.icon ? '<i class="layui-layer-ico layui-layer-ico' + n.icon + '"></i>' : "") + ((1 != n.type || !e) && n.content || "") + '</div><span class="layui-layer-setwin">' + (i = s ? '<a class="layui-layer-min" href="javascript:;"><cite></cite></a><a class="layui-layer-ico layui-layer-max" href="javascript:;"></a>' : "", n.closeBtn && (i += '<a class="layui-layer-ico ' + c[7] + " " + c[7] + (n.title ? n.closeBtn : 4 == n.type ? "1" : "2") + '" href="javascript:;"></a>'), i) + "</span>" + (n.btn ? function() {
                var e = "";
                "string" == typeof n.btn && (n.btn = [n.btn]);
                for (var t = 0, i = n.btn.length; t < i; t++) e += '<a href="javascript:///" class="' + c[6] + t + '">' + n.btn[t] + "</a>";
                return '<div class="' + c[6] + " layui-layer-btn-" + (n.btnAlign || "") + '">' + e + "</div>"
            }() : "") + (n.resize ? '<span class="layui-layer-resize"></span>' : "") + "</div>"], a, m('<div class="layui-layer-move"></div>')), this
        }, t.pt.creat = function() {
            var e, n = this,
                r = n.config,
                a = n.index,
                s = "object" == typeof(l = r.content),
                o = m("body");
            if (!r.id || !m("#" + r.id)[0]) {
                switch ("string" == typeof r.area && (r.area = "auto" === r.area ? ["", ""] : [r.area, ""]), r.shift && (r.anim = r.shift), 6 == g.ie && (r.fixed = !1), r.type) {
                    case 0:
                        r.btn = "btn" in r ? r.btn : d.btn[0], g.closeAll("dialog");
                        break;
                    case 2:
                        var l = r.content = s ? r.content : [r.content || "http://layer.layui.com", "auto"];
                        r.content = '<iframe scrolling="' + (r.content[1] || "auto") + '" allowtransparency="true" id="' + c[4] + a + '" name="' + c[4] + a + '" onload="this.className=\'\';" class="layui-layer-load" frameborder="0" src="' + r.content[0] + '"></iframe>';
                        break;
                    case 3:
                        delete r.title, delete r.closeBtn, -1 === r.icon && r.icon, g.closeAll("loading");
                        break;
                    case 4:
                        s || (r.content = [r.content, "body"]), r.follow = r.content[1], r.content = r.content[0] + '<i class="layui-layer-TipsG"></i>', delete r.title, r.tips = "object" == typeof r.tips ? r.tips : [r.tips, !0], r.tipsMore || g.closeAll("tips")
                }
                n.vessel(s, function(e, t, i) {
                    o.append(e[0]), s ? 2 == r.type || 4 == r.type ? m("body").append(e[1]) : l.parents("." + c[0])[0] || (l.data("display", l.css("display")).show().addClass("layui-layer-wrap").wrap(e[1]), m("#" + c[0] + a).find("." + c[5]).before(t)) : o.append(e[1]), m(".layui-layer-move")[0] || o.append(d.moveElem = i), n.layero = m("#" + c[0] + a), r.scrollbar || c.html.css("overflow", "hidden").attr("layer-full", a)
                }).auto(a), m("#layui-layer-shade" + n.index).css({
                    "background-color": r.shade[1] || "#000",
                    opacity: r.shade[0] || r.shade
                }), 2 == r.type && 6 == g.ie && n.layero.find("iframe").attr("src", l[0]), 4 == r.type ? n.tips() : n.offset(), r.fixed && u.on("resize", function() {
                    n.offset(), (/^\d+%$/.test(r.area[0]) || /^\d+%$/.test(r.area[1])) && n.auto(a), 4 == r.type && n.tips()
                }), r.time <= 0 || setTimeout(function() {
                    g.close(n.index)
                }, r.time), n.move().callback(), c.anim[r.anim] && (e = "layer-anim " + c.anim[r.anim], n.layero.addClass(e).one("webkitAnimationEnd mozAnimationEnd MSAnimationEnd oanimationend animationend", function() {
                    m(this).removeClass(e)
                })), r.isOutAnim && n.layero.data("isOutAnim", !0)
            }
        }, t.pt.auto = function(e) {
            var t = this.config,
                i = m("#" + c[0] + e),
                n = ("" === t.area[0] && 0 < t.maxWidth && (g.ie && g.ie < 8 && t.btn && i.width(i.innerWidth()), i.outerWidth() > t.maxWidth) && i.width(t.maxWidth), [i.innerWidth(), i.innerHeight()]),
                r = i.find(c[1]).outerHeight() || 0,
                a = i.find("." + c[6]).outerHeight() || 0,
                e = function(e) {
                    (e = i.find(e)).height(n[1] - r - a - 2 * (0 | parseFloat(e.css("padding-top"))))
                };
            return 2 === t.type ? e("iframe") : "" === t.area[1] ? 0 < t.maxHeight && i.outerHeight() > t.maxHeight ? (n[1] = t.maxHeight, e("." + c[5])) : t.fixed && n[1] >= u.height() && (n[1] = u.height(), e("." + c[5])) : e("." + c[5]), this
        }, t.pt.offset = function() {
            var e = this,
                t = e.config,
                i = e.layero,
                n = [i.outerWidth(), i.outerHeight()],
                r = "object" == typeof t.offset;
            e.offsetTop = (u.height() - n[1]) / 2, e.offsetLeft = (u.width() - n[0]) / 2, r ? (e.offsetTop = t.offset[0], e.offsetLeft = t.offset[1] || e.offsetLeft) : "auto" !== t.offset && ("t" === t.offset ? e.offsetTop = 0 : "r" === t.offset ? e.offsetLeft = u.width() - n[0] : "b" === t.offset ? e.offsetTop = u.height() - n[1] : "l" === t.offset ? e.offsetLeft = 0 : "lt" === t.offset ? (e.offsetTop = 0, e.offsetLeft = 0) : "lb" === t.offset ? (e.offsetTop = u.height() - n[1], e.offsetLeft = 0) : "rt" === t.offset ? (e.offsetTop = 0, e.offsetLeft = u.width() - n[0]) : "rb" === t.offset ? (e.offsetTop = u.height() - n[1], e.offsetLeft = u.width() - n[0]) : e.offsetTop = t.offset), t.fixed || (e.offsetTop = /%$/.test(e.offsetTop) ? u.height() * parseFloat(e.offsetTop) / 100 : parseFloat(e.offsetTop), e.offsetLeft = /%$/.test(e.offsetLeft) ? u.width() * parseFloat(e.offsetLeft) / 100 : parseFloat(e.offsetLeft), e.offsetTop += u.scrollTop(), e.offsetLeft += u.scrollLeft()), i.attr("minLeft") && (e.offsetTop = u.height() - (i.find(c[1]).outerHeight() || 0), e.offsetLeft = i.css("left")), i.css({
                top: e.offsetTop,
                left: e.offsetLeft
            })
        }, t.pt.tips = function() {
            var e = this.config,
                t = this.layero,
                i = [t.outerWidth(), t.outerHeight()],
                n = m(e.follow),
                r = {
                    width: (n = n[0] ? n : m("body")).outerWidth(),
                    height: n.outerHeight(),
                    top: n.offset().top,
                    left: n.offset().left
                },
                a = t.find(".layui-layer-TipsG"),
                n = e.tips[0];
            e.tips[1] || a.remove(), r.autoLeft = function() {
                0 < r.left + i[0] - u.width() ? (r.tipLeft = r.left + r.width - i[0], a.css({
                    right: 12,
                    left: "auto"
                })) : r.tipLeft = r.left
            }, r.where = [function() {
                r.autoLeft(), r.tipTop = r.top - i[1] - 10, a.removeClass("layui-layer-TipsB").addClass("layui-layer-TipsT").css("border-right-color", e.tips[1])
            }, function() {
                r.tipLeft = r.left + r.width + 10, r.tipTop = r.top, a.removeClass("layui-layer-TipsL").addClass("layui-layer-TipsR").css("border-bottom-color", e.tips[1])
            }, function() {
                r.autoLeft(), r.tipTop = r.top + r.height + 10, a.removeClass("layui-layer-TipsT").addClass("layui-layer-TipsB").css("border-right-color", e.tips[1])
            }, function() {
                r.tipLeft = r.left - i[0] - 10, r.tipTop = r.top, a.removeClass("layui-layer-TipsR").addClass("layui-layer-TipsL").css("border-bottom-color", e.tips[1])
            }], r.where[n - 1](), 1 === n ? r.top - (u.scrollTop() + i[1] + 16) < 0 && r.where[2]() : 2 === n ? 0 < u.width() - (r.left + r.width + i[0] + 16) || r.where[3]() : 3 === n ? 0 < r.top - u.scrollTop() + r.height + i[1] + 16 - u.height() && r.where[0]() : 4 === n && 0 < i[0] + 16 - r.left && r.where[1](), t.find("." + c[5]).css({
                "background-color": e.tips[1],
                "padding-right": e.closeBtn ? "30px" : ""
            }), t.css({
                left: r.tipLeft - (e.fixed ? u.scrollLeft() : 0),
                top: r.tipTop - (e.fixed ? u.scrollTop() : 0)
            })
        }, t.pt.move = function() {
            var a = this,
                s = a.config,
                e = m(document),
                o = a.layero,
                t = o.find(s.move),
                i = o.find(".layui-layer-resize"),
                l = {};
            return s.move && t.css("cursor", "move"), t.on("mousedown", function(e) {
                e.preventDefault(), s.move && (l.moveStart = !0, l.offset = [e.clientX - parseFloat(o.css("left")), e.clientY - parseFloat(o.css("top"))], d.moveElem.css("cursor", "move").show())
            }), i.on("mousedown", function(e) {
                e.preventDefault(), l.resizeStart = !0, l.offset = [e.clientX, e.clientY], l.area = [o.outerWidth(), o.outerHeight()], d.moveElem.css("cursor", "se-resize").show()
            }), e.on("mousemove", function(e) {
                var t, i, n, r;
                l.moveStart && (n = e.clientX - l.offset[0], r = e.clientY - l.offset[1], t = "fixed" === o.css("position"), e.preventDefault(), l.stX = t ? 0 : u.scrollLeft(), l.stY = t ? 0 : u.scrollTop(), s.moveOut || (t = u.width() - o.outerWidth() + l.stX, i = u.height() - o.outerHeight() + l.stY, t < (n = n < l.stX ? l.stX : n) && (n = t), i < (r = r < l.stY ? l.stY : r) && (r = i)), o.css({
                    left: n,
                    top: r
                })), s.resize && l.resizeStart && (n = e.clientX - l.offset[0], r = e.clientY - l.offset[1], e.preventDefault(), g.style(a.index, {
                    width: l.area[0] + n,
                    height: l.area[1] + r
                }), l.isResize = !0, s.resizing) && s.resizing(o)
            }).on("mouseup", function(e) {
                l.moveStart && (delete l.moveStart, d.moveElem.hide(), s.moveEnd) && s.moveEnd(o), l.resizeStart && (delete l.resizeStart, d.moveElem.hide())
            }), a
        }, t.pt.callback = function() {
            var t = this,
                i = t.layero,
                n = t.config;
            t.openLayer(), n.success && (2 == n.type ? i.find("iframe").on("load", function() {
                n.success(i, t.index)
            }) : n.success(i, t.index)), 6 == g.ie && t.IE6(i), i.find("." + c[6]).children("a").on("click", function() {
                var e = m(this).index();
                0 === e ? n.yes ? n.yes(t.index, i) : n.btn1 ? n.btn1(t.index, i) : g.close(t.index) : !1 !== (n["btn" + (e + 1)] && n["btn" + (e + 1)](t.index, i)) && g.close(t.index)
            }), i.find("." + c[7]).on("click", function() {
                !1 !== (n.cancel && n.cancel(t.index, i)) && g.close(t.index)
            }), n.shadeClose && m("#layui-layer-shade" + t.index).on("click", function() {
                g.close(t.index)
            }), i.find(".layui-layer-min").on("click", function() {
                !1 !== (n.min && n.min(i)) && g.min(t.index, n)
            }), i.find(".layui-layer-max").on("click", function() {
                m(this).hasClass("layui-layer-maxmin") ? (g.restore(t.index), n.restore && n.restore(i)) : (g.full(t.index, n), setTimeout(function() {
                    n.full && n.full(i)
                }, 100))
            }), n.end && (d.end[t.index] = n.end)
        }, d.reselect = function() {
            m.each(m("select"), function(e, t) {
                var i = m(this);
                i.parents("." + c[0])[0] || 1 == i.attr("layer") && m("." + c[0]).length < 1 && i.removeAttr("layer").show()
            })
        }, t.pt.IE6 = function(e) {
            m("select").each(function(e, t) {
                var i = m(this);
                i.parents("." + c[0])[0] || "none" !== i.css("display") && i.attr({
                    layer: "1"
                }).hide()
            })
        }, t.pt.openLayer = function() {
            g.zIndex = this.config.zIndex, g.setTop = function(e) {
                return g.zIndex = parseInt(e[0].style.zIndex), e.on("mousedown", function() {
                    g.zIndex++, e.css("z-index", g.zIndex + 1)
                }), g.zIndex
            }
        }, d.record = function(e) {
            var t = [e.width(), e.height(), e.position().top, e.position().left + parseFloat(e.css("margin-left"))];
            e.find(".layui-layer-max").addClass("layui-layer-maxmin"), e.attr({
                area: t
            })
        }, d.rescollbar = function(e) {
            c.html.attr("layer-full") == e && (c.html[0].style.removeProperty ? c.html[0].style.removeProperty("overflow") : c.html[0].style.removeAttribute("overflow"), c.html.removeAttr("layer-full"))
        }, (p.layer = g).getChildFrame = function(e, t) {
            return t = t || m("." + c[4]).attr("times"), m("#" + c[0] + t).find("iframe").contents().find(e)
        }, g.getFrameIndex = function(e) {
            return m("#" + e).parents("." + c[4]).attr("times")
        }, g.iframeAuto = function(e) {
            var t, i, n;
            e && (t = g.getChildFrame("html", e).outerHeight(), i = (e = m("#" + c[0] + e)).find(c[1]).outerHeight() || 0, n = e.find("." + c[6]).outerHeight() || 0, e.css({
                height: t + i + n
            }), e.find("iframe").css({
                height: t
            }))
        }, g.iframeSrc = function(e, t) {
            m("#" + c[0] + e).find("iframe").attr("src", t)
        }, g.style = function(e, t, i) {
            var e = m("#" + c[0] + e),
                n = e.find(".layui-layer-content"),
                r = e.attr("type"),
                a = e.find(c[1]).outerHeight() || 0,
                s = e.find("." + c[6]).outerHeight() || 0;
            e.attr("minLeft");
            r !== d.type[3] && r !== d.type[4] && (i || (parseFloat(t.width) <= 260 && (t.width = 260), parseFloat(t.height) - a - s <= 64 && (t.height = 64 + a + s)), e.css(t), s = e.find("." + c[6]).outerHeight(), r === d.type[2] ? e.find("iframe").css({
                height: parseFloat(t.height) - a - s
            }) : n.css({
                height: parseFloat(t.height) - a - s - parseFloat(n.css("padding-top")) - parseFloat(n.css("padding-bottom"))
            }))
        }, g.min = function(e, t) {
            var i = m("#" + c[0] + e),
                n = i.find(c[1]).outerHeight() || 0,
                r = i.attr("minLeft") || 181 * d.minIndex + "px",
                a = i.css("position");
            d.record(i), d.minLeft[0] && (r = d.minLeft[0], d.minLeft.shift()), i.attr("position", a), g.style(e, {
                width: 180,
                height: n,
                left: r,
                top: u.height() - n,
                position: "fixed",
                overflow: "hidden"
            }, !0), i.find(".layui-layer-min").hide(), "page" === i.attr("type") && i.find(c[4]).hide(), d.rescollbar(e), i.attr("minLeft") || d.minIndex++, i.attr("minLeft", r)
        }, g.restore = function(e) {
            var t = m("#" + c[0] + e),
                i = t.attr("area").split(",");
            t.attr("type");
            g.style(e, {
                width: parseFloat(i[0]),
                height: parseFloat(i[1]),
                top: parseFloat(i[2]),
                left: parseFloat(i[3]),
                position: t.attr("position"),
                overflow: "visible"
            }, !0), t.find(".layui-layer-max").removeClass("layui-layer-maxmin"), t.find(".layui-layer-min").show(), "page" === t.attr("type") && t.find(c[4]).show(), d.rescollbar(e)
        }, g.full = function(t) {
            var i = m("#" + c[0] + t);
            d.record(i), c.html.attr("layer-full") || c.html.css("overflow", "hidden").attr("layer-full", t), clearTimeout(void 0), setTimeout(function() {
                var e = "fixed" === i.css("position");
                g.style(t, {
                    top: e ? 0 : u.scrollTop(),
                    left: e ? 0 : u.scrollLeft(),
                    width: u.width(),
                    height: u.height()
                }, !0), i.find(".layui-layer-min").hide()
            }, 100)
        }, g.title = function(e, t) {
            m("#" + c[0] + (t || g.index)).find(c[1]).html(e)
        }, g.close = function(r) {
            var a, e, s = m("#" + c[0] + r),
                o = s.attr("type");
            s[0] && (d.config.beforeClose && d.config.beforeClose(s), a = "layui-layer-wrap", e = function() {
                if (o === d.type[1] && "object" === s.attr("conType")) {
                    s.children(":not(." + c[5] + ")").remove();
                    for (var e = s.find("." + a), t = 0; t < 2; t++) e.unwrap();
                    e.css("display", e.data("display")).removeClass(a)
                } else {
                    if (o === d.type[2]) try {
                        var i = m("#" + c[4] + r)[0];
                        i.contentWindow.document.write(""), i.contentWindow.close(), s.find("." + c[5])[0].removeChild(i)
                    } catch (n) {}
                    s[0].innerHTML = "", s.remove()
                }
                "function" == typeof d.end[r] && d.end[r](), delete d.end[r]
            }, s.data("isOutAnim") && s.addClass("layer-anim layer-anim-close"), m("#layui-layer-moves, #layui-layer-shade" + r).remove(), 6 == g.ie && d.reselect(), d.rescollbar(r), s.attr("minLeft") && (d.minIndex--, d.minLeft.push(s.attr("minLeft"))), g.ie && g.ie < 10 || !s.data("isOutAnim") ? e() : setTimeout(function() {
                e()
            }, 200))
        }, g.closeAll = function(i) {
            m.each(m("." + c[0]), function() {
                var e = m(this),
                    t = i ? e.attr("type") === i : 1;
                t && g.close(e.attr("times"))
            })
        }, g.cache || {}),
        y = function(e) {
            return n.skin ? " " + n.skin + " " + n.skin + "-" + e : ""
        };
    g.prompt = function(i, n) {
        var e = "";
        "function" == typeof(i = i || {}) && (n = i), i.area && (e = 'style="width: ' + (t = i.area)[0] + "; height: " + t[1] + ';"', delete i.area);
        var r, t = 2 == i.formType ? '<textarea class="layui-layer-input"' + e + ">" + (i.value || "") + "</textarea>" : '<input type="' + (1 == i.formType ? "password" : "text") + '" class="layui-layer-input" value="' + (i.value || "") + '">',
            a = i.success;
        return delete i.success, g.open(m.extend({
            type: 1,
            btn: ["&#x786E;&#x5B9A;", "&#x53D6;&#x6D88;"],
            content: t,
            skin: "layui-layer-prompt" + y("prompt"),
            maxWidth: u.width(),
            success: function(e) {
                (r = e.find(".layui-layer-input")).focus(), "function" == typeof a && a(e)
            },
            resize: !1,
            yes: function(e) {
                var t = r.val();
                "" === t ? r.focus() : t.length > (i.maxlength || 500) ? g.tips("&#x6700;&#x591A;&#x8F93;&#x5165;" + (i.maxlength || 500) + "&#x4E2A;&#x5B57;&#x6570;", r, {
                    tips: 1
                }) : n && n(t, e, r)
            }
        }, i))
    }, g.tab = function(n) {
        var r = (n = n || {}).tab || {},
            a = "layui-this",
            s = n.success;
        return delete n.success, g.open(m.extend({
            type: 1,
            skin: "layui-layer-tab" + y("tab"),
            resize: !1,
            title: function() {
                var e = r.length,
                    t = 1,
                    i = "";
                if (0 < e)
                    for (i = '<span class="' + a + '">' + r[0].title + "</span>"; t < e; t++) i += "<span>" + r[t].title + "</span>";
                return i
            }(),
            content: '<ul class="layui-layer-tabmain">' + function() {
                var e = r.length,
                    t = 1,
                    i = "";
                if (0 < e)
                    for (i = '<li class="layui-layer-tabli ' + a + '">' + (r[0].content || "no content") + "</li>"; t < e; t++) i += '<li class="layui-layer-tabli">' + (r[t].content || "no  content") + "</li>";
                return i
            }() + "</ul>",
            success: function(e) {
                var t = e.find(".layui-layer-title").children(),
                    i = e.find(".layui-layer-tabmain").children();
                t.on("mousedown", function(e) {
                    e.stopPropagation ? e.stopPropagation() : e.cancelBubble = !0;
                    var e = m(this),
                        t = e.index();
                    e.addClass(a).siblings().removeClass(a), i.eq(t).show().siblings().hide(), "function" == typeof n.change && n.change(t)
                }), "function" == typeof s && s(e)
            }
        }, n))
    }, g.photos = function(i, e, n) {
        var r = {};
        if ((i = i || {}).photos) {
            var t = i.photos.constructor === Object,
                a = t ? i.photos : {},
                s = a.data || [],
                o = a.start || 0,
                l = (r.imgIndex = 1 + (0 | o), i.img = i.img || "img", i.success);
            if (delete i.success, t) {
                if (0 === s.length) return g.msg("&#x6CA1;&#x6709;&#x56FE;&#x7247;")
            } else {
                var u = m(i.photos),
                    d = function() {
                        s = [], u.find(i.img).each(function(e) {
                            var t = m(this);
                            t.attr("layer-index", e), s.push({
                                alt: t.attr("alt"),
                                pid: t.attr("layer-pid"),
                                src: t.attr("layer-src") || t.attr("src"),
                                thumb: t.attr("src")
                            })
                        })
                    };
                if (d(), 0 === s.length) return;
                if (e || u.on("click", i.img, function() {
                        var e = m(this).attr("layer-index");
                        g.photos(m.extend(i, {
                            photos: {
                                start: e,
                                data: s,
                                tab: i.tab
                            },
                            full: i.full
                        }), !0), d()
                    }), !e) return
            }
            r.imgprev = function(e) {
                r.imgIndex--, r.imgIndex < 1 && (r.imgIndex = s.length), r.tabimg(e)
            }, r.imgnext = function(e, t) {
                r.imgIndex++, r.imgIndex > s.length && (r.imgIndex = 1, t) || r.tabimg(e)
            }, r.keyup = function(e) {
                var t;
                r.end || (t = e.keyCode, e.preventDefault(), 37 === t ? r.imgprev(!0) : 39 === t ? r.imgnext(!0) : 27 === t && g.close(r.index))
            }, r.tabimg = function(e) {
                if (!(s.length <= 1)) return a.start = r.imgIndex - 1, g.close(r.index), g.photos(i, !0, e)
            }, r.event = function() {
                r.bigimg.hover(function() {
                    r.imgsee.show()
                }, function() {
                    r.imgsee.hide()
                }), r.bigimg.find(".layui-layer-imgprev").on("click", function(e) {
                    e.preventDefault(), r.imgprev()
                }), r.bigimg.find(".layui-layer-imgnext").on("click", function(e) {
                    e.preventDefault(), r.imgnext()
                }), m(document).on("keyup", r.keyup)
            }, r.loadi = g.load(1, {
                shade: !("shade" in i) && .9,
                scrollbar: !1
            });
            var t = s[o].src,
                c = function(e) {
                    var t;
                    g.close(r.loadi), r.index = g.open(m.extend({
                        type: 1,
                        id: "layui-layer-photos",
                        area: (e = [e.width, e.height], t = [m(p).width() - 100, m(p).height() - 100], !i.full && (t[0] < e[0] || t[1] < e[1]) && ((t = [e[0] / t[0], e[1] / t[1]])[1] < t[0] ? (e[0] = e[0] / t[0], e[1] = e[1] / t[0]) : t[0] < t[1] && (e[0] = e[0] / t[1], e[1] = e[1] / t[1])), [e[0] + "px", e[1] + "px"]),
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
                        content: '<div class="layui-layer-phimg"><img src="' + s[o].src + '" alt="' + (s[o].alt || "") + '" layer-pid="' + s[o].pid + '"><div class="layui-layer-imgsee">' + (1 < s.length ? '<span class="layui-layer-imguide"><a href="javascript:;" class="layui-layer-iconext layui-layer-imgprev"></a><a href="javascript:;" class="layui-layer-iconext layui-layer-imgnext"></a></span>' : "") + '<div class="layui-layer-imgbar" style="display:' + (n ? "block" : "") + '"><span class="layui-layer-imgtit"><a href="javascript:;">' + (s[o].alt || "") + "</a><em>" + r.imgIndex + "/" + s.length + "</em></span></div></div></div>",
                        success: function(e, t) {
                            r.bigimg = e.find(".layui-layer-phimg"), r.imgsee = e.find(".layui-layer-imguide,.layui-layer-imgbar"), r.event(e), i.tab && i.tab(s[o], e), "function" == typeof l && l(e)
                        },
                        end: function() {
                            r.end = !0, m(document).off("keyup", r.keyup)
                        }
                    }, i))
                },
                h = function() {
                    g.close(r.loadi), g.msg("&#x5F53;&#x524D;&#x56FE;&#x7247;&#x5730;&#x5740;&#x5F02;&#x5E38;<br>&#x662F;&#x5426;&#x7EE7;&#x7EED;&#x67E5;&#x770B;&#x4E0B;&#x4E00;&#x5F20;&#xFF1F;", {
                        time: 3e4,
                        btn: ["&#x4E0B;&#x4E00;&#x5F20;", "&#x4E0D;&#x770B;&#x4E86;"],
                        yes: function() {
                            1 < s.length && r.imgnext(!0, !0)
                        }
                    })
                },
                f = new Image;
            (f.src = t, f.complete) ? c(f): (f.onload = function() {
                f.onload = null, c(f)
            }, f.onerror = function(e) {
                f.onerror = null, h(e)
            })
        }
    }, d.run = function(e) {
        u = (m = e)(p), c.html = m("html"), g.open = function(e) {
            return new t(e).index
        }
    }, p.layui && layui.define ? (g.ready(), layui.define("jquery", function(e) {
        g.path = layui.cache.dir, d.run(layui.$), e("layer", p.layer = g)
    })) : "function" == typeof define && define.amd ? define(["jquery"], function() {
        return d.run(p.jQuery), g
    }) : (d.run(p.jQuery), g.ready())
}(window), ! function() {
    var f = function(e, t) {
            return "string" == typeof t ? d(t, {
                filename: e
            }) : i(e, t)
        },
        o = (f.version = "3.0.0", f.config = function(e, t) {
            o[e] = t
        }, f.defaults = {
            openTag: "<%",
            closeTag: "%>",
            escape: !0,
            cache: !0,
            compress: !1,
            parser: null
        }),
        l = f.cache = {},
        i = (f.render = function(e, t) {
            return d(e, t)
        }, f.renderFile = function(e, t) {
            e = f.get(e) || u({
                filename: e,
                name: "Render Error",
                message: "Template not found"
            });
            return t ? e(t) : e
        }),
        n = (f.get = function(e) {
            var t, i;
            return l[e] ? i = l[e] : "object" == typeof document && (t = document.getElementById(e)) && (t = (t.value || t.innerHTML).replace(/^\s*|\s*$/g, ""), i = d(t, {
                filename: e
            })), i
        }, function(e, t) {
            return "string" != typeof e && ("number" == (t = typeof e) ? e += "" : e = "function" == t ? n(e.call(e)) : ""), e
        }),
        t = {
            "<": "&#60;",
            ">": "&#62;",
            '"': "&#34;",
            "'": "&#39;",
            "&": "&#38;"
        },
        r = function(e) {
            return t[e]
        },
        a = Array.isArray || function(e) {
            return "[object Array]" === {}.toString.call(e)
        },
        b = f.utils = {
            $helpers: {},
            $include: i,
            $string: n,
            $escape: function(e) {
                return n(e).replace(/&(?![\w#]+;)|[<>"']/g, r)
            },
            $each: function(e, t) {
                var i, n;
                if (a(e))
                    for (i = 0, n = e.length; i < n; i++) t.call(e, e[i], i, e);
                else
                    for (i in e) t.call(e, e[i], i)
            }
        },
        x = (f.helper = function(e, t) {
            x[e] = t
        }, f.helpers = b.$helpers),
        u = (f.onerror = function(e) {
            var t, i = "Template Error\n\n";
            for (t in e) i += "<" + t + ">\n" + e[t] + "\n\n";
            "object" == typeof console && console.error(i)
        }, function(e) {
            return f.onerror(e),
                function() {
                    return "{Template Error}"
                }
        }),
        d = f.compile = function(t, i) {
            for (var e in i = i || {}, o) i[e] === undefined && (i[e] = o[e]);
            var n = i.filename;
            try {
                var r = c(t, i)
            } catch (s) {
                return s.filename = n || "anonymous", s.name = "Syntax Error", u(s)
            }

            function a(e) {
                try {
                    return new r(e, n) + ""
                } catch (s) {
                    return i.debug ? u(s)() : (i.debug = !0, d(t, i)(e))
                }
            }
            return a.prototype = r.prototype, a.toString = function() {
                return r.toString()
            }, n && i.cache && (l[n] = a), a
        },
        w = b.$each,
        S = /\/\*[\w\W]*?\*\/|\/\/[^\n]*\n|\/\/[^\n]*$|"(?:[^"\\]|\\[\w\W])*"|'(?:[^'\\]|\\[\w\W])*'|\s*\.\s*[$\w\.]+/g,
        C = /[^\w$]+/g,
        R = new RegExp(["\\b" + "break,case,catch,continue,debugger,default,delete,do,else,false,finally,for,function,if,in,instanceof,new,null,return,switch,this,throw,true,try,typeof,var,void,while,with,abstract,boolean,byte,char,class,const,double,enum,export,extends,final,float,goto,implements,import,int,interface,long,native,package,private,protected,public,short,static,super,synchronized,throws,transient,volatile,arguments,let,yield,undefined".replace(/,/g, "\\b|\\b") + "\\b"].join("|"), "g"),
        k = /^\d[^,]*|,\d[^,]*/g,
        T = /^,+|,+$/g,
        M = /^$|,+/;

    function E(e) {
        return "'" + e.replace(/('|\\)/g, "\\$1").replace(/\r/g, "\\r").replace(/\n/g, "\\n") + "'"
    }

    function c(e, n) {
        var r = n.debug,
            t = n.openTag,
            a = n.closeTag,
            s = n.parser,
            i = n.compress,
            o = n.escape,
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
            p = "'use strict';var $utils=this,$helpers=$utils.$helpers," + (r ? "$line=0," : ""),
            m = c[0],
            d = "return new String(" + c[3] + ");",
            t = (w(e.split(t), function(e) {
                var t = (e = e.split(a))[0],
                    i = e[1];
                1 === e.length ? m += y(t) : (m += function(e) {
                    var t = l;
                    s ? e = s(e, n) : r && (e = e.replace(/\n/g, function() {
                        return "$line=" + ++l + ";"
                    }));
                    {
                        var i;
                        0 === e.indexOf("=") && (i = o && !/^=[=#]/.test(e), e = e.replace(/^=[=#]?|[\s;]*$/g, ""), i ? (i = e.replace(/\s*\([^\)]+\)/, ""), b[i] || /^(include|print)$/.test(i) || (e = "$escape(" + e + ")")) : e = "$string(" + e + ")", e = c[1] + e + c[2])
                    }
                    r && (e = "$line=" + t + ";" + e);
                    return w(function(e) {
                        return e.replace(S, "").replace(C, ",").replace(R, "").replace(k, "").replace(T, "").split(M)
                    }(e), function(e) {
                        var t;
                        e && !u[e] && (t = "print" === e ? h : "include" === e ? f : b[e] ? "$utils." + e : x[e] ? "$helpers." + e : "$data." + e, p += e + "=" + t + ",", u[e] = !0)
                    }), e + "\n"
                }(t), i && (m += y(i)))
            }), p + m + d);
        r && (t = "try{" + t + "}catch(e){throw {filename:$filename,name:'Render Error',message:e.message,line:$line,source:" + E(e) + ".split(/\\n/)[$line-1].replace(/^\\s+/,'')};}");
        try {
            var g = new Function("$data", "$filename", t);
            return g.prototype = b, g
        } catch (v) {
            throw v.temp = "function anonymous($data,$filename) {" + t + "}", v
        }

        function y(e) {
            return l += e.split(/\n/).length - 1, e = (e = i ? e.replace(/\s+/g, " ").replace(/<!--[\w\W]*?-->/g, "") : e) && c[1] + E(e) + c[2] + "\n"
        }
    }
    o.openTag = "{{", o.closeTag = "}}";
    o.parser = function(e, t) {
        var i, n, r, a = (e = e.replace(/^\s/, "")).split(" "),
            s = a.shift(),
            o = a.join(" ");
        switch (s) {
            case "if":
                e = "if(" + o + "){";
                break;
            case "else":
                e = "}else" + (a = "if" === a.shift() ? " if(" + a.join(" ") + ")" : "") + "{";
                break;
            case "/if":
                e = "}";
                break;
            case "each":
                var l = a[0] || "$data";
                e = "$each(" + (l = "as" !== (a[1] || "as") ? "[]" : l) + ",function(" + ((a[2] || "$value") + "," + (a[3] || "$index")) + "){";
                break;
            case "/each":
                e = "});";
                break;
            case "echo":
                e = "print(" + o + ");";
                break;
            case "print":
            case "include":
                e = s + "(" + a.join(",") + ");";
                break;
            case "var":
                e = "var " + o + ";";
                break;
            default:
                if (/^\s*\|\s*[\w\$]/.test(o)) {
                    for (var l = !0, u = (0 === e.indexOf("#") && (e = e.substr(1), l = !1), 0), d = e.split("|"), c = d.length, h = d[u++]; u < c; u++) i = h, n = d[u], r = void 0, n = n.split(":"), r = n.shift(), n = n.join(":") || "", h = "$helpers." + r + "(" + i + (n = n && ", " + n) + ")";
                    e = (l ? "=" : "=#") + h
                } else e = f.helpers[s] ? "=#" + s + "(" + a.join(",") + ");" : "=" + e
        }
        return e
    }, "function" == typeof define ? define(function() {
        return f
    }) : "undefined" != typeof exports ? module.exports = f : this.template = f
}(), ! function(r, i) {
    var e, n, a, t, s, o, l, u = "hashchange",
        d = document,
        c = r.event.special,
        h = d.documentMode,
        f = "on" + u in i && (void 0 === h || 7 < h);

    function p(e) {
        return "#" + (e = e || location.href).replace(/^[^#]*#?(.*)$/, "$1")
    }

    function m() {
        var e = p(),
            t = l(s);
        e !== s ? (o(s = e, t), r(i).trigger(u)) : t !== s && (location.href = location.href.replace(/#.*/, "") + t), n = setTimeout(m, r.fn[u].delay)
    }
    r.fn[u] = function(e) {
            return e ? this.bind(u, e) : this.trigger(u)
        }, r.fn[u].delay = 50, c[u] = r.extend(c[u], {
            setup: function() {
                if (f) return !1;
                r(e.start)
            },
            teardown: function() {
                if (f) return !1;
                r(e.stop)
            }
        }), h = {}, s = p(), l = o = c = function(e) {
            return e
        }, h.start = function() {
            n || m()
        }, h.stop = function() {
            n && clearTimeout(n), n = void 0
        },
        function() {
            for (var e = 3, t = document.createElement("div"), i = t.getElementsByTagName("i"); t.innerHTML = "\x3c!--[if gt IE " + ++e + "]><i></i><![endif]--\x3e", i[0];);
            return 4 < e ? e : void 0
        }() && !f && (h.start = function() {
            a || (t = (t = r.fn[u].src) && t + p(), a = r('<iframe tabindex="-1" title="empty"/>').hide().one("load", function() {
                t || o(p()), m()
            }).attr("src", t || "javascript:0").insertAfter("body")[0].contentWindow, d.onpropertychange = function() {
                try {
                    "title" === event.propertyName && (a.document.title = d.title)
                } catch (e) {}
            })
        }, h.stop = c, l = function() {
            return p(a.location.href)
        }, o = function(e, t) {
            var i = a.document,
                n = r.fn[u].domain;
            e !== t && (i.title = d.title, i.open(), n && i.write('<script>document.domain="' + n + '"<\/script>'), i.close(), a.location.hash = e)
        }), e = h
}(jQuery, this), ! function(e) {
    "function" == typeof define && define.amd ? define(["jquery"], e) : "object" == typeof module && module.exports ? module.exports = e(require("jquery")) : e(jQuery)
}(function(d) {
    d.extend(d.fn, {
        validate: function(e) {
            var n;
            if (this.length) return (n = d.data(this[0], "validator")) || (this.attr("novalidate", "novalidate"), n = new d.validator(e, this[0]), d.data(this[0], "validator", n), n.settings.onsubmit && (this.on("click.validate", ":submit", function(e) {
                n.submitButton = e.currentTarget, d(this).hasClass("cancel") && (n.cancelSubmit = !0), d(this).attr("formnovalidate") !== undefined && (n.cancelSubmit = !0)
            }), this.on("submit.validate", function(i) {
                function e() {
                    var e, t;
                    return n.submitButton && (n.settings.submitHandler || n.formSubmitted) && (e = d("<input type='hidden'/>").attr("name", n.submitButton.name).val(d(n.submitButton).val()).appendTo(n.currentForm)), !(n.settings.submitHandler && !n.settings.debug) || (t = n.settings.submitHandler.call(n, n.currentForm, i), e && e.remove(), t !== undefined && t)
                }
                return n.settings.debug && i.preventDefault(), n.cancelSubmit ? (n.cancelSubmit = !1, e()) : n.form() ? n.pendingRequest ? !(n.formSubmitted = !0) : e() : (n.focusInvalid(), !1)
            }))), n;
            e && e.debug && window.console && console.warn("Nothing selected, can't validate, returning nothing.")
        },
        valid: function() {
            var e, t, i;
            return d(this[0]).is("form") ? e = this.validate().form() : (i = [], e = !0, t = d(this[0].form).validate(), this.each(function() {
                (e = t.element(this) && e) || (i = i.concat(t.errorList))
            }), t.errorList = i), e
        },
        rules: function(e, t) {
            var i, n, r, a, s, o = this[0],
                l = void 0 !== this.attr("contenteditable") && "false" !== this.attr("contenteditable");
            if (null != o && (!o.form && l && (o.form = this.closest("form")[0], o.name = this.attr("name")), null != o.form)) {
                if (e) switch (n = (i = d.data(o.form, "validator").settings).rules, r = d.validator.staticRules(o), e) {
                    case "add":
                        d.extend(r, d.validator.normalizeRule(t)), delete r.messages, n[o.name] = r, t.messages && (i.messages[o.name] = d.extend(i.messages[o.name], t.messages));
                        break;
                    case "remove":
                        return t ? (s = {}, d.each(t.split(/\s/), function(e, t) {
                            s[t] = r[t], delete r[t]
                        }), s) : (delete n[o.name], r)
                }
                return (l = d.validator.normalizeRules(d.extend({}, d.validator.classRules(o), d.validator.attributeRules(o), d.validator.dataRules(o), d.validator.staticRules(o)), o)).required && (a = l.required, delete l.required, l = d.extend({
                    required: a
                }, l)), l.remote && (a = l.remote, delete l.remote, l = d.extend(l, {
                    remote: a
                })), l
            }
        }
    }), d.extend(d.expr.pseudos || d.expr[":"], {
        blank: function(e) {
            return !d.trim("" + d(e).val())
        },
        filled: function(e) {
            e = d(e).val();
            return null !== e && !!d.trim("" + e)
        },
        unchecked: function(e) {
            return !d(e).prop("checked")
        }
    }), d.validator = function(e, t) {
        this.settings = d.extend(!0, {}, d.validator.defaults, e), this.currentForm = t, this.init()
    }, d.validator.format = function(i, e) {
        return 1 === arguments.length ? function() {
            var e = d.makeArray(arguments);
            return e.unshift(i), d.validator.format.apply(this, e)
        } : (e !== undefined && ((e = 2 < arguments.length && e.constructor !== Array ? d.makeArray(arguments).slice(1) : e).constructor !== Array && (e = [e]), d.each(e, function(e, t) {
            i = i.replace(new RegExp("\\{" + e + "\\}", "g"), function() {
                return t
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
            onfocusin: function(e) {
                this.lastActive = e, this.settings.focusCleanup && (this.settings.unhighlight && this.settings.unhighlight.call(this, e, this.settings.errorClass, this.settings.validClass), this.hideThese(this.errorsFor(e)))
            },
            onfocusout: function(e) {
                this.checkable(e) || !(e.name in this.submitted) && this.optional(e) || this.element(e)
            },
            onkeyup: function(e, t) {
                9 === t.which && "" === this.elementValue(e) || -1 !== d.inArray(t.keyCode, [16, 17, 18, 20, 35, 36, 37, 38, 39, 40, 45, 144, 225]) || (e.name in this.submitted || e.name in this.invalid) && this.element(e)
            },
            onclick: function(e) {
                e.name in this.submitted ? this.element(e) : e.parentNode.name in this.submitted && this.element(e.parentNode)
            },
            highlight: function(e, t, i) {
                ("radio" === e.type ? this.findByName(e.name) : d(e)).addClass(t).removeClass(i)
            },
            unhighlight: function(e, t, i) {
                ("radio" === e.type ? this.findByName(e.name) : d(e)).removeClass(t).addClass(i)
            }
        },
        setDefaults: function(e) {
            d.extend(d.validator.defaults, e)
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
                var i, r = this.currentForm,
                    n = this.groups = {};

                function e(e) {
                    var t, i, n = void 0 !== d(this).attr("contenteditable") && "false" !== d(this).attr("contenteditable");
                    !this.form && n && (this.form = d(this).closest("form")[0], this.name = d(this).attr("name")), r === this.form && (n = d.data(this.form, "validator"), t = "on" + e.type.replace(/^validate/, ""), (i = n.settings)[t]) && !d(this).is(i.ignore) && i[t].call(n, this, e)
                }
                d.each(this.settings.groups, function(i, e) {
                    "string" == typeof e && (e = e.split(/\s/)), d.each(e, function(e, t) {
                        n[t] = i
                    })
                }), i = this.settings.rules, d.each(i, function(e, t) {
                    i[e] = d.validator.normalizeRule(t)
                }), d(this.currentForm).on("focusin.validate focusout.validate keyup.validate", ":text, [type='password'], [type='file'], select, textarea, [type='number'], [type='search'], [type='tel'], [type='url'], [type='email'], [type='datetime'], [type='date'], [type='month'], [type='week'], [type='time'], [type='datetime-local'], [type='range'], [type='color'], [type='radio'], [type='checkbox'], [contenteditable], [type='button']", e).on("click.validate", "select, option, [type='radio'], [type='checkbox']", e), this.settings.invalidHandler && d(this.currentForm).on("invalid-form.validate", this.settings.invalidHandler)
            },
            form: function() {
                return this.checkForm(), d.extend(this.submitted, this.errorMap), this.invalid = d.extend({}, this.errorMap), this.valid() || d(this.currentForm).triggerHandler("invalid-form", [this]), this.showErrors(), this.valid()
            },
            checkForm: function() {
                this.prepareForm();
                for (var e = 0, t = this.currentElements = this.elements(); t[e]; e++) this.check(t[e]);
                return this.valid()
            },
            element: function(e) {
                var t, i, n = this.clean(e),
                    r = this.validationTargetFor(n),
                    a = this,
                    s = !0;
                return r === undefined ? delete this.invalid[n.name] : (this.prepareElement(r), this.currentElements = d(r), (i = this.groups[r.name]) && d.each(this.groups, function(e, t) {
                    t === i && e !== r.name && (n = a.validationTargetFor(a.clean(a.findByName(e)))) && n.name in a.invalid && (a.currentElements.push(n), s = a.check(n) && s)
                }), t = !1 !== this.check(r), s = s && t, this.invalid[r.name] = !t, this.numberOfInvalids() || (this.toHide = this.toHide.add(this.containers)), this.showErrors(), d(e).attr("aria-invalid", !t)), s
            },
            showErrors: function(t) {
                var i;
                t && (d.extend((i = this).errorMap, t), this.errorList = d.map(this.errorMap, function(e, t) {
                    return {
                        message: e,
                        element: i.findByName(t)[0]
                    }
                }), this.successList = d.grep(this.successList, function(e) {
                    return !(e.name in t)
                })), this.settings.showErrors ? this.settings.showErrors.call(this, this.errorMap, this.errorList) : this.defaultShowErrors()
            },
            resetForm: function() {
                d.fn.resetForm && d(this.currentForm).resetForm(), this.invalid = {}, this.submitted = {}, this.prepareForm(), this.hideErrors();
                var e = this.elements().removeData("previousValue").removeAttr("aria-invalid");
                this.resetElements(e)
            },
            resetElements: function(e) {
                var t;
                if (this.settings.unhighlight)
                    for (t = 0; e[t]; t++) this.settings.unhighlight.call(this, e[t], this.settings.errorClass, ""), this.findByName(e[t].name).removeClass(this.settings.validClass);
                else e.removeClass(this.settings.errorClass).removeClass(this.settings.validClass)
            },
            numberOfInvalids: function() {
                return this.objectLength(this.invalid)
            },
            objectLength: function(e) {
                var t, i = 0;
                for (t in e) e[t] !== undefined && null !== e[t] && !1 !== e[t] && i++;
                return i
            },
            hideErrors: function() {
                this.hideThese(this.toHide)
            },
            hideThese: function(e) {
                e.not(this.containers).text(""), this.addWrapper(e).hide()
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
                } catch (e) {}
            },
            findLastActive: function() {
                var t = this.lastActive;
                return t && 1 === d.grep(this.errorList, function(e) {
                    return e.element.name === t.name
                }).length && t
            },
            elements: function() {
                var i = this,
                    n = {};
                return d(this.currentForm).find("input, select, textarea, [contenteditable]").not(":submit, :reset, :image, :disabled").not(this.settings.ignore).filter(function() {
                    var e = this.id || this.name || d(this).attr("name"),
                        t = void 0 !== d(this).attr("contenteditable") && "false" !== d(this).attr("contenteditable");
                    return !e && i.settings.debug && window.console && console.error("%o has no name assigned", this), t && (this.form = d(this).closest("form")[0], this.name = e), this.form === i.currentForm && !(e in n || !i.objectLength(d(this).rules())) && (n[e] = !0)
                })
            },
            clean: function(e) {
                return d(e)[0]
            },
            errors: function() {
                var e = this.settings.errorClass.split(" ").join(".");
                return d(this.settings.errorElement + "." + e, this.errorContext)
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
            prepareElement: function(e) {
                this.reset(), this.toHide = this.errorsFor(e)
            },
            elementValue: function(e) {
                var t = d(e),
                    i = e.type,
                    n = void 0 !== t.attr("contenteditable") && "false" !== t.attr("contenteditable");
                return "radio" === i || "checkbox" === i ? this.findByName(e.name).filter(":checked").val() : "number" === i && "undefined" != typeof e.validity ? e.validity.badInput ? "NaN" : t.val() : (e = n ? t.text() : t.val(), "file" === i ? "C:\\fakepath\\" === e.substr(0, 12) ? e.substr(12) : 0 <= (n = e.lastIndexOf("/")) || 0 <= (n = e.lastIndexOf("\\")) ? e.substr(n + 1) : e : "string" == typeof e ? e.replace(/\r/g, "") : e)
            },
            check: function(e) {
                e = this.validationTargetFor(this.clean(e));
                var t, i, n, r, a = d(e).rules(),
                    s = d.map(a, function(e, t) {
                        return t
                    }).length,
                    o = !1,
                    l = this.elementValue(e);
                for (i in "function" == typeof a.normalizer ? r = a.normalizer : "function" == typeof this.settings.normalizer && (r = this.settings.normalizer), r && (l = r.call(e, l), delete a.normalizer), a) {
                    n = {
                        method: i,
                        parameters: a[i]
                    };
                    try {
                        if ("dependency-mismatch" === (t = d.validator.methods[i].call(this, l, e, n.parameters)) && 1 === s) o = !0;
                        else {
                            if (o = !1, "pending" === t) return void(this.toHide = this.toHide.not(this.errorsFor(e)));
                            if (!t) return this.formatAndAdd(e, n), !1
                        }
                    } catch (u) {
                        throw this.settings.debug && window.console && console.log("Exception occurred when checking element " + e.id + ", check the '" + n.method + "' method.", u), u instanceof TypeError && (u.message += ".  Exception occurred when checking element " + e.id + ", check the '" + n.method + "' method."), u
                    }
                }
                if (!o) return this.objectLength(a) && this.successList.push(e), !0
            },
            customDataMessage: function(e, t) {
                return d(e).data("msg" + t.charAt(0).toUpperCase() + t.substring(1).toLowerCase()) || d(e).data("msg")
            },
            customMessage: function(e, t) {
                e = this.settings.messages[e];
                return e && (e.constructor === String ? e : e[t])
            },
            findDefined: function() {
                for (var e = 0; e < arguments.length; e++)
                    if (arguments[e] !== undefined) return arguments[e];
                return undefined
            },
            defaultMessage: function(e, t) {
                var i = this.findDefined(this.customMessage(e.name, (t = "string" == typeof t ? {
                        method: t
                    } : t).method), this.customDataMessage(e, t.method), !this.settings.ignoreTitle && e.title || undefined, d.validator.messages[t.method], "<strong>Warning: No message defined for " + e.name + "</strong>"),
                    n = /\$?\{(\d+)\}/g;
                return "function" == typeof i ? i = i.call(this, t.parameters, e) : n.test(i) && (i = d.validator.format(i.replace(n, "{$1}"), t.parameters)), i
            },
            formatAndAdd: function(e, t) {
                var i = this.defaultMessage(e, t);
                this.errorList.push({
                    message: i,
                    element: e,
                    method: t.method
                }), this.errorMap[e.name] = i, this.submitted[e.name] = i
            },
            addWrapper: function(e) {
                return e = this.settings.wrapper ? e.add(e.parent(this.settings.wrapper)) : e
            },
            defaultShowErrors: function() {
                for (var e, t, i = 0; this.errorList[i]; i++) t = this.errorList[i], this.settings.highlight && this.settings.highlight.call(this, t.element, this.settings.errorClass, this.settings.validClass), this.showLabel(t.element, t.message);
                if (this.errorList.length && (this.toShow = this.toShow.add(this.containers)), this.settings.success)
                    for (i = 0; this.successList[i]; i++) this.showLabel(this.successList[i]);
                if (this.settings.unhighlight)
                    for (i = 0, e = this.validElements(); e[i]; i++) this.settings.unhighlight.call(this, e[i], this.settings.errorClass, this.settings.validClass);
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
            showLabel: function(e, t) {
                var i, n, r, a = this.errorsFor(e),
                    s = this.idOrName(e),
                    o = d(e).attr("aria-describedby");
                a.length ? (a.removeClass(this.settings.validClass).addClass(this.settings.errorClass), a.html(t)) : (n = a = d("<" + this.settings.errorElement + ">").attr("id", s + "-error").addClass(this.settings.errorClass).html(t || ""), this.settings.wrapper && (n = a.hide().show().wrap("<" + this.settings.wrapper + "/>").parent()), this.labelContainer.length ? this.labelContainer.append(n) : this.settings.errorPlacement ? this.settings.errorPlacement.call(this, n, d(e)) : n.insertAfter(e), a.is("label") ? a.attr("for", s) : 0 === a.parents("label[for='" + this.escapeCssMeta(s) + "']").length && (n = a.attr("id"), o ? o.match(new RegExp("\\b" + this.escapeCssMeta(n) + "\\b")) || (o += " " + n) : o = n, d(e).attr("aria-describedby", o), i = this.groups[e.name]) && d.each((r = this).groups, function(e, t) {
                    t === i && d("[name='" + r.escapeCssMeta(e) + "']", r.currentForm).attr("aria-describedby", a.attr("id"))
                })), !t && this.settings.success && (a.text(""), "string" == typeof this.settings.success ? a.addClass(this.settings.success) : this.settings.success(a, e)), this.toShow = this.toShow.add(a)
            },
            errorsFor: function(e) {
                var t = this.escapeCssMeta(this.idOrName(e)),
                    e = d(e).attr("aria-describedby"),
                    t = "label[for='" + t + "'], label[for='" + t + "'] *";
                return e && (t = t + ", #" + this.escapeCssMeta(e).replace(/\s+/g, ", #")), this.errors().filter(t)
            },
            escapeCssMeta: function(e) {
                return e.replace(/([\\!"#$%&'()*+,./:;<=>?@\[\]^`{|}~])/g, "\\$1")
            },
            idOrName: function(e) {
                return this.groups[e.name] || !this.checkable(e) && e.id || e.name
            },
            validationTargetFor: function(e) {
                return this.checkable(e) && (e = this.findByName(e.name)), d(e).not(this.settings.ignore)[0]
            },
            checkable: function(e) {
                return /radio|checkbox/i.test(e.type)
            },
            findByName: function(e) {
                return d(this.currentForm).find("[name='" + this.escapeCssMeta(e) + "']")
            },
            getLength: function(e, t) {
                switch (t.nodeName.toLowerCase()) {
                    case "select":
                        return d("option:selected", t).length;
                    case "input":
                        if (this.checkable(t)) return this.findByName(t.name).filter(":checked").length
                }
                return e.length
            },
            depend: function(e, t) {
                return !this.dependTypes[typeof e] || this.dependTypes[typeof e](e, t)
            },
            dependTypes: {
                "boolean": function(e) {
                    return e
                },
                string: function(e, t) {
                    return !!d(e, t.form).length
                },
                "function": function(e, t) {
                    return e(t)
                }
            },
            optional: function(e) {
                var t = this.elementValue(e);
                return !d.validator.methods.required.call(this, t, e) && "dependency-mismatch"
            },
            startRequest: function(e) {
                this.pending[e.name] || (this.pendingRequest++, d(e).addClass(this.settings.pendingClass), this.pending[e.name] = !0)
            },
            stopRequest: function(e, t) {
                this.pendingRequest--, this.pendingRequest < 0 && (this.pendingRequest = 0), delete this.pending[e.name], d(e).removeClass(this.settings.pendingClass), t && 0 === this.pendingRequest && this.formSubmitted && this.form() ? (d(this.currentForm).submit(), this.submitButton && d("input:hidden[name='" + this.submitButton.name + "']", this.currentForm).remove(), this.formSubmitted = !1) : !t && 0 === this.pendingRequest && this.formSubmitted && (d(this.currentForm).triggerHandler("invalid-form", [this]), this.formSubmitted = !1)
            },
            previousValue: function(e, t) {
                return t = "string" == typeof t && t || "remote", d.data(e, "previousValue") || d.data(e, "previousValue", {
                    old: null,
                    valid: !0,
                    message: this.defaultMessage(e, {
                        method: t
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
        addClassRules: function(e, t) {
            e.constructor === String ? this.classRuleSettings[e] = t : d.extend(this.classRuleSettings, e)
        },
        classRules: function(e) {
            var t = {},
                e = d(e).attr("class");
            return e && d.each(e.split(" "), function() {
                this in d.validator.classRuleSettings && d.extend(t, d.validator.classRuleSettings[this])
            }), t
        },
        normalizeAttributeRule: function(e, t, i, n) {
            (n = /min|max|step/.test(i) && (null === t || /number|range|text/.test(t)) && (n = Number(n), isNaN(n)) ? undefined : n) || 0 === n ? e[i] = n : t === i && "range" !== t && (e[i] = !0)
        },
        attributeRules: function(e) {
            var t, i, n = {},
                r = d(e),
                a = e.getAttribute("type");
            for (t in d.validator.methods) i = "required" === t ? !!(i = "" === (i = e.getAttribute(t)) ? !0 : i) : r.attr(t), this.normalizeAttributeRule(n, a, t, i);
            return n.maxlength && /-1|2147483647|524288/.test(n.maxlength) && delete n.maxlength, n
        },
        dataRules: function(e) {
            var t, i, n = {},
                r = d(e),
                a = e.getAttribute("type");
            for (t in d.validator.methods) "" === (i = r.data("rule" + t.charAt(0).toUpperCase() + t.substring(1).toLowerCase())) && (i = !0), this.normalizeAttributeRule(n, a, t, i);
            return n
        },
        staticRules: function(e) {
            var t = {},
                i = d.data(e.form, "validator");
            return t = i.settings.rules ? d.validator.normalizeRule(i.settings.rules[e.name]) || {} : t
        },
        normalizeRules: function(n, r) {
            return d.each(n, function(e, t) {
                if (!1 === t) delete n[e];
                else if (t.param || t.depends) {
                    var i = !0;
                    switch (typeof t.depends) {
                        case "string":
                            i = !!d(t.depends, r.form).length;
                            break;
                        case "function":
                            i = t.depends.call(r, r)
                    }
                    i ? n[e] = t.param === undefined || t.param : (d.data(r.form, "validator").resetElements(d(r)), delete n[e])
                }
            }), d.each(n, function(e, t) {
                n[e] = d.isFunction(t) && "normalizer" !== e ? t(r) : t
            }), d.each(["minlength", "maxlength"], function() {
                n[this] && (n[this] = Number(n[this]))
            }), d.each(["rangelength", "range"], function() {
                var e;
                n[this] && (d.isArray(n[this]) ? n[this] = [Number(n[this][0]), Number(n[this][1])] : "string" == typeof n[this] && (e = n[this].replace(/[\[\]]/g, "").split(/[\s,]+/), n[this] = [Number(e[0]), Number(e[1])]))
            }), d.validator.autoCreateRanges && (null != n.min && null != n.max && (n.range = [n.min, n.max], delete n.min, delete n.max), null != n.minlength) && null != n.maxlength && (n.rangelength = [n.minlength, n.maxlength], delete n.minlength, delete n.maxlength), n
        },
        normalizeRule: function(e) {
            var t;
            return "string" == typeof e && (t = {}, d.each(e.split(/\s/), function() {
                t[this] = !0
            }), e = t), e
        },
        addMethod: function(e, t, i) {
            d.validator.methods[e] = t, d.validator.messages[e] = i !== undefined ? i : d.validator.messages[e], t.length < 3 && d.validator.addClassRules(e, d.validator.normalizeRule(e))
        },
        methods: {
            required: function(e, t, i) {
                return this.depend(i, t) ? "select" === t.nodeName.toLowerCase() ? (i = d(t).val()) && 0 < i.length : this.checkable(t) ? 0 < this.getLength(e, t) : e !== undefined && null !== e && 0 < e.length : "dependency-mismatch"
            },
            email: function(e, t) {
                return this.optional(t) || /^[a-zA-Z0-9.!#$%&'*+\/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*$/.test(e)
            },
            url: function(e, t) {
                return this.optional(t) || /^(?:(?:(?:https?|ftp):)?\/\/)(?:\S+(?::\S*)?@)?(?:(?!(?:10|127)(?:\.\d{1,3}){3})(?!(?:169\.254|192\.168)(?:\.\d{1,3}){2})(?!172\.(?:1[6-9]|2\d|3[0-1])(?:\.\d{1,3}){2})(?:[1-9]\d?|1\d\d|2[01]\d|22[0-3])(?:\.(?:1?\d{1,2}|2[0-4]\d|25[0-5])){2}(?:\.(?:[1-9]\d?|1\d\d|2[0-4]\d|25[0-4]))|(?:(?:[a-z\u00a1-\uffff0-9]-*)*[a-z\u00a1-\uffff0-9]+)(?:\.(?:[a-z\u00a1-\uffff0-9]-*)*[a-z\u00a1-\uffff0-9]+)*(?:\.(?:[a-z\u00a1-\uffff]{2,})).?)(?::\d{2,5})?(?:[/?#]\S*)?$/i.test(e)
            },
            date: (i = !1, function(e, t) {
                return i || (i = !0, this.settings.debug && window.console && console.warn("The `date` method is deprecated and will be removed in version '2.0.0'.\nPlease don't use it, since it relies on the Date constructor, which\nbehaves very differently across browsers and locales. Use `dateISO`\ninstead or one of the locale specific methods in `localizations/`\nand `additional-methods.js`.")), this.optional(t) || !/Invalid|NaN/.test(new Date(e).toString())
            }),
            dateISO: function(e, t) {
                return this.optional(t) || /^\d{4}[\/\-](0?[1-9]|1[012])[\/\-](0?[1-9]|[12][0-9]|3[01])$/.test(e)
            },
            number: function(e, t) {
                return this.optional(t) || /^(?:-?\d+|-?\d{1,3}(?:,\d{3})+)?(?:\.\d+)?$/.test(e)
            },
            digits: function(e, t) {
                return this.optional(t) || /^\d+$/.test(e)
            },
            minlength: function(e, t, i) {
                e = d.isArray(e) ? e.length : this.getLength(e, t);
                return this.optional(t) || i <= e
            },
            maxlength: function(e, t, i) {
                e = d.isArray(e) ? e.length : this.getLength(e, t);
                return this.optional(t) || e <= i
            },
            rangelength: function(e, t, i) {
                e = d.isArray(e) ? e.length : this.getLength(e, t);
                return this.optional(t) || e >= i[0] && e <= i[1]
            },
            min: function(e, t, i) {
                return this.optional(t) || i <= e
            },
            max: function(e, t, i) {
                return this.optional(t) || e <= i
            },
            range: function(e, t, i) {
                return this.optional(t) || e >= i[0] && e <= i[1]
            },
            step: function(e, t, i) {
                var n, r = d(t).attr("type"),
                    a = "Step attribute on input type " + r + " is not supported.",
                    s = new RegExp("\\b" + r + "\\b"),
                    o = function(e) {
                        e = ("" + e).match(/(?:\.(\d+))?$/);
                        return e && e[1] ? e[1].length : 0
                    },
                    l = function(e) {
                        return Math.round(e * Math.pow(10, n))
                    },
                    u = !0;
                if (r && !s.test(["text", "number", "range"].join())) throw new Error(a);
                return n = o(i), (o(e) > n || l(e) % l(i) != 0) && (u = !1), this.optional(t) || u
            },
            equalTo: function(e, t, i) {
                i = d(i);
                return this.settings.onfocusout && i.not(".validate-equalTo-blur").length && i.addClass("validate-equalTo-blur").on("blur.validate-equalTo", function() {
                    d(t).valid()
                }), e === i.val()
            },
            remote: function(n, r, e, a) {
                if (this.optional(r)) return "dependency-mismatch";
                a = "string" == typeof a && a || "remote";
                var s, t, o = this.previousValue(r, a);
                return this.settings.messages[r.name] || (this.settings.messages[r.name] = {}), o.originalMessage = o.originalMessage || this.settings.messages[r.name][a], this.settings.messages[r.name][a] = o.message, t = d.param(d.extend({
                    data: n
                }, (e = "string" == typeof e ? {
                    url: e
                } : e).data)), o.old === t ? o.valid : (o.old = t, (s = this).startRequest(r), (t = {})[r.name] = n, d.ajax(d.extend(!0, {
                    mode: "abort",
                    port: "validate" + r.name,
                    dataType: "json",
                    data: t,
                    context: s.currentForm,
                    success: function(e) {
                        var t, i = !0 === e || "true" === e;
                        s.settings.messages[r.name][a] = o.originalMessage, i ? (t = s.formSubmitted, s.resetInternals(), s.toHide = s.errorsFor(r), s.formSubmitted = t, s.successList.push(r), s.invalid[r.name] = !1, s.showErrors()) : (t = {}, e = e || s.defaultMessage(r, {
                            method: a,
                            parameters: n
                        }), t[r.name] = o.message = e, s.invalid[r.name] = !0, s.showErrors(t)), o.valid = i, s.stopRequest(r, i)
                    }
                }, e)), "pending")
            }
        }
    });
    var i, n, r = {};
    return d.ajaxPrefilter ? d.ajaxPrefilter(function(e, t, i) {
        var n = e.port;
        "abort" === e.mode && (r[n] && r[n].abort(), r[n] = i)
    }) : (n = d.ajax, d.ajax = function(e) {
        var t = ("mode" in e ? e : d.ajaxSettings).mode,
            i = ("port" in e ? e : d.ajaxSettings).port;
        return "abort" === t ? (r[i] && r[i].abort(), r[i] = n.apply(this, arguments), r[i]) : n.apply(this, arguments)
    }), d
}), ! function(e) {
    "function" == typeof define && define.amd ? define(["jquery"], e) : "object" == typeof module && module.exports ? module.exports = e(require("jquery")) : e(jQuery)
}(function(n) {
    function i(e, t, i) {
        this.d = e, this.$d = i, this.pageIndex = t.data.pageIndex || 1, this.size = t.data.pageSize || 30, this.pageCount = t.data.pageCount || Math.ceil(t.data.recordCount / this.size), 1 == this.pageIndex && 0 == this.pageCount && (this.pageCount = 1), this.done = t.done || n.noop(), this.render(t.data), this.init(t)
    }
    return i.prototype.render = function(e) {
        e = '<div class="pagination">            <select class="pagesize">    <option value="10">10</option>  <option value="20">20</option>  <option value="30" selected>30</option>  <option value="60">60</option>  <option value="100">100</option>  </select>            第 <span class="pageindex">' + this.pageIndex + '</span> 页             共 <span class="pagecount">' + this.pageCount + '</span> 页             共 <span class="recordcount">' + e.recordCount + '</span> 条             <a href="javascript:void(0)" class="btn-first">首页</a>             <a href="javascript:void(0)" class="btn-prev">上一页</a>             <a href="javascript:void(0)" class="btn-next">下一页</a>             <a href="javascript:void(0)" class="btn-last">尾页</a>             <input type="text" class="input-index">             <input type="button" class="btn btn-go" value="GO">         </div>';
        this.d.innerHTML = e
    }, i.prototype.init = function(e) {
        var t = this;
        this.$index = n(".pageindex", this.d), this.$count = n(".pagecount", this.d), this.$total = n(".recordcount", this.d), this.$pagesize = n(".pagesize", this.d).val(this.size).change(function() {
            var e = this.value;
            return t.$d.each(function() {
                this.pagination.size = e, this.pagination.$pagesize.val(e)
            }), t.done(1, t.size), !1
        }), this.input_index = n(".input-index", this.d).on("blur", function() {
            var e = parseInt(this.value, 10);
            isNaN(e) || e <= 0 ? this.value = "" : e > t.pageCount && (this.value = t.pageCount)
        }).on("keydown", function(e) {
            if (13 === e.keyCode) return n(this).triggerHandler("blur"), t.go.trigger("click"), !1
        }), this.go = n(".btn-go", this.d).on("click", function() {
            /\s*\d+\s*/.test(t.input_index.val()) && (t.pageIndex = parseInt(t.input_index.val(), 10), t.$index.html(t.pageIndex), t.done(t.pageIndex, t.size))
        }), this.fnFirst = n(".btn-first", this.d).on("click", function() {
            1 != t.pageIndex && (t.pageIndex = 1, t.$index.html(t.pageIndex), t.done(1, t.size))
        }), this.fnPrev = n(".btn-prev", this.d).on("click", function() {
            1 < t.pageIndex && (--t.pageIndex, t.$index.html(t.pageIndex), t.done(t.pageIndex, t.size))
        }), this.fnNext = n(".btn-next", this.d).on("click", function() {
            t.pageIndex < t.pageCount && (t.pageIndex += 1, t.$index.html(t.pageIndex), t.done(t.pageIndex, t.size))
        }), this.fnLast = n(".btn-last", this.d).on("click", function() {
            t.pageIndex != t.pageCount && (t.pageIndex = t.pageCount, t.$index.html(t.pageIndex), t.done(t.pageIndex, t.size))
        })
    }, i.prototype.update = function(e) {
        this.pageIndex = e.data.pageIndex || 1, this.pageCount = e.data.pageCount || Math.ceil(e.data.recordCount / this.size), this.$index.html(this.pageIndex), this.$count.html(this.pageCount), this.$total.html(e.data.recordCount), this.$pagesize.val(this.size)
    }, n.fn.pagination = function(e) {
        e = e || {};
        var t = this;
        return this.each(function() {
            this.pagination ? this.pagination.update(e) : this.pagination = new i(this, e, t)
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

    function Loader(e, t) {
        e = e || {}, this.template = null, this.jsondata = e.jsondata || {
            Status: 1,
            Data: {}
        }, this.bd = e.bd || null, this.timer_html = null, this.timer_bind = null, this.success = e.success || null, this.renderSuccess = e.renderSuccess || null, this.compile = e.compile || null, this.loadid = t, this.flag = 0, this.loadcount = 2, this.hash = e.hash, this.loadPage(e, t)
    }
    $.ajaxSetup({
        global: !1,
        cache: !1
    }), Loader.prototype.loadPage = function(e, t) {
        this.getHTML(e = e || {}), this.getJSON(e, t)
    }, Loader.prototype.render = function(e) {
        ie9 && (e = e.replace(/\/td>\s+<td/g, "/td><td"));
        var t = this;
        this.success ? this.success(e, this.jsondata) : (this.unbind(this.bd), this.bd.html(e), this.renderElement(), this.renderSuccess && this.renderSuccess(this.jsondata)), this.timer_bind = setTimeout(function() {
            t.bind(t.bd, t.jsondata), t.destroy()
        }, 0), G.iclick && this.hash && doc.triggerHandler("setHash")
    }, Loader.prototype.renderElement = function(bd) {
        var action, param, template, _bd = bd || this.bd;
        $("[async]", _bd).each(function() {
            action = this.getAttribute("action"), this.format = this.getAttribute("format") ? eval(this.getAttribute("format")) : null, this.removeAttribute("async"), param = $.unparam(this.getAttribute("param")), template = $("#" + this.getAttribute("template")).html(), loadModule({
                html: template,
                json: action,
                bd: $(this),
                param: param,
                jsonSuccess: $.proxy(function(e) {
                    return this.format ? this.format(e) : e
                }, this)
            })
        })
    }, Loader.prototype.destroy = function() {
        this.timer_bind && clearTimeout(this.timer_bind), this.template = null, this.jsondata = null, this.bd = null, this.timer_html = null, this.timer_bind = null, this.flag = null, this.loadcount = null, G[this.loadid] = null, delete G[this.loadid], this.success = null, this.renderSuccess = null, this.compile = null, this.hash = null
    }, Loader.prototype.getHTML = function(t) {
        var i, n = this;
        /<\w+.*?>/.test(t.html) ? (this.template = t.html, this.flag += 1, this.flashHTML(t)) : (i = t.html ? /\.html$/.test(t.html) ? t.html : G.map[t.module][t.html][0] : (G.map[t.module] instanceof Array ? G.map : G.map[t.module])[t.module][0], G.cache[i] ? (this.template = G.cache[i], this.flag += 1, this.flashHTML(t)) : G.util.getHTML({
            url: i,
            success: function(e) {
                n.template = G.cache[i] = e, n.flag += 1, t.hash && t.hash != G.util.getHash() && t.hash != G.tmp_hash || n.flashHTML(t, n.jsondata)
            },
            error: function() {}
        }))
    }, Loader.prototype.getJSON = function(t, e) {
        var i, n = this,
            r = [];
        if (t.json ? /^\/.+/.test(t.json) ? i = t.json : "object" != typeof t.json && (i = (r = G.map[t.module][t.json])[1]) : t.module && (i = (r = G.map[t.module] instanceof Array ? G.map[t.module] : G.map[t.module][t.html || t.module])[1]), i) {
            if (r[3])
                for (var a in r[3]) t.param[a] || (t.param[a] = r[3][a]);
            G.get({
                url: i,
                data: t.param,
                success: function(e) {
                    n.flag += 1, n.jsondata = e, t.jsonSuccess ? n.jsondata = t.jsonSuccess(e) || e : r[2] && (n.jsondata = r[2](e, t.param)), t.hash && t.hash != G.util.getHash() && t.hash != G.tmp_hash || n.flashHTML(t)
                },
                error: function() {
                    t.jsonError && t.jsonError()
                },
                business: t.business
            })
        } else this.jsondata = r[2] ? r[2](this.jsondata, t.param) : t.json || this.jsondata, this.flag += 1, this.flashHTML(t)
    }, Loader.prototype.flashHTML = function(a) {
        if (this.jsondata && this.jsondata.isCanceled) return !1;
        var e, t, i, s, o = this;
        if (!(this.flag < this.loadcount)) {
            var n, r = "";
            if (reg_include.test(this.template)) {
                for (e = this.template.match(reg_include), this.loadcount += e.length, t = 0, i = e.length; t < i; t++) s = e[t].split(/\s+/)[1], ! function() {
                    var i, t = s,
                        n = "",
                        r = new RegExp("#include\\s+" + s);
                    G.cache[t] ? (n = G.cache[t], o.template = o.template.replace(r, n), n = null, o.flag++, o.flashHTML(a)) : i = G.util.getHTML({
                        url: "/Htmls/" + t + ".html",
                        timeout: 5e3,
                        success: function(e) {
                            G.cache[t] = n = e
                        },
                        complete: function(e, t) {
                            "timeout" == t && i.abort(), o.template = o.template.replace(r, n), n = null, o.flag++, o.flashHTML(a)
                        }
                    })
                }();
                return !1
            }
            for (; reg_template.test(this.template);) tpl_id = this.template.match(reg_template)[1], match_tpl = (match_tpl = this.template.match(new RegExp("<script.*id=['\"]" + tpl_id + "['\"][^>]*?>([\\s\\S]*?)<\\/script>"))) && match_tpl[1] ? match_tpl[1] : "", this.template = this.template.replace(reg_template, match_tpl);
            this.template = this.template.replace(new RegExp("<script[^>]*?>[\\s\\S]*?<\\/script>", "ig"), function(e) {
                return r += e, ""
            }), this.jsondata.Param = a.param || {}, this.jsondata.sscGameSetting = G.sscGameSetting || {}, this.jsondata.sscGameOrder = G.sscGameOrder || {}, $.extend(this.jsondata, window.Global), n = G.util.compile(this.template, this.jsondata), n += r, this.render(n), r = null
        }
    }, Loader.prototype.bind = function(e, n) {
        e && e.length && $("div[name=module]", e).each(function() {
            var t = this,
                i = (this.json = n, this.id);
            require([$(this).attr("use")], function(e) {
                G.instance[i] = new e(t), G.instance[i].init()
            })
        })
    }, Loader.prototype.unbind = function(e) {
        e && e.length && $("div[name=module]", e).each(function() {
            var e = this.id;
            G.instance[e] && (G.instance[e].destroy && G.instance[e].destroy(), this.json = null, G.util.destroy(G.instance[e]), G.instance[e] = null, delete G.instance[e])
        })
    };
    var G = {
        cache: {},
        instance: {},
        modules: {},
        iclick: !1,
        tmp_hash: "",
        format: {},
        sscGameSetting: {},
        sscGameOrder: {}
    };
    G.util = {
        compile: function(e, t) {
            return template.compile(e)(t)
        },
        load: function(e) {
            var t = $.now();
            G[t] = new Loader(e, t)
        },
        destroy: function(e) {
            var t, i;
            for (i in e.d && (t = e.d[0].id, e.d.off(), doc.off("." + t)), e) e[i] instanceof jQuery && (e[i].off(), e[i] = null, delete e[i])
        },
        getHTML: function(i) {
            return $.ajax({
                url: i.url + "?v=" + VERSION,
                timeout: i.timeout,
                dataType: "html",
                cache: i.cache || !0,
                success: function(e) {
                    i.success && i.success(e)
                },
                error: function() {
                    i.error && i.error()
                },
                complete: function(e, t) {
                    i.complete && i.complete(e, t)
                }
            })
        },
        setCookie: function(e, t) {
            var i = new Date;
            i.setTime(i.getTime() + 2592e6), document.cookie = e + "=" + escape(t) + ";expires=" + i.toGMTString()
        },
        getCookie: function(e) {
            e = new RegExp("(^| )" + e + "=([^;]*)(;|$)"), e = document.cookie.match(e);
            return e ? unescape(e[2]) : null
        },
        delCookie: function(e) {
            var t = new Date,
                i = (t.setTime(t.getTime() - 1), G.util.getCookie(e));
            null != i && (document.cookie = e + "=" + i + ";expires=" + t.toGMTString())
        },
        formatHash: function() {
            var o = ["^#!([a-zA-Z0-9_]+).?", "#![a-zA-Z0-9_]+\\.([a-zA-Z0-9_]+)", "\\|([a-zA-Z0-9_]+)", "\\?(.+)"],
                l = ["module", "html", "json", "param"];
            return function(e) {
                for (var t, i, n, r = 0, a = {}, s = {}; o[r];) t = e.match(new RegExp(o[r])), a[l[r]] = t ? t[1] : undefined, r++;
                return a.param && (i = a.param.split("&"), $.each(i, function(e, t) {
                    n = t.split("="), s[n[0]] = n[1]
                }), a.param = s), a
            }
        }(),
        getHash: function(e) {
            return "#" + decodeURIComponent(e || location.href).replace(/^[^#]*#?(.*)$/, "$1")
        },
        setHash: function(e) {
            G.iclick = !0, G.tmp_hash = decodeURIComponent(e), /#!.+/.test(G.tmp_hash) ? (main.removeClass("hide"), $("#ifr_main").addClass("hide"), G.util.reload(G.tmp_hash)) : (main.addClass("hide"), $("#ifr_main").removeClass("hide"), location.hash = "")
        },
        reload: function(e) {
            var e = G.util.getHash(e),
                t = G.util.formatHash(e),
                i = t.module;
            t.hash = e, t.refresh = !0, G.hashFn[i] && G.hashFn[i](t)
        },
        getQueryString: function(e) {
            e = new RegExp("(^|&)" + e + "=([^&]*)(&|$)", "i"), e = window.location.search.substr(1).match(e);
            return null != e ? unescape(e[2]) : null
        },
        key_digit: function(e) {
            var t = e.keyCode;
            return (!e.shiftKey && (47 < t && t < 58 || 95 < t && t < 106 || 46 == t || 8 == t || 9 == t || 13 == t || 37 == t || 39 == t) || 229 == t || 190 == t || 110 == t || 231 == t) && ("" != e.target.value || 48 != t && 96 != t)
        },
        debounce: function(n, r, a) {
            var s;
            return r = r || 500, a = a || !0,
                function() {
                    var e, t = this,
                        i = arguments;
                    s && clearTimeout(s), a ? (e = !s, s = setTimeout(function() {
                        s = null
                    }, r), e && n.apply(t, i)) : s = setTimeout(function() {
                        n.apply(t, i)
                    }, r)
                }
        },
        emit: function(e, t) {
            try {
                document.getElementById("ifr_main").contentWindow.doc.triggerHandler(e, [t])
            } catch (i) {}
        },
        format_thousands: function(e) {
            if (!e) return 0;
            for (var t = (e = (e + "").split("."))[0];
                /\d{4}/.test(t);) t = t.replace(/(\d+)(\d{3})/, "$1,$2");
            return t + (e[1] ? "." + e[1] : "")
        }
    }, $(["get", "post"]).each(function(e, t) {
        G[t] = function(n) {
            $.ajax({
                url: SESSIONID + n.url,
                data: n.data,
                type: t,
                dataType: "json",
                cache: n.cache,
                "async": n["async"],
                success: function(e) {
                    switch (e.Status) {
                        case 2:
                            n.bussiness ? n.bussiness(e.Data) : $.alert(e.Data.replace(/\\r\\n/g, "<br/>"));
                            break;
                        case 3:
                            if (STOP_POLLING) return !1;
                            STOP_POLLING = !0;
                            var t = location.protocol,
                                i = "" !== NAVIGATION_URL ? t + "//" + NAVIGATION_URL : "/" + window.SID + "/Member/Login";
                            "" !== e.Data ? $.alert(e.Data.replace(/\\r\\n/g, "<br/>"), function() {
                                location.href = i
                            }) : location.href = i;
                            break;
                        case 5:
                            $.alert(e.Data), $("#imgCaptcha").click(), $(".captchaContent").removeClass("hide");
                            break;
                        case 8:
                            G.util.set_usesafepassword(n.fn);
                            break;
                        case 500:
                            $.alert(e.Data.replace(/\\r\\n/g, "<br/>"));
                            break;
                        default:
                            n.success && n.success(e)
                    }
                },
                error: function(e, t, i) {
                    n.error && n.error(e, t, i), e.responseText && -1 < e.responseText.indexOf("tn_code") && window.top.location.reload()
                },
                complete: function(e, t) {
                    n.complete && n.complete(e, t)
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
        var e;
        if (!this.target && /#!/.test(this.href)) return e = G.util.getHash(this.href), G.iclick = !0, G.tmp_hash = e, G.util.reload(G.tmp_hash), !1
    }).on("setHash", function() {
        G.util.getHash(location.hash) == G.tmp_hash && (G.iclick = !1), location.hash = "#" + encodeURIComponent(G.tmp_hash.substring(1))
    })
}(window, jQuery), $(function() {
    G.hash = G.InitHash, $.fn.hashchange.src = "/Htmls/domain.html", $.fn.hashchange.domain = document.domain, $(window).hashchange(function() {
        var e, t, i;
        G.iclick ? (G.tmp_hash = null, G.iclick = !1) : (e = G.util.getHash(), i = (t = G.util.formatHash(e)).module, t.hash = e, G.hashFn[i] && G.hashFn[i](t), $.closeAll(), /#!.+/.test(e) ? (main.removeClass("hide"), $("#ifr_main").addClass("hide")) : (main.addClass("hide"), $("#ifr_main").removeClass("hide")))
    }), /#!\w+/.test(location.hash) ? main.length && G.util.setHash(G.util.getHash(location.hash)) : main.length && G.util.setHash(G.InitHash), Loader.prototype.bind($(document.body))
}), ! function() {
    function t(e, t, i) {
        var n, r, a;
        if (0 == t && 4 == i) return 0;
        switch (r = String(e), a = String(t), e = r.split(".")[1] ? r.split(".")[1].length : 0, e = (t = a.split(".")[1] ? a.split(".")[1].length : 0) < e ? e : t, r = Math.round(r * Math.pow(10, e)), a = Math.round(a * Math.pow(10, e)), i) {
            case 1:
                n = r + a;
                break;
            case 2:
                n = r - a;
                break;
            case 3:
                n = r * a;
                break;
            case 4:
                n = r / a
        }
        return t = 1 == i || 2 == i ? e : 3 == i ? 2 * e : 0, n / Math.pow(10, t)
    }
    Number.prototype.add = function(e) {
        return t.apply(null, [this, e, 1])
    }, String.prototype.add = Number.prototype.add, Number.prototype.sub = function(e) {
        return t.apply(null, [this, e, 2])
    }, String.prototype.sub = Number.prototype.sub, Number.prototype.mul = function(e) {
        return t.apply(null, [this, e, 3])
    }, String.prototype.mul = Number.prototype.mul, Number.prototype.div = function(e) {
        return t.apply(null, [this, e, 4])
    }, String.prototype.div = Number.prototype.div, Array.prototype.indexOf || (Array.prototype.indexOf = function(e, t) {
        var i;
        if (null == this) throw new TypeError('"this" is null or not defined');
        var n = Object(this),
            r = n.length >>> 0;
        if (0 != r) {
            t = +t || 0;
            if (!(r <= (t = Math.abs(t) === Infinity ? 0 : t)))
                for (i = Math.max(0 <= t ? t : r - Math.abs(t), 0); i < r;) {
                    if (i in n && n[i] === e) return i;
                    i++
                }
        }
        return -1
    })
}(), $.extend($, {
    unparam: function(e) {
        if ("" == e || e == undefined) return {};
        for (var t, i = e.split("&"), n = i.length, r = 0, a = {}; r < n; r++) a[(t = i[r].split("="))[0]] = t[1] ? decodeURIComponent(t[1]) : "";
        return a
    }
}), $.extend(G, {
    subcompanyid: 0
}), $.extend(G.format, {
    followbet_edit: function(i) {
        var n = {},
            r = [];
        return i.Data.FollowBetMembers = i.Data.FollowBetMembers || {}, i.Data.FollowBetTargetIds = i.Data.FollowBetTargetIds || [], $.each(i.Data.Targets, function(e, t) {
            t.Selected = -1 !== $.inArray(t.MemberId, i.Data.FollowBetTargetIds), t.MemberStatus = t.IsDisabled ? " (停用) " : t.IsPaused ? " (停押) " : "", t.Selected && r.push(t.Account + '<span class="red">' + t.MemberStatus + "</span>"), n[t.MemberLevel] ? n[t.MemberLevel].push(t) : n[t.MemberLevel] = [t]
        }), i.Data.Targets = n, i.Data.TargetMemberNames = r, i.Data.LotterySelected = {}, $.each(i.Data.GameIds, function() {
            i.Data.LotterySelected[this] = !0
        }), i
    }
}), $.extend(G.util, {
    now: function() {
        var e = new Date,
            t = e.getFullYear(),
            i = (i = e.getMonth() + 1) < 10 ? "0" + i : i,
            e = e.getDate();
        return t + "-" + i + "-" + (e < 10 ? "0" + e : e)
    },
    set_usesafepassword: function(e) {
        $.dialog({
            title: "设定安全设置密码",
            html: "/Htmls/SetUserSafePassword/SetUserSafePassword.html",
            param: {
                fn: e
            }
        })
    },
    usesafepassword: function(e) {
        $.dialog({
            title: "安全设置密码",
            html: $("#tpl_safepassword").html(),
            param: {
                fn: e
            }
        })
    },
    chineseDigits: function(e) {
        var t = "";
        return t = /^\d+$/.test(e += "") ? G.dict.digits[e.length] : t
    },
    prop: function() {
        var e = arguments;
        return 0 == e.length ? "" : 1 == e.length ? G[e[0]] : void(e[2] ? G.util.setCookie(e[0], e[1]) : G[e[0]] = e[1])
    },
    evenRound: function(e, t) {
        e = e || 0;
        var t = t || 0,
            i = Math.pow(10, t),
            e = +(t ? e * i : e).toFixed(10),
            n = Math.floor(e),
            r = e - n,
            r = .5 - 1e-8 < r && r < .5 + 1e-8 ? n % 2 == 0 ? n : n + 1 : Math.round(e);
        return t ? r / i : r
    },
    format_thousands: function(e) {
        for (var t = (e = (e + "").split("."))[0];
            /\d{4}/.test(t);) t = t.replace(/(\d+)(\d{3})/, "$1,$2");
        return t + (e[1] ? "." + e[1] : "")
    },
    format_mathround: function(e, t) {
        t = t || 0, e = parseFloat(e), e = e < 0 ? -1 * G.util.evenRound(Math.abs(e), t) : G.util.evenRound(e, t);
        return G.util.format_thousands(e)
    }
}), template.helper("format_sel_MemberLevel", function(e, t, i) {
    for (var n = "", r = 0 === t || 1 === t ? 2 : t; r < 11; r++) n += "<option value='" + r + "' " + (i.MemberLevel == r ? "selected" : "") + ">" + G.dict.level_name[r] + "</option>";
    return n
}), template.helper("format_level_name", function(e, t) {
    return 0 == e || 0 == t ? G.dict.level_name[0] : G.dict.level_name[t || e || Global.Level]
}), template.helper("format_handicap_name", function(e) {
    var t = G.dict.handicap_name[e];
    return t || e
}), template.helper("format_percent", function(e, t, i, n, r) {
    return i ? !r || r - 1 < n ? "" : "-" : G.util.evenRound(e, t) + "%"
}), template.helper("format_value_general", function(e, t, i, n, r) {
    return i ? !r || r - 1 < n ? "" : "-" : t < -1 ? (showval = G.util.evenRound(e.mul(100), Math.abs(t)) + "%", e < 0 ? "<span class='red'>" + showval + "</span>" : showval) : -1 == t ? G.util.evenRound(e.mul(100), 0) + "%" : (t = t || 0, showval = G.util.format_thousands(G.util.evenRound(e, t)), e < 0 ? "<span class='red'>" + showval + "</span>" : showval)
}), template.helper("format_value_green", function(e, t, i, n, r) {
    return i ? !r || n == r - 1 ? "" : "-" : t < -1 ? G.util.evenRound(e.mul(100), Math.abs(t)) + "%" : -1 == t ? G.util.evenRound(e.mul(100), 0) + "%" : (t = t || 0, showval = G.util.format_thousands(G.util.evenRound(e, t)), e < 0 ? "<span class='red'>" + showval + "</span>" : 0 < e ? "<span class='green'>" + showval + "</span>" : showval)
}), template.helper("format_parent_item", function(e, t, i, n, r, a) {
    return 0 < e ? (e = (e = "") + "<div>" + t + "</div><div>" + i + "</div>", 2400 <= n && n < 2500 && 1 != a && (e += '<div">' + r + "</div > "), e) : "-"
}), template.helper("format_result_color", function(e) {
    return "<span class='" + ("赢" == e ? "green" : "输" == e ? "red" : "") + "'>" + e + "</span>"
}), template.helper("format_mathround", function(e, t) {
    return G.util.format_mathround(e, t)
}), template.helper("format_chineseDigits", function(e) {
    return G.util.chineseDigits(e)
}), template.helper("format_handicap_name", function(e) {
    return G.dict.handicap_name[e]
}), $.validator.addMethod("integer", function(e, t) {
    return this.optional(t) || /^-?\d+$/.test(e)
}, "请输入整数"), template.helper("format_water_hd_group", function(e) {
    return G.dict.water_hd_group[e]
}), template.helper("format_check_water_multi_group", function(e) {
    return $.inArray(e, G.dict.check_water_multi_group)
}), template.helper("format_water_markettype_name", function(e) {
    return G.dict.water_market_type_id[e] ? G.dict.water_market_type_id[e].replace(/{Zodiac}/g, Global.Zodiac) : e
}), template.helper("format_seven_markettype_name", function(e) {
    return G.dict.seven_market_type_id[e]
}), $.validator.addMethod("newPWD_equalTo_oldPWD", function(e, t, i) {
    i = $(i);
    return this.settings.onfocusout && i.not(".validate-equalTo-blur").length && i.addClass("validate-equalTo-blur").on("blur.validate-equalTo", function() {
        $(t).valid()
    }), e !== i.val()
}, "新密码不应与旧密码相同！"), G.InitHash = window.Global ? "#!lastnews?DataLimit=30" : "", G.dict = {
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
        11: "百亿",
        12: "千亿"
    },
    water_hd_group: {
        2037: "生肖,尾数",
        2041: "连码",
        2046: "不中",
        2054: "生肖连",
        2062: "尾数连",
        2068: "多选中一",
        2074: "特平中",
        2079: "合肖",
        2087: "七码",
        2103: "一肖量",
        2109: "尾数量",
        2116: "比大小",
        2122: "特码半波"
    },
    check_water_multi_group: [2087, 2088, 2089, 2090, 2091, 2092, 2093, 2094, 2095, 2096, 2097, 2098, 2099, 2100, 2101, 2102, 2103, 2104, 2105, 2106, 2107, 2108, 2109, 2110, 2111, 2112, 2113, 2114, 2122, 2123, 2124, 2125, 2126, 2127, 2128, 2129, 2130, 2131, 2132, 2133, 2134, 2135, 2136],
    water_market_type_id: {
        2028: "特码A",
        2029: "特码B",
        2030: "正码",
        2137: "正1特A",
        2138: "正1特B",
        2032: "特码六肖",
        2033: "两面",
        2034: "过关",
        2035: "特码生肖/{Zodiac}",
        2036: "五行/土",
        2037: "生肖中/{Zodiac}",
        2038: "生肖不中/{Zodiac}",
        2039: "尾数中/0",
        2040: "尾数不中/0",
        2041: "二全中",
        2042: "二中特/OTHER",
        2043: "二特串",
        2044: "三全中",
        2045: "三中二/中三",
        2046: "五不中/{Zodiac}",
        2047: "六不中/{Zodiac}",
        2048: "七不中/{Zodiac}",
        2049: "八不中/{Zodiac}",
        2050: "九不中/{Zodiac}",
        2051: "十不中/{Zodiac}",
        2052: "十一不中/{Zodiac}",
        2053: "十二不中/{Zodiac}",
        2054: "二肖连中/{Zodiac}",
        2055: "二肖连不中",
        2056: "三肖连中/{Zodiac}",
        2057: "三肖连不中",
        2058: "四肖连中/{Zodiac}",
        2059: "四肖连不中",
        2060: "五肖连中/{Zodiac}",
        2061: "五肖连不中",
        2062: "二尾连中",
        2063: "二尾连不中/0",
        2064: "三尾连中",
        2065: "三尾连不中/0",
        2066: "四尾连中",
        2067: "四尾连不中/0",
        2068: "五中一",
        2069: "六中一",
        2070: "七中一",
        2071: "八中一",
        2072: "九中一",
        2073: "十中一",
        2074: "一粒任中",
        2075: "二粒任中",
        2076: "三粒任中",
        2077: "四粒任中",
        2078: "五粒任中",
        2079: "二合肖中",
        2080: "二合肖不中",
        2081: "三合肖中",
        2082: "三合肖不中",
        2083: "四合肖中",
        2084: "四合肖不中",
        2085: "五合肖中",
        2086: "五合肖不中",
        2087: "0",
        2088: "1",
        2089: "2",
        2090: "3",
        2091: "4",
        2092: "5",
        2093: "6",
        2094: "7",
        2095: "0",
        2096: "1",
        2097: "2",
        2098: "3",
        2099: "4",
        2100: "5",
        2101: "6",
        2102: "7",
        2103: "2",
        2104: "3",
        2105: "4",
        2106: "5",
        2107: "6",
        2108: "7",
        2109: "2",
        2110: "3",
        2111: "4",
        2112: "5",
        2113: "6",
        2114: "7",
        2115: "四全中",
        2116: "一比一",
        2117: "一比二",
        2118: "一比三",
        2119: "一比四",
        2120: "一比五",
        2121: "一比六",
        2122: "特码半波单双单",
        2123: "特码半波单双双",
        2124: "特码半波大小大",
        2125: "特码半波大小小",
        2126: "特码颜色",
        2127: "特码半波单双单",
        2128: "特码半波单双双",
        2129: "特码半波大小大",
        2130: "特码半波大小小",
        2131: "特码颜色",
        2132: "特码半波单双单",
        2133: "特码半波单双双",
        2134: "特码半波大小大",
        2135: "特码半波大小小",
        2136: "特码颜色"
    },
    seven_market_type_id: {
        1501: "一定位",
        1502: "一定位",
        1503: "一定位",
        1504: "一定位",
        1505: "一定位",
        2001: "二字現",
        2401: "二定位",
        2402: "二定位",
        2403: "二定位",
        2404: "二定位",
        2405: "二定位",
        2406: "二定位",
        2501: "五位二定",
        2502: "五位二定",
        2503: "五位二定",
        2504: "五位二定",
        3001: "三字现",
        3401: "三定位",
        3402: "三定位",
        3403: "三定位",
        3404: "三定位",
        4001: "四字現",
        4401: "四定位"
    }
}, G.map = {
    lastnews: ["/Htmls/lastnews.html", "/Notice/GetLatestNotices"],
    password: ["/Htmls/password.html"],
    account: {
        parent: ["/Htmls/Account/parent.html", "/Member/GetLowerMember"],
        add: ["/Htmls/Account/add.html"],
        edit_member: ["/Htmls/Account/edit.html"]
    },
    operator: {
        operator: ["/Htmls/Operator/list.html", "/Operator/GetOperatorList"],
        add: ["/Htmls/Operator/add.html", "/Operator/GetOperatorGroupList"],
        edit: ["/Htmls/Operator/edit.html", "/Operator/GetOperatorData"],
        log: ["/Htmls/Operator/loginlog.html", "/Operator/GetLoginLog"]
    },
    operator_group: {
        operator_group: ["/Htmls/OperatorGroup/list.html", "/Operator/GetOperatorGroupList"],
        add: ["/Htmls/OperatorGroup/edit.html"],
        edit: ["/Htmls/OperatorGroup/edit.html", "/Operator/GetOperatorGroupData"]
    },
    subcompany: {
        subcompany: ["/Htmls/SubCompany/list.html", "/SubCompany/GetSubCompanyList", function(e) {
            return $.each(e.Data.Data, function(e, t) {
                var i = {};
                t.SafeCodeType = t.SafeCodeType.split(","), $.each(t.SafeCodeType, function(e, t) {
                    i[t] = 1
                }), t.SafeCodeType = i
            }), e
        }]
    },
    followbet: {
        list: ["/Htmls/followbet/list.html", "/FollowBet/GetFollowBetList"],
        add: ["/Htmls/followbet/add.html"],
        edit: [null, "/FollowBet/GetFollowBetDetail", function(e, t) {
            return G.format.followbet_edit(e)
        }],
        log: ["/Htmls/followbet/log.html", "/FollowBet/GetFollowBetLog"]
    },
    notice: {
        notice: ["/Htmls/Notice/list.html", "/Notice/GetNoticeList"]
    },
    log: {
        log: ["/Htmls/SystemLog/notice.html", "/SystemLog/GetNoticeLogs"],
        memberlogin: ["/Htmls/SystemLog/memberlogin.html", "/Member/GetLoginLog"],
        membermanage: ["/Htmls/SystemLog/membermanage.html", "/Member/GetManageLog"]
    },
    savedraw_log: ["/Htmls/SaveDrawLog/list.html"],
    report: {
        report: ["/Htmls/Report/report.html", "/Report/GetReportLimitDays"],
        list: ["/Htmls/Report/list.html", "/Report/GetReportSummary"],
        discount: ["/Htmls/Report/Discount/list.html", "/Report/GetReportDiscountSummary"],
        discount_member_summary: ["/Htmls/Report/Discount/member-summary.html", "/Report/GetReportDiscountMemberSummary"],
        discount_detail: ["/Htmls/Report/Discount/detail.html", "/Report/GetReportDiscountBetDetail"],
        ledger: ["/Htmls/Report/Ledger/list.html", "/Report/GetLedgerSummary"],
        larger: ["/Htmls/Report/Ledger/list-larger.html"],
        myhold: ["/Htmls/Report/Ledger/list-myhold.html"],
        member_summary: ["/Htmls/Report/member-summary.html", "/Report/GetReportMemberSummary"],
        detail: ["/Htmls/Report/detail.html", "/Report/GetReportBetDetail"]
    },
    trading_backend_report: {
        trading_backend_report: ["/Htmls/TradingBackendReport/report.html", "/TradingBackendReport/GetInit/"],
        list: ["/Htmls/TradingBackendReport/list.html", "/TradingBackendReport/GetReportSummary"],
        ledger: ["/Htmls/TradingBackendReport/Ledger/list.html", "/TradingBackendReport/GetLedgerReport"],
        larger: ["/Htmls/TradingBackendReport/Ledger/list-larger.html"],
        myhold: ["/Htmls/TradingBackendReport/Ledger/list-myhold.html"],
        contribution: ["/Htmls/TradingBackendReport/contribution.html", "/TradingBackendReport/GetContributionSummery"],
        member_summary: ["/Htmls/TradingBackendReport/member-summary.html", "/TradingBackendReport/GetReportMemberSummary"],
        detail: ["/Htmls/TradingBackendReport/detail.html", "/TradingBackendReport/GetReportBetDetail"]
    },
    profit_report: {
        profit_report: ["/Htmls/ProfitReport/report.html", "/ProfitReport/GetInit"],
        list: ["/Htmls/ProfitReport/list.html", "/ProfitReport/GetReportSummary"],
        ledger: ["/Htmls/ProfitReport/Ledger/list.html", "/ProfitReport/GetLedgerSummary"],
        larger: ["/Htmls/ProfitReport/Ledger/list-larger.html"],
        myhold: ["/Htmls/ProfitReport/Ledger/list-myhold.html"],
        contribution: ["/Htmls/ProfitReport/contribution.html", "/Report/GetContributionSummery"],
        member_summary: ["/Htmls/ProfitReport/member-summary.html", "/ProfitReport/GetReportMemberSummary"],
        detail: ["/Htmls/ProfitReport/detail.html", "/ProfitReport/GetReportBetDetail"]
    },
    total_report: {
        total_report: ["/Htmls/TotalReport/report.html", "/Report/GetReportLimitDays"],
        list: ["/Htmls/TotalReport/list.html", "/Report/GetReportSummary"],
        ledger: ["/Htmls/TotalReport/Ledger/list.html", "/Report/GetLedgerSummary"],
        larger: ["/Htmls/TotalReport/Ledger/list-larger.html"],
        myhold: ["/Htmls/TotalReport/Ledger/list-myhold.html"],
        member_summary: ["/Htmls/TotalReport/member-summary.html", "/Report/GetReportMemberSummary"],
        detail: ["/Htmls/TotalReport/detail.html", "/Report/GetReportBetDetail"]
    },
    report_sell: {
        report_sell: ["/Htmls/ReportSell/report.html"],
        list: ["/Htmls/ReportSell/list.html", "/Report/GetSellReportSummary"],
        date: ["/Htmls/ReportSell/date.html"],
        detail: ["/Htmls/ReportSell/detail.html", "/Report/GetSellReportDetail"],
        ledger: ["/Htmls/ReportSell/Ledger/list.html", "/Report/GetSellLedgerSummary"]
    }
}, G.hashFn = {
    supper: function() {
        var i = $("#nav a");
        return function(e) {
            var t = e.module;
            G.util.load({
                bd: main.scrollTop(0),
                module: t,
                param: e.param || {},
                html: e.html,
                json: e.json,
                hash: e.hash
            }), i.filter("[name=" + t + "]").addClass("active").siblings().removeClass("active")
        }
    }()
}, $.each(G.map, function(e) {
    G.hashFn[e] = G.hashFn.supper
}), $.validator.setDefaults({
    focusInvalid: !1,
    onfocusout: !1,
    onkeyup: !1,
    showErrors: function(e, t) {
        t.length && (t[0].element.focus(), layer.tips(t[0].message, t[0].element))
    }
}), layer.config({
    anim: -1,
    success: function(e, n) {
        $(".layui-layer-btn a:eq(0)", e).focus(), $("div[name=module]", e).each(function() {
            var t = this,
                i = this.id;
            require([$(this).attr("use")], function(e) {
                G.instance[i] = new e(t), G.instance[i].INDEX = n, G.instance[i].init()
            })
        })
    },
    beforeClose: function(e) {
        $("[name=module]", e).each(function() {
            G.util.destroy(G.instance[this.id])
        })
    }
}), $.each(layer, function(e, t) {
    $[e] || ($[e] = t)
}), $.extend($, {
    dialog: function(t) {
        var i = t.loadSuccess || null;
        G.util.load({
            module: t.module,
            param: t.param,
            html: t.html,
            json: t.json,
            jsondata: t.jsondata,
            jsonSuccess: t.jsonSuccess,
            success: function(e, r) {
                layer.open({
                    skin: "layer-custom",
                    type: 1,
                    title: t.title,
                    closeBtn: 1,
                    area: [t.width || "auto", t.height || "auto"],
                    shadeClose: !0,
                    content: e,
                    cancel: t.cancel,
                    success: function(e, n) {
                        $(".layui-layer-btn a:eq(0)", e).focus(), $("div[name=module]", e).each(function() {
                            var t = this,
                                i = (this.json = r, this.id);
                            require([$(this).attr("use")], function(e) {
                                G.instance[i] = new e(t), G.instance[i].INDEX = n, G.instance[i].init()
                            })
                        }), null != i && i()
                    },
                    beforeClose: function(e) {
                        $("[name=module]", e).each(function() {
                            G.util.destroy(G.instance[this.id])
                        })
                    }
                })
            }
        })
    },
    unparam: function(e) {
        if ("" == e || e == undefined) return {};
        for (var t, i = e.split("&"), n = i.length, r = 0, a = {}; r < n; r++) a[(t = i[r].split("="))[0]] = t[1] ? decodeURIComponent(t[1]) : "";
        return a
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

    function commentReplace(e, t) {
        return t || ""
    }

    function isFunction(e) {
        return "[object Function]" === ostring.call(e)
    }

    function isArray(e) {
        return "[object Array]" === ostring.call(e)
    }

    function each(e, t) {
        var i;
        if (e)
            for (i = 0; i < e.length && (!e[i] || !t(e[i], i, e)); i += 1);
    }

    function eachReverse(e, t) {
        var i;
        if (e)
            for (i = e.length - 1; - 1 < i && (!e[i] || !t(e[i], i, e)); --i);
    }

    function hasProp(e, t) {
        return hasOwn.call(e, t)
    }

    function getOwn(e, t) {
        return hasProp(e, t) && e[t]
    }

    function eachProp(e, t) {
        for (var i in e)
            if (hasProp(e, i) && t(e[i], i)) break
    }

    function mixin(i, e, n, r) {
        e && eachProp(e, function(e, t) {
            !n && hasProp(i, t) || (!r || "object" != typeof e || !e || isArray(e) || isFunction(e) || e instanceof RegExp ? i[t] = e : (i[t] || (i[t] = {}), mixin(i[t], e, n, r)))
        })
    }

    function bind(e, t) {
        return function() {
            return t.apply(e, arguments)
        }
    }

    function scripts() {
        return document.getElementsByTagName("script")
    }

    function defaultOnError(e) {
        throw e
    }

    function getGlobal(e) {
        var t;
        return e && (t = global, each(e.split("."), function(e) {
            t = t[e]
        }), t)
    }

    function makeError(e, t, i, n) {
        t = new Error(t + "\nhttps://requirejs.org/docs/errors.html#" + e);
        return t.requireType = e, t.requireModules = n, i && (t.originalError = i), t
    }
    if (void 0 === define) {
        if (void 0 !== requirejs) {
            if (isFunction(requirejs)) return;
            cfg = requirejs, requirejs = void 0
        }
        void 0 === require || isFunction(require) || (cfg = require, require = void 0), req = requirejs = function(e, t, i, n) {
            var r, a = defContextName;
            return isArray(e) || "string" == typeof e || (r = e, isArray(t) ? (e = t, t = i, i = n) : e = []), r && r.context && (a = r.context), n = (n = getOwn(contexts, a)) || (contexts[a] = req.s.newContext(a)), r && n.configure(r), n.require(e, t, i)
        }, req.config = function(e) {
            return req(e)
        }, req.nextTick = void 0 !== setTimeout ? function(e) {
            setTimeout(e, 4)
        } : function(e) {
            e()
        }, require = require || req, req.version = version, req.jsExtRegExp = /^\/|:|\?|\.js$/, req.isBrowser = isBrowser, s = req.s = {
            contexts: contexts,
            newContext: newContext
        }, req({}), each(["toUrl", "undef", "defined", "specified"], function(t) {
            req[t] = function() {
                var e = contexts[defContextName];
                return e.require[t].apply(e, arguments)
            }
        }), isBrowser && (head = s.head = document.getElementsByTagName("head")[0], baseElement = document.getElementsByTagName("base")[0], baseElement) && (head = s.head = baseElement.parentNode), req.onError = defaultOnError, req.createNode = function(e, t, i) {
            var n = e.xhtml ? document.createElementNS("http://www.w3.org/1999/xhtml", "html:script") : document.createElement("script");
            return n.type = e.scriptType || "text/javascript", n.charset = "utf-8", n["async"] = !0, n
        }, req.load = function(e, t, i) {
            var n, r = e && e.config || {};
            if (isBrowser) return (n = req.createNode(r, t, i)).setAttribute("data-requirecontext", e.contextName), n.setAttribute("data-requiremodule", t), !n.attachEvent || n.attachEvent.toString && n.attachEvent.toString().indexOf("[native code") < 0 || isOpera ? (n.addEventListener("load", e.onScriptLoad, !1), n.addEventListener("error", e.onScriptError, !1)) : (useInteractive = !0, n.attachEvent("onreadystatechange", e.onScriptLoad)), n.src = i, r.onNodeCreated && r.onNodeCreated(n, r, t, i), currentlyAddingScript = n, baseElement ? head.insertBefore(n, baseElement) : head.appendChild(n), currentlyAddingScript = null, n;
            if (isWebWorker) try {
                setTimeout(function() {}, 0), importScripts(i), e.completeLoad(t)
            } catch (n) {
                e.onError(makeError("importscripts", "importScripts failed for " + t + " at " + i, n, [t]))
            }
        }, isBrowser && !cfg.skipDataMain && eachReverse(scripts(), function(e) {
            if (head = head || e.parentNode, dataMain = e.getAttribute("data-main")) return mainScript = dataMain, cfg.baseUrl || -1 !== mainScript.indexOf("!") || (mainScript = (src = mainScript.split("/")).pop(), subPath = src.length ? src.join("/") + "/" : "./", cfg.baseUrl = subPath), mainScript = mainScript.replace(jsSuffixRegExp, ""), req.jsExtRegExp.test(mainScript) && (mainScript = dataMain), cfg.deps = cfg.deps ? cfg.deps.concat(mainScript) : [mainScript], !0
        }), define = function(e, i, t) {
            var n, r;
            "string" != typeof e && (t = i, i = e, e = null), isArray(i) || (t = i, i = null), !i && isFunction(t) && (i = [], t.length) && (t.toString().replace(commentRegExp, commentReplace).replace(cjsRequireRegExp, function(e, t) {
                i.push(t)
            }), i = (1 === t.length ? ["require"] : ["require", "exports", "module"]).concat(i)), useInteractive && (n = currentlyAddingScript || getInteractiveScript()) && (e = e || n.getAttribute("data-requiremodule"), r = contexts[n.getAttribute("data-requirecontext")]), r ? (r.defQueue.push([e, i, t]), r.defQueueMap[e] = !0) : globalDefQueue.push([e, i, t])
        }, define.amd = {
            jQuery: !0
        }, req.exec = function(text) {
            return eval(text)
        }, req(cfg)
    }

    function newContext(l) {
        var t, e, h, u, i, v = {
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
            r = {},
            m = {},
            g = 1,
            y = 1;

        function b(e, t, i) {
            var n, r, a, s, o, l, u, d, c, h = t && t.split("/"),
                f = v.map,
                p = f && f["*"];
            if (e) {
                t = (e = e.split("/")).length - 1, v.nodeIdCompat && jsSuffixRegExp.test(e[t]) && (e[t] = e[t].replace(jsSuffixRegExp, ""));
                for (var m = e = "." === e[0].charAt(0) && h ? h.slice(0, h.length - 1).concat(e) : e, g, y = 0; y < m.length; y++)
                    if ("." === (g = m[y])) m.splice(y, 1), --y;
                    else if (".." === g) {
                    if (0 === y || 1 === y && ".." === m[2] || ".." === m[y - 1]) continue;
                    0 < y && (m.splice(y - 1, 2), y -= 2)
                }
                e = e.join("/")
            }
            if (i && f && (h || p)) {
                e: for (a = (r = e.split("/")).length; 0 < a; --a) {
                    if (o = r.slice(0, a).join("/"), h)
                        for (s = h.length; 0 < s; --s)
                            if (n = (n = getOwn(f, h.slice(0, s).join("/"))) && getOwn(n, o)) {
                                l = n, u = a;
                                break e
                            }! d && p && getOwn(p, o) && (d = getOwn(p, o), c = a)
                }!l && d && (l = d, u = c),
                l && (r.splice(0, u, l), e = r.join("/"))
            }
            return getOwn(v.pkgs, e) || e
        }

        function x(t) {
            isBrowser && each(scripts(), function(e) {
                if (e.getAttribute("data-requiremodule") === t && e.getAttribute("data-requirecontext") === h.contextName) return e.parentNode.removeChild(e), !0
            })
        }

        function w(e) {
            var t = getOwn(v.paths, e);
            return t && isArray(t) && 1 < t.length && (t.shift(), h.require.undef(e), h.makeRequire(null, {
                skipMap: !0
            })([e]), 1)
        }

        function S(e) {
            var t, i = e ? e.indexOf("!") : -1;
            return -1 < i && (t = e.substring(0, i), e = e.substring(i + 1, e.length)), [t, e]
        }

        function C(e, t, i, n) {
            var r, a, s, o = null,
                l = t ? t.name : null,
                u = e,
                d = !0,
                c = "";
            return e || (d = !1, e = "_@r" + (g += 1)), o = (s = S(e))[0], e = s[1], o && (o = b(o, l, n), a = getOwn(p, o)), e && (o ? c = i ? e : a && a.normalize ? a.normalize(e, function(e) {
                return b(e, l, n)
            }) : -1 === e.indexOf("!") ? b(e, l, n) : e : (o = (s = S(c = b(e, l, n)))[0], c = s[1], i = !0, r = h.nameToUrl(c))), {
                prefix: o,
                name: c,
                parentMap: t,
                unnormalized: !!(e = !o || a || i ? "" : "_unnormalized" + (y += 1)),
                url: r,
                originalName: u,
                isDefine: d,
                id: (o ? o + "!" + c : c) + e
            }
        }

        function R(e) {
            var t = e.id;
            return getOwn(d, t) || (d[t] = new h.Module(e))
        }

        function k(e, t, i) {
            var n = e.id,
                r = getOwn(d, n);
            !hasProp(p, n) || r && !r.defineEmitComplete ? (r = R(e)).error && "error" === t ? i(r.error) : r.on(t, i) : "defined" === t && i(p[n])
        }

        function T(t, e) {
            var i = t.requireModules,
                n = !1;
            e ? e(t) : (each(i, function(e) {
                e = getOwn(d, e);
                e && (e.error = t, e.events.error) && (n = !0, e.emit("error", t))
            }), n || req.onError(t))
        }

        function M() {
            globalDefQueue.length && (each(globalDefQueue, function(e) {
                var t = e[0];
                "string" == typeof t && (h.defQueueMap[t] = !0), f.push(e)
            }), globalDefQueue = [])
        }

        function E(e) {
            delete d[e], delete c[e]
        }

        function G() {
            var n, e = 1e3 * v.waitSeconds,
                s = e && h.startTime + e < (new Date).getTime(),
                r = [],
                a = [],
                o = !1,
                l = !0;
            if (!t) {
                if (t = !0, eachProp(c, function(e) {
                        var t = e.map,
                            i = t.id;
                        if (e.enabled && (t.isDefine || a.push(e), !e.error))
                            if (!e.inited && s) w(i) ? o = n = !0 : (r.push(i), x(i));
                            else if (!e.inited && e.fetched && t.isDefine && (o = !0, !t.prefix)) return l = !1
                    }), s && r.length) return (e = makeError("timeout", "Load timeout for modules: " + r, null, r)).contextName = h.contextName, T(e);
                l && each(a, function(e) {
                    ! function s(n, r, a) {
                        var e = n.map.id;
                        n.error ? n.emit("error", n.error) : (r[e] = !0, each(n.depMaps, function(e, t) {
                            var e = e.id,
                                i = getOwn(d, e);
                            !i || n.depMatched[t] || a[e] || (getOwn(r, e) ? (n.defineDep(t, p[e]), n.check()) : s(i, r, a))
                        }), a[e] = !0)
                    }(e, {}, {})
                }), s && !n || !o || !isBrowser && !isWebWorker || (i = i || setTimeout(function() {
                    i = 0, G()
                }, 50)), t = !1
            }
        }

        function s(e) {
            hasProp(p, e[0]) || R(C(e[0], null, !0)).init(e[1], e[2])
        }

        function a(e, t, i, n) {
            e.detachEvent && !isOpera ? n && e.detachEvent(n, t) : e.removeEventListener(i, t, !1)
        }

        function o(e) {
            e = e.currentTarget || e.srcElement;
            return a(e, h.onScriptLoad, "load", "onreadystatechange"), a(e, h.onScriptError, "error"), {
                node: e,
                id: e && e.getAttribute("data-requiremodule")
            }
        }

        function A() {
            var e;
            for (M(); f.length;) {
                if (null === (e = f.shift())[0]) return T(makeError("mismatch", "Mismatched anonymous define() module: " + e[e.length - 1]));
                s(e)
            }
            h.defQueueMap = {}
        }
        return u = {
            require: function(e) {
                return e.require || (e.require = h.makeRequire(e.map))
            },
            exports: function(e) {
                if (e.usingExports = !0, e.map.isDefine) return e.exports ? p[e.map.id] = e.exports : e.exports = p[e.map.id] = {}
            },
            module: function(e) {
                return e.module || (e.module = {
                    id: e.map.id,
                    uri: e.map.url,
                    config: function() {
                        return getOwn(v.config, e.map.id) || {}
                    },
                    exports: e.exports || (e.exports = {})
                })
            }
        }, (e = function(e) {
            this.events = getOwn(n, e.id) || {}, this.map = e, this.shim = getOwn(v.shim, e.id), this.depExports = [], this.depMaps = [], this.depMatched = [], this.pluginMaps = {}, this.depCount = 0
        }).prototype = {
            init: function(e, t, i, n) {
                n = n || {}, this.inited || (this.factory = t, i ? this.on("error", i) : this.events.error && (i = bind(this, function(e) {
                    this.emit("error", e)
                })), this.depMaps = e && e.slice(0), this.errback = i, this.inited = !0, this.ignore = n.ignore, n.enabled || this.enabled ? this.enable() : this.check())
            },
            defineDep: function(e, t) {
                this.depMatched[e] || (this.depMatched[e] = !0, --this.depCount, this.depExports[e] = t)
            },
            fetch: function() {
                if (!this.fetched) {
                    this.fetched = !0, h.startTime = (new Date).getTime();
                    var e = this.map;
                    if (!this.shim) return e.prefix ? this.callPlugin() : this.load();
                    h.makeRequire(this.map, {
                        enableBuildCallback: !0
                    })(this.shim.deps || [], bind(this, function() {
                        return e.prefix ? this.callPlugin() : this.load()
                    }))
                }
            },
            load: function() {
                var e = this.map.url;
                r[e] || (r[e] = !0, h.load(this.map.id, e))
            },
            check: function() {
                if (this.enabled && !this.enabling) {
                    var e, t, i, n = this.map.id,
                        r = this.depExports,
                        a = this.exports,
                        s = this.factory;
                    if (this.inited) {
                        if (this.error) this.emit("error", this.error);
                        else if (!this.defining) {
                            if (this.defining = !0, this.depCount < 1 && !this.defined) {
                                if (isFunction(s)) {
                                    if (this.events.error && this.map.isDefine || req.onError !== defaultOnError) try {
                                        a = h.execCb(n, s, r, a)
                                    } catch (t) {
                                        e = t
                                    } else a = h.execCb(n, s, r, a);
                                    if (this.map.isDefine && void 0 === a && ((t = this.module) ? a = t.exports : this.usingExports && (a = this.exports)), e) return e.requireMap = this.map, e.requireModules = this.map.isDefine ? [this.map.id] : null, e.requireType = this.map.isDefine ? "define" : "require", T(this.error = e)
                                } else a = s;
                                this.exports = a, this.map.isDefine && !this.ignore && (p[n] = a, req.onResourceLoad) && (i = [], each(this.depMaps, function(e) {
                                    i.push(e.normalizedMap || e)
                                }), req.onResourceLoad(h, this.map, i)), E(n), this.defined = !0
                            }
                            this.defining = !1, this.defined && !this.defineEmitted && (this.defineEmitted = !0, this.emit("defined", this.exports), this.defineEmitComplete = !0)
                        }
                    } else hasProp(h.defQueueMap, n) || this.fetch()
                }
            },
            callPlugin: function() {
                var o = this.map,
                    l = o.id,
                    e = C(o.prefix);
                this.depMaps.push(e), k(e, "defined", bind(this, function(e) {
                    var a, t, i = getOwn(m, this.map.id),
                        n = this.map.name,
                        r = this.map.parentMap ? this.map.parentMap.name : null,
                        s = h.makeRequire(o.parentMap, {
                            enableBuildCallback: !0
                        });
                    return this.map.unnormalized ? (e.normalize && (n = e.normalize(n, function(e) {
                        return b(e, r, !0)
                    }) || ""), k(t = C(o.prefix + "!" + n, this.map.parentMap, !0), "defined", bind(this, function(e) {
                        this.map.normalizedMap = t, this.init([], function() {
                            return e
                        }, null, {
                            enabled: !0,
                            ignore: !0
                        })
                    })), void((n = getOwn(d, t.id)) && (this.depMaps.push(t), this.events.error && n.on("error", bind(this, function(e) {
                        this.emit("error", e)
                    })), n.enable()))) : i ? (this.map.url = h.nameToUrl(i), void this.load()) : ((a = bind(this, function(e) {
                        this.init([], function() {
                            return e
                        }, null, {
                            enabled: !0
                        })
                    })).error = bind(this, function(e) {
                        this.inited = !0, (this.error = e).requireModules = [l], eachProp(d, function(e) {
                            0 === e.map.id.indexOf(l + "_unnormalized") && E(e.map.id)
                        }), T(e)
                    }), a.fromText = bind(this, function(e, t) {
                        var i = o.name,
                            n = C(i),
                            r = useInteractive;
                        t && (e = t), r && (useInteractive = !1), R(n), hasProp(v.config, l) && (v.config[i] = v.config[l]);
                        try {
                            req.exec(e)
                        } catch (e) {
                            return T(makeError("fromtexteval", "fromText eval for " + l + " failed: " + e, e, [l]))
                        }
                        r && (useInteractive = !0), this.depMaps.push(n), h.completeLoad(i), s([i], a)
                    }), void e.load(o.name, s, a, v))
                })), h.enable(e, this), this.pluginMaps[e.id] = e
            },
            enable: function() {
                (c[this.map.id] = this).enabled = !0, this.enabling = !0, each(this.depMaps, bind(this, function(e, t) {
                    var i, n;
                    if ("string" == typeof e) {
                        if (e = C(e, this.map.isDefine ? this.map : this.map.parentMap, !1, !this.skipMap), this.depMaps[t] = e, n = getOwn(u, e.id)) return void(this.depExports[t] = n(this));
                        this.depCount += 1, k(e, "defined", bind(this, function(e) {
                            this.undefed || (this.defineDep(t, e), this.check())
                        })), this.errback ? k(e, "error", bind(this, this.errback)) : this.events.error && k(e, "error", bind(this, function(e) {
                            this.emit("error", e)
                        }))
                    }
                    n = e.id, i = d[n], hasProp(u, n) || !i || i.enabled || h.enable(e, this)
                })), eachProp(this.pluginMaps, bind(this, function(e) {
                    var t = getOwn(d, e.id);
                    t && !t.enabled && h.enable(e, this)
                })), this.enabling = !1, this.check()
            },
            on: function(e, t) {
                (this.events[e] || (this.events[e] = [])).push(t)
            },
            emit: function(e, t) {
                each(this.events[e], function(e) {
                    e(t)
                }), "error" === e && delete this.events[e]
            }
        }, (h = {
            config: v,
            contextName: l,
            registry: d,
            defined: p,
            urlFetched: r,
            defQueue: f,
            defQueueMap: {},
            Module: e,
            makeModuleMap: C,
            nextTick: req.nextTick,
            onError: T,
            configure: function(e) {
                e.baseUrl && "/" !== e.baseUrl.charAt(e.baseUrl.length - 1) && (e.baseUrl += "/"), "string" == typeof e.urlArgs && (i = e.urlArgs, e.urlArgs = function(e, t) {
                    return (-1 === t.indexOf("?") ? "?" : "&") + i
                });
                var i, n = v.shim,
                    r = {
                        paths: !0,
                        bundles: !0,
                        config: !0,
                        map: !0
                    };
                eachProp(e, function(e, t) {
                    r[t] ? (v[t] || (v[t] = {}), mixin(v[t], e, !0, !0)) : v[t] = e
                }), e.bundles && eachProp(e.bundles, function(e, t) {
                    each(e, function(e) {
                        e !== t && (m[e] = t)
                    })
                }), e.shim && (eachProp(e.shim, function(e, t) {
                    !(e = isArray(e) ? {
                        deps: e
                    } : e).exports && !e.init || e.exportsFn || (e.exportsFn = h.makeShimExports(e)), n[t] = e
                }), v.shim = n), e.packages && each(e.packages, function(e) {
                    var t = (e = "string" == typeof e ? {
                        name: e
                    } : e).name;
                    e.location && (v.paths[t] = e.location), v.pkgs[t] = e.name + "/" + (e.main || "main").replace(currDirRegExp, "").replace(jsSuffixRegExp, "")
                }), eachProp(d, function(e, t) {
                    e.inited || e.map.unnormalized || (e.map = C(t, null, !0))
                }), (e.deps || e.callback) && h.require(e.deps || [], e.callback)
            },
            makeShimExports: function(t) {
                return function() {
                    var e;
                    return (e = t.init ? t.init.apply(global, arguments) : e) || t.exports && getGlobal(t.exports)
                }
            },
            makeRequire: function(a, s) {
                function o(e, t, i) {
                    var n, r;
                    return s.enableBuildCallback && t && isFunction(t) && (t.__requireJsBuild = !0), "string" == typeof e ? isFunction(t) ? T(makeError("requireargs", "Invalid require call"), i) : a && hasProp(u, e) ? u[e](d[a.id]) : req.get ? req.get(h, e, a, o) : (n = C(e, a, !1, !0).id, hasProp(p, n) ? p[n] : T(makeError("notloaded", 'Module name "' + n + '" has not been loaded yet for context: ' + l + (a ? "" : ". Use require([])")))) : (A(), h.nextTick(function() {
                        A(), (r = R(C(null, a))).skipMap = s.skipMap, r.init(e, t, i, {
                            enabled: !0
                        }), G()
                    }), o)
                }
                return s = s || {}, mixin(o, {
                    isBrowser: isBrowser,
                    toUrl: function(e) {
                        var t, i = e.lastIndexOf("."),
                            n = e.split("/")[0];
                        return -1 !== i && ("." !== n && ".." !== n || 1 < i) && (t = e.substring(i, e.length), e = e.substring(0, i)), h.nameToUrl(b(e, a && a.id, !0), t, !0)
                    },
                    defined: function(e) {
                        return hasProp(p, C(e, a, !1, !0).id)
                    },
                    specified: function(e) {
                        return e = C(e, a, !1, !0).id, hasProp(p, e) || hasProp(d, e)
                    }
                }), a || (o.undef = function(i) {
                    M();
                    var e = C(i, a, !0),
                        t = getOwn(d, i);
                    t.undefed = !0, x(i), delete p[i], delete r[e.url], delete n[i], eachReverse(f, function(e, t) {
                        e[0] === i && f.splice(t, 1)
                    }), delete h.defQueueMap[i], t && (t.events.defined && (n[i] = t.events), E(i))
                }), o
            },
            enable: function(e) {
                getOwn(d, e.id) && R(e).enable()
            },
            completeLoad: function(e) {
                var t, i, n, r = getOwn(v.shim, e) || {},
                    a = r.exports;
                for (M(); f.length;) {
                    if (null === (i = f.shift())[0]) {
                        if (i[0] = e, t) break;
                        t = !0
                    } else i[0] === e && (t = !0);
                    s(i)
                }
                if (h.defQueueMap = {}, n = getOwn(d, e), !t && !hasProp(p, e) && n && !n.inited) {
                    if (!(!v.enforceDefine || a && getGlobal(a))) return w(e) ? void 0 : T(makeError("nodefine", "No define call for " + e, null, [e]));
                    s([e, r.deps || [], r.exportsFn])
                }
                G()
            },
            nameToUrl: function(e, t, i) {
                var n, r, a, s, o, l = getOwn(v.pkgs, e);
                if (l = getOwn(m, e = l ? l : e)) return h.nameToUrl(l, t, i);
                if (req.jsExtRegExp.test(e)) s = e + (t || "");
                else {
                    for (n = v.paths, a = (r = e.split("/")).length; 0 < a; --a)
                        if (o = getOwn(n, r.slice(0, a).join("/"))) {
                            isArray(o) && (o = o[0]), r.splice(0, a, o);
                            break
                        } s = r.join("/"), s = ("/" === (s += t || (/^data\:|^blob\:|\?/.test(s) || i ? "" : ".js")).charAt(0) || s.match(/^[\w\+\.\-]+:/) ? "" : v.baseUrl) + s
                }
                return v.urlArgs && !/^blob\:/.test(s) ? s + v.urlArgs(e, s) : s
            },
            load: function(e, t) {
                req.load(h, e, t)
            },
            execCb: function(e, t, i, n) {
                return t.apply(n, i)
            },
            onScriptLoad: function(e) {
                "load" !== e.type && !readyRegExp.test((e.currentTarget || e.srcElement).readyState) || (interactiveScript = null, e = o(e), h.completeLoad(e.id))
            },
            onScriptError: function(e) {
                var i, n = o(e);
                if (!w(n.id)) return i = [], eachProp(d, function(e, t) {
                    0 !== t.indexOf("_@r") && each(e.depMaps, function(e) {
                        if (e.id === n.id) return i.push(t), !0
                    })
                }), T(makeError("scripterror", 'Script error for "' + n.id + (i.length ? '", needed by: ' + i.join(", ") : '"'), e, [n.id]))
            }
        }).require = h.makeRequire(), h
    }

    function getInteractiveScript() {
        return interactiveScript && "interactive" === interactiveScript.readyState || eachReverse(scripts(), function(e) {
            if ("interactive" === e.readyState) return interactiveScript = e
        }), interactiveScript
    }
}(this, "undefined" == typeof setTimeout ? void 0 : setTimeout), define("jquery", [], function() {
    return jQuery
}), requirejs.config({
    baseUrl: "/Scripts",
    waitSeconds: 0,
    paths: {
        rcss: "App/Libs/require.css",
        "jquery-ui": "App/Plugins/DatePicker/jquery.ui.min",
        "jquery-timepicker": "App/Plugins/DatePicker/jquery-ui-timepicker.min",
        "jquery-autocomplete": "App/Plugins/Autocomplete/jquery.autocomplete.min",
        "jquery-calendar": "App/Plugins/Calendar/jquery.calendar",
        sortable: "App/Plugins/Sortable/sortable.min"
    },
    map: {
        "*": {
            css: "rcss"
        }
    },
    shim: {
        "jquery-ui": ["css!App/Plugins/DatePicker/jquery-ui.min.css"],
        "jquery-timepicker": ["css!App/Plugins/DatePicker/jquery-ui-timepicker.min.css"],
        "jquery-autocomplete": ["css!App/Plugins/Autocomplete/jquery.autocomplete.css"],
        "jquery-calendar": ["css!App/Plugins/Calendar/jquery.calendar.css"]
    }
});