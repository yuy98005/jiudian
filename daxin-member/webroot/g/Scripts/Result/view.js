define([], function () {

	function ResultView(d) {
		this.d = $(d);
	}

	ResultView.prototype.init = function () {
		var _this = this;
		_this.get_data();
		setInterval(function () {
			_this.get_data();
		}, 5000);
	};

	ResultView.prototype.get_data = function () {
		loadModule({
			html: $("#tpl_list").html(),
			json: "/App/GetLatestDrawResult",
			param: { Ajax: 1 },
			bd: $("#tbody")
		});
	};

	return ResultView;
});