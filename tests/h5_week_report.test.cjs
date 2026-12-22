const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

const families = [[2001, 2002, 2003], [2102, 2103], [2202, 2203], [2300, 2301]];
for (const [index, games] of families.entries()) {
  const source = readFileSync(join(__dirname, '../daxin-member/webroot/_h5_assets',
    `type${index + 1}/Scripts/bundle.js`), 'utf8');
  // Read the actual Vue component, including its default week and query method.
  const drill = source.indexOf('goto_WeekStatDate:function');
  const start = source.lastIndexOf('={data:function', drill) + 1;
  const end = source.indexOf('}},', source.indexOf('mounted:function', drill)) + 2;
  assert.ok(start > 0 && start < drill && end > drill);
  const component = new vm.Script(`(${source.slice(start, end)})`);
  function fixture(layout, state) {
    const history = {state, replaceState(next) { this.state = next; }};
    const requests = [];
    const routes = [];
    const options = component.runInNewContext({
      LAYOUT: layout, history,
      Global: {ENABLE_GAMES: games.map(GameId => ({GameId}))},
      [index === 2 ? 'u' : 'd']: {get: request => requests.push(request)}
    });
    function mount() {
      const page = {...options.data(), ...options.methods, $router: {push: r => routes.push(r)}};
      options.mounted.call(page);
      return page;
    }
    return {mount, history, requests, routes};
  }
  for (const game of [0, ...games]) {
    for (const week of [0, 1]) {
      test(`type${index + 1} B ${game} week ${week}`, () => {
        const f = fixture('Layout_2', {key: 'parent'});
        const page = f.mount();
        assert.equal(page.type, 1);
        page.type = week;
        page.game_dropdown.default_game = game;
        page.goto_WeekStatDate('2026-12-07');
        assert.equal(f.routes[0].query.gameid, game);
        assert.equal(f.history.state.key, 'parent');
        const back = f.mount();
        assert.equal(back.type, week);
        assert.equal(back.game_dropdown.default_game, game);
        assert.equal(f.requests.length, 2);
        assert.equal(f.requests[1].url, '/App/GetHistory');
        assert.equal(f.requests[1].data.gameid, game);
      });
    }
  }
  test(`type${index + 1} A ignores B; disabled games reset`, () => {
    const state = {weekStatFilter: {game: games[0], week: 0}};
    const a = fixture('Layout_1', state);
    const page = a.mount();
    assert.equal(page.type, 1);
    assert.equal(a.requests[0].data.gameid, 0);
    page.goto_WeekStatDate('2026-12-07');
    assert.equal(a.history.state, state);
    const b = fixture('Layout_2', {weekStatFilter: {game: 9999, week: 0}});
    assert.equal(b.mount().type, 1);
    assert.equal(b.requests[0].data.gameid, 0);
  });
}
