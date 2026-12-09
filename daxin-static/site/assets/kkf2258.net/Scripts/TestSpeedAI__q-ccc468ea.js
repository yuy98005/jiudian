function setCookie(name, value) {
    var Days = 30;
    var exp = new Date();
    exp.setTime(exp.getTime() + 60 * 60 * 1000);
    document.cookie = name + "=" + escape(value) + ";expires=" + exp.toGMTString() + ";path=/";
}

function getCookie(name) {
    var arr, reg = new RegExp("(^| )" + name + "=([^;]*)(;|$)");
    if (arr = document.cookie.match(reg)) {
        return unescape(arr[2]);
    } else {
        return null;
    }
}

function NetSpeed() {
    var _this = this;
    this.type = null;
    this.urls = [];
    this.timeout = 4000;
    this.is_mobile = 0;
    this.protocol = location.protocol;
    this.net_test_status = {};
    this.tpl_line = $("#tpl_line").html();
    this.tpl_line_template = $("#tpl_line_template").html();
    this.bd = $("#bd").on("click", ".fn-line-type", function () {
        if (this.name == 0) {
            _this.type = this.name;
            if (isMobile) {
                _this.bd.html($("#tpl_device").html());
            } else {
                _this.render(urls[this.name]);
            }
        } else {
            _this.type = this.name;
            _this.render(urls[this.name]);
        }
    }).on("click", ".fn-device-type", function () {
        _this.type = 0;
        _this.is_mobile = this.name == "3" ? 1 : 0;
        _this.render(urls[0]);
    });

    this.dict = {
        0: "会员",
        1: "代理",
        2: "后台",
        3: "会员手机端",
        4: "总控"
    };
    this.refer = ["https://www.baidu.com", "https://www.hinet.net"];
}

NetSpeed.prototype = {
    bind: function (data) {
        if (data[0] && (data[1] || data[3])) {
            if (data[1]) {
                this.bd.html($("#tpl_select").html());
                if (data[2]) {
                    $('.btn-select.third').removeClass("hide");
                }
            } else {
                if (isMobile) {
                    this.bd.html($("#tpl_device").html());
                } else {
                    this.type = 0;
                    this.render(data[0]);
                }
            }
        } else {
            for (var p in data) {
                this.type = p;
                this.render(data[p]);
            }
        }
    },
    render: function (urls) {
        var _this = this;
        var urls_domain_arr = urls.length > 0 ? urls[0].split(".") : [];
        var url_domain = urls_domain_arr.length > 0 ? urls_domain_arr[1] + "." + urls_domain_arr[2] : "";
        _this.urls = [];

        var str_html = this.tpl_line;

        if (_this.type == 2) {
            //str_html += '\
            //    <div style="padding-left:5px;padding-right:5px;">\
            //    <table style="text-align:center;width:100%;margin-top:8px;margin-bottom:18px;">\
            //        <tr>\
            //            <td width="33%"><a href="https://cy198.net/#/" target = "_blank" class="inlineblock"> <img src="/Images/Hotel/back/kai-jiang.png" /></a ></td>\
            //            <td width="25%"></td>\
            //            <td width="42%"></td>\
            //        </tr>\
            //    </table >\
            //        </div>';

        }

        //append URLS
        var url_bd = '';

        $.each(urls, function (i, item) {
            _this.urls.push(_this.protocol + "//" + item + "/NetTest2/Test");

            var line_template = _this.tpl_line_template;
            line_template = line_template.replace("{{port}}", _this.dict[_this.type]);
            line_template = line_template.replace("{{url_href}}", _this.protocol + '//' + item + (_this.is_mobile ? '/H5' : '') + '/Member/Login?Token=' + token + '&device=' + _this.is_mobile);
            line_template = line_template.replace("{{url}}", _this.protocol + '//' + item);
            url_bd += line_template;
        });
        str_html = str_html.replace("{{url_bd}}", url_bd)

        //append refer URLS
        var url_refer_bd = '';
        $.each(this.refer, function (i, item) {
            _this.urls.push(item + "/" + $.now() + ".jpg");

            var line_template = _this.tpl_line_template;
            line_template = line_template.replace("{{port}}", "");
            line_template = line_template.replace("{{url_href}}", item);
            line_template = line_template.replace("{{url}}", item);
            url_refer_bd += line_template;
        });
        str_html = str_html.replace("{{url_refer_bd}}", url_refer_bd)

        //replace url_domain
        str_html = str_html.replace("{{url_domain}}", url_domain)

        this.bd.html(str_html);

        this.begin();
    },
    begin: function () {
        var _this = this;
        this.lines = $(".line", this.bd);
        this.runtime = $(".run-time", this.bd);
        this.storage = [];
        $.each(this.urls, function (i, item) {
            _this.test(item, i);
        });
    },
    test: function (url, index) {
        var _this = this;
        var start = $.now();
        window["NetTestCallback" + index] = function () {
            _this.net_test_status["line" + index] = true;
        };
        if (url.indexOf("NetTest") != -1) {
            $.ajax({
                url: url,
                timeout: this.timeout,
                dataType: "jsonp",
                jsonp: "jsonp",
                jsonpCallback: "NetTestCallback" + index,
                complete: function (xhr, status) {
                    var end = $.now();
                    var speed_time = _this.net_test_status["line" + index] == true ? end - start : 9999;
                    _this.runtime.eq(index).html(speed_time > 4000 ? "<span class='red'>超时</span>" : speed_time + "ms");
                    _this.storage.push({
                        index: index,
                        time: speed_time
                    });

                    _this.testEnd();
                }
            })
        } else {

            var image = new Image();
            image.src = url;
            image.onerror = function () {
                clearTimeout(image.timer);
                var end = $.now();
                _this.runtime.eq(index).html(end - start + "ms");
                _this.storage.push({
                    index: index,
                    time: end - start
                });
                _this.testEnd();
            }
            image.timer = setTimeout(function () {
                _this.runtime.eq(index).html("<span class='red'>超时</span>");
                _this.storage.push({
                    index: index,
                    time: _this.timeout
                });
                image.onerror = null;
                _this.testEnd();
            }, this.timeout);
        }
    },
    testEnd: function () {
        if (this.storage.length == this.urls.length) {
            if (!getCookie("dns_expire")) {
                setCookie("dns_expire", "1");
                this.begin();
            } else {
                var len = this.storage.length - 2;
                this.storage = $.grep(this.storage, function (item) { if (item.index < len) { return item } });

                this.storage.sort(function (a, b) {
                    return a.time - b.time;
                });
                $(this.runtime.eq(this.storage[0].index)).parent().children(".faster").removeClass("hide");
            }
        }
    }
};
$(function () {
    var netspeed = new NetSpeed();
    netspeed.bind(urls);
});
