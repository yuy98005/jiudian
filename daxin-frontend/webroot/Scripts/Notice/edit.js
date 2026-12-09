define([], function () {

    function NoticeEdit(d) {
        this.d = $(d);
        this.json = d.json;
    }

    NoticeEdit.prototype.init = function () {
        var _this = this;
        this.form = $("form", this.d);
        this.form.validate({
            submitHandler: function (form) {
                _this.do_save(form);
            }
        });

        this.all_members_checkbox = $("#all_members :checkbox");
        this.d.on("click", ".check-all", function () {
            _this.all_members_checkbox.prop("checked", this.checked);
        });
        this.d.on("click", "#all_members :checkbox", function () {
            var checked_length = $("#all_members :checkbox:checked").length;
            $(".check-all").prop("checked", _this.all_members_checkbox.length == checked_length);
        });

        this.all_companys_checkbox = $("#all_companys :checkbox");
        this.d.on("click", ".check-all-company", function () {
            _this.all_companys_checkbox.prop("checked", this.checked);
        });
        this.d.on("click", "#all_companys :checkbox", function () {
            var checked_length = $("#all_companys :checkbox:checked").length;
            $(".check-all-company").prop("checked", _this.all_companys_checkbox.length == checked_length);
        });


    };

    NoticeEdit.prototype.do_save = function (form) {
        var _this = this;
        var data = $.unparam($(form).serialize());
        data.NoticeContent = form.NoticeContent.value;
        data.CompanyIds = $.map($(".company-item:checked"), function (item) { return item.value * 1 }).join(",");
        var action = data.NoticeId ? "/Notice/UpdateNoticeData" : "/Notice/CreateNoticeData";

        function _save(safe_password) {
            G.post({
                url: action,
                data: { data: JSON.stringify(data), InfoS: safe_password }, fn: _save,
                success: function (x) {
                    if (x.Status == 7) {
                        Global.UseSafePassword = true;
                        G.util.usesafepassword(_save);
                    } else {
                        $.alert("保存成功", function (index) {
                            $.close(index);
                            $.close(_this.INDEX);
                            doc.triggerHandler("refresh");
                        });
                    }

                }
            });
        }
        if (Global.UseSafePassword) {
            G.util.usesafepassword(_save);
        } else {
            _save();
        }
    };

    return NoticeEdit;

});
