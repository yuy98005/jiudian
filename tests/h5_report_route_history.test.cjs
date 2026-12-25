const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const {test} = require('node:test');
const vm = require('node:vm');

const webroot = join(__dirname, '../daxin-member/webroot');
const libraries = join(webroot, 'Areas/H5/Scripts/Libs');
const Vue = require(join(libraries, 'vue.min.js'));
const VueRouter = require(join(libraries, 'vue-router.min.js'));
Vue.use(VueRouter);

const families = [[2001, 2002, 2003], [2102, 2103], [2202, 2203], [2300, 2301]];
const date = '2026-12-07';
const routeNames = new Set(['weekstat', 'WeekStatDate', 'WeekStatDetail', 'unsettle', 'settle']);
const optionNames = new Set(['WeekStat', 'WeekStatDate', 'WeekStatDetail', 'Settle']);

function readRoutes(source, context) {
  const options = {};
  const exports = /\},(\w+)=\(n\(\d+\),\w+\((\w+),\w+,\[\],!1,null,[^)]*\)\);\1\.options\.__file="Scripts\/Components\/(\w+)\.vue";var (\w+)=\1\.exports/g;
  for (const match of source.matchAll(exports)) {
    const [, , variable, name, exported] = match;
    if (!optionNames.has(name)) continue;
    const declaration = source.lastIndexOf(`${variable}={data:function`, match.index);
    assert.notEqual(declaration, -1, name);
    const start = declaration + variable.length + 1;
    options[exported] = vm.runInContext(`(${source.slice(start, match.index + 1)})`, context);
    options[exported].name = name;
  }
  const entries = [...source.matchAll(/\{path:"([^"]+)",name:"([^"]+)",component:(\w+)\}/g)]
    .filter(([, , name]) => routeNames.has(name));
  assert.equal(entries.length, routeNames.size);
  return entries.map(([, path, name, exported]) => {
    assert.ok(options[exported], `Missing component for ${name}`);
    return {path, name, component: options[exported]};
  });
}

function fixture(index, games) {
  const game = games.at(-1);
  const source = readFileSync(join(webroot, `_h5_assets/type${index + 1}/Scripts/bundle.js`), 'utf8');
  for (const gameId of games) {
    const shell = readFileSync(join(webroot, `_pages/h5/game${gameId}.html`), 'utf8');
    assert.match(shell, /<div class="main">\s*<router-view :key="\$route.fullPath"><\/router-view>\s*<\/div>/);
  }
  const entries = [];
  let cursor = -1;
  const history = {
    get state() { return entries[cursor]; },
    replaceState(next) { entries[cursor] = next; },
  };
  const requests = [];
  const api = {
    now: () => date,
    get(request) {
      requests.push({...request, data: {...request.data}});
    },
  };
  const context = vm.createContext({
    LAYOUT: 'Layout_2', history,
    Global: {GameId: game, ENABLE_GAMES: games.map(GameId => ({GameId}))},
    [index === 2 ? 'u' : 'd']: api,
  });
  const routes = readRoutes(source, context);
  const router = new VueRouter({mode: 'abstract', routes});
  const root = new Vue({router});
  let page;
  let pageKey;
  function mountRoute() {
    const route = router.currentRoute;
    if (route.fullPath === pageKey) return;
    page?.$destroy();
    pageKey = route.fullPath;
    const options = router.getMatchedComponents(route)[0];
    page = new Vue({...options, parent: root});
    options.mounted.call(page);
  }
  const push = router.push.bind(router);
  let navigation;
  router.push = location => (navigation = push(location).then(() => {
    entries.splice(++cursor, entries.length, {key: router.currentRoute.fullPath});
    mountRoute();
  }));
  return {
    router, routes, game, history, requests,
    get page() { return page; },
    get navigation() { return navigation; },
    go(delta) {
      assert.ok(entries[cursor + delta]);
      cursor += delta;
      router.go(delta);
      assert.equal(router.currentRoute.fullPath, history.state.key);
      mountRoute();
    },
    close() { page?.$destroy(); root.$destroy(); },
  };
}

