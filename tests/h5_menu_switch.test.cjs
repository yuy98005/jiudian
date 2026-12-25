const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

const webroot = join(__dirname, '../daxin-member/webroot');
const scripts = join(webroot, '_h5_assets/common/Scripts');
const shell = readFileSync(join(scripts, 'bundle.js'), 'utf8');
const entry = new vm.Script(readFileSync(join(scripts, 'game-entry.js'), 'utf8'));
const template = readFileSync(join(webroot, '_pages/h5/index.html'), 'utf8');

// Load the production root Vue options without booting Webpack or a browser.
const root = shell.match(/\.instance=new [\w$.]+\((\{el:"#app",.*\})\)\}\]\);\s*$/s);
assert.ok(root, 'H5 root Vue options');
const rootOptions = new vm.Script(`(${root[1]})`);

const games = [
  [2001, 1], [2002, 1], [2003, 1], [2102, 2], [2103, 2],
  [2202, 3], [2203, 3], [2300, 4], [2301, 4],
].map(([GameId, GameType]) => ({GameId, GameType, BalanceGroup: 1}));

// Evaluate only the menu bindings affected by game state against live JS state.
const menuLabels = ['玩法投注', '两面长龙', '快选投注日志', '快选配置', '方式投'];
const menuConditions = menuLabels.map(label => {
  const row = [...template.matchAll(/<li\b([^>]*)><i[^>]*><\/i>([^<]+)<\/li>/g)]
    .find(([, , text]) => text === label);
  assert.ok(row, `menu item ${label}`);
  const condition = row[1].match(/\bv-(?:show|if)="([^"]+)"/);
  return new vm.Script(condition ? condition[1].replaceAll('&amp;', '&') : 'true');
});

function mount(firstGame, layout) {
  const timers = new Map();
  const listeners = new Map();
  const classes = new Set([layout]);
  const frame = {contentWindow: {Global: {}, SID: ''}};
  const location = new URL(`https://h5.invalid/?GameId=${firstGame.GameId}`);
  let mixin;
  let timerId = 0;
  const context = vm.createContext({
    Global: {ENABLE_GAMES: games},
    LAYOUT: layout,
    SESSIONID: '',
    URL,
    location,
    Vue: {mixin(options) { mixin = options; }},
    m: {}, w: {}, b: [],
    x: layout === 'Layout_1',
    S: null,
    $: selector => {
      assert.equal(selector, '#ifr_main');
      return [frame];
    },
    document: {
      querySelector(selector) {
        assert.equal(selector, '#app');
        return {classList: {add: value => classes.add(value), remove: value => classes.delete(value)}};
      },
    },
    doc: {bind: (event, callback) => listeners.set(event, callback)},
    setTimeout(callback) {
      timers.set(++timerId, callback);
      return timerId;
    },
    clearTimeout: id => timers.delete(id),
  }, {codeGeneration: {strings: false, wasm: false}});

  entry.runInContext(context);
  assert.ok(mixin?.beforeCreate, 'H5 first-entry mixin');
  const options = rootOptions.runInContext(context);
  mixin.beforeCreate.call({$options: options});
  const app = Object.assign(options.data(), options.methods);
  options.mounted.call(app);

  function ready(game, phase) {
    const url = new URL(app.game_url, location);
    assert.equal(url.origin, location.origin, phase);
    assert.equal(url.pathname, '/Company/RedirectToGame/', phase);
    assert.equal(url.searchParams.get('GameId'), String(game.GameId), phase);
    assert.equal(url.hash, '#/bet', phase);
    assert.equal(timers.size, 1, phase);
    const [[id, callback]] = timers;
    timers.delete(id);
    callback();
    assert.equal(app.is_loading, true, phase);
    frame.contentWindow.Global.GameId = game.GameId;
    listeners.get('pageready')();
    assert.equal(app.is_loading, false, phase);
    assert.deepEqual([...classes], [layout], phase);
  }

  return {app, ready};
}

function assertMenu(app, game, layout, phase) {
  const supportsQuickFeatures = game.GameType !== 4;
  const expected = [];
  if (layout === 'Layout_1') {
    expected.push('玩法投注');
    if (supportsQuickFeatures) expected.push('两面长龙');
  }
  if (supportsQuickFeatures) expected.push('快选配置');
  expected.push('方式投');
  const visible = menuLabels.filter((_, index) => menuConditions[index].runInNewContext(app));
  assert.deepEqual(visible, expected, phase);
  assert.equal(app.game_id, game.GameId, phase);
  assert.equal(app.view_game, true, phase);
  assert.equal(app.doubledragons_show, supportsQuickFeatures, phase);
  assert.equal(app.quickselect_show, supportsQuickFeatures, phase);
  assert.equal(app.shortcut, supportsQuickFeatures, phase);
}

for (const target of games) {
  test(`H5 menu 4.4 / ${target.GameId} / first entry and switch back`, () => {
    // For both type-3 titles this is the explicit 3 → 4 → 3 regression.
    const other = games.find(game => game.GameId === (target.GameType === 4 ? 2202 : 2300));
    for (const layout of ['Layout_1', 'Layout_2']) {
      const {app, ready} = mount(target, layout);
      const check = (game, state) => {
        const phase = `${layout} ${state} ${game.GameId}`;
        ready(game, phase);
        assertMenu(app, game, layout, phase);
      };
      check(target, 'first entry');
      app.change_game(other);
      check(other, 'switch away');
      app.change_game(target);
      check(target, 'switch back');
    }
  });
}
