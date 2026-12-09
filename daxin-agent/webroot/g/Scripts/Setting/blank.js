define([], function () {

    function Blank(d) {
        this.d = $(d);
    }

    Blank.prototype.init = function () {
        var _this = this;
        $('.aside .item').first().find('a').click();        
    };
   
    return Blank;
});