function lastRequest(f, url, expected) {
  const request = f.requests.at(-1);
  assert.equal(request.url, url);
  assert.deepEqual(request.data, expected);
  return request;
}

for (const [index, games] of families.entries()) {
  test(`type${index + 1} B detail → date summary → original weekly filters`, async t => {
    const f = fixture(index, games);
    t.after(f.close);
    await f.router.push('/weekstat');
    f.page.type = 0;
    f.page.game_dropdown.default_game = f.game;
    f.page.goto_WeekStatDate(date);
    await f.navigation;
    assert.equal(f.router.currentRoute.name, 'WeekStatDate');
    const summaryQuery = {date, SettleStatus: '1', gameid: String(f.game)};
    lastRequest(f, '/Member/GetBetDateSummary', summaryQuery);
    assert.equal(f.history.state.weekStatFilter, undefined);

    const dataset = {date: `${date} 00:00:00`, settlestatus: '1', gameid: String(f.game)};
    f.page.goto_WeekStatDetail({currentTarget: {dataset}});
    await f.navigation;
    assert.equal(f.router.currentRoute.name, 'WeekStatDetail');
    lastRequest(f, '/Member/GetBetDateDetail', {
      date, SettleStatus: '1', GameId: String(f.game), WinLoseStatus: '', pageindex: 1,
    });
    assert.equal(f.history.state.weekStatFilter, undefined);

    f.go(-1);
    assert.equal(f.router.currentRoute.name, 'WeekStatDate');
    lastRequest(f, '/Member/GetBetDateSummary', summaryQuery);
    f.go(-1);
    assert.equal(f.router.currentRoute.name, 'weekstat');
    assert.equal(f.page.type, 0);
    assert.equal(f.page.game_dropdown.default_game, f.game);
    lastRequest(f, '/App/GetHistory', {gameid: f.game});
  });

  test(`type${index + 1} B shared settlement component keeps each route's own state`, async t => {
    const f = fixture(index, games);
    t.after(f.close);
    const [unsettle, settle] = ['unsettle', 'settle'].map(name => f.routes.find(route => route.name === name));
    assert.equal(unsettle.component, settle.component);
    assert.equal(unsettle.component.name, 'Settle');

    function checkEntry(status, label) {
      assert.equal(f.page.SettleStatus, status);
      assert.equal(f.page.data.DataList.length, 0);
      const request = lastRequest(f, '/Member/GetBetDateDetail', {
        SettleStatus: status, PageIndex: 1, GameId: f.game, date,
      });
      request.success({Data: {DataList: [
        {label, MemberProfitMoney: 9, MemberResultMoneyPossible: 3},
        {},
        {MemberProfitMoney: 9},
      ]}});
      assert.equal(f.page.data.DataList.length, 1);
      assert.equal(f.page.data.DataList[0].label, label);
      assert.equal(f.page.data.DataList[0].MemberProfitMoney, status === 0 ? 3 : 9);
      assert.equal(f.page.data.Total.MemberProfitMoney, status === 0 ? 0 : 9);
    }
    await f.router.push('/unsettle');
    checkEntry(0, 'synthetic-unsettled');
    assert.equal(f.requests.length, 1);
    await f.router.push('/settle');
    checkEntry(1, 'synthetic-settled');
    assert.equal(f.requests.length, 2);
    const settled = f.page;
    await assert.rejects(f.router.push('/settle'), error => error.name === 'NavigationDuplicated');
    assert.equal(f.requests.length, 2);
    assert.equal(f.page, settled);
    f.go(-1);
    checkEntry(0, 'synthetic-unsettled-return');
    f.go(1);
    checkEntry(1, 'synthetic-settled-forward');
    t.diagnostic(`component-level request statuses on entry, switch, back, forward: ${f.requests.map(r => r.data.SettleStatus).join(', ')}`);
  });
}
