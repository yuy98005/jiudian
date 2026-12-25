// Run with node --test. All responses and DOM operations are local to this VM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const web = path.join(__dirname, '../daxin-frontend/webroot');
const read = file => fs.readFileSync(path.join(web, file), 'utf8');
const app = read('Scripts/app.js');
const bundle = read('Scripts/module.js');
const template = read('Htmls/OperatorGroup/list.html').match(
    /<script[^>]+id="tpl_list">([\s\S]+?)<\/script>/
)[1];
const view = (value = '') => ({value, events: {}});
const reject = {Status: 2, Data: '对不起，您没有操作权限。'};

function section(code, start, end) {
    const from = code.indexOf(start);
    const to = code.indexOf(end, from + start.length);
    assert.ok(from >= 0 && to > from, start);
    return code.slice(from, to);
}

function groupPage(keyword, index, size, records, groupId) {
    return {
        keyword,
        response: {Status: 1, Data: {
            PageIndex: index, PageSize: size, PageCount: Math.ceil(records / size),
            RecordCount: records, Data: Array.from(
                {length: Math.min(size, records - (index - 1) * size)},
                (_, i) => ({GroupId: groupId + i, GroupName: keyword + '-group-' + i})
            ),
        }},
    };
}

function pageHarness(variant, initial) {
    const requests = [];
    const alerts = [];
    const timers = [];
    const links = [];
    const pager = view();
    const cells = Object.fromEntries([
        '.pageindex', '.pagecount', '.recordcount', '.pagesize',
        '.input-index', '.btn-go', '.btn-first', '.btn-prev', '.btn-next', '.btn-last',
    ].map(selector => [selector, view()]));
    Object.defineProperty(pager, 'innerHTML', {
        set(html) {
            for (const [, selector, value] of html.matchAll(/<span class="([^"]+)">(\d+)<\/span>/g)) {
                cells['.' + selector].html = value;
            }
        },
    });
    const form = {pageindex: view('1'), pagesize: view(), keyword: view()};
    let submit;
    const tbody = {
        write(html) {
            this.html = html;
            links.splice(0, links.length, ...Array.from(
                html.matchAll(/href="(#!operator_group\.edit\?[^"]+)"/g),
                ([, href]) => ({
                    getAttribute: () => href,
                    setAttribute: (name, value) => { assert.equal(name, 'href'); href = value; },
                })
            ));
        },
    };

    class Selection extends Array {
        each(fn) { this.forEach((node, index) => fn.call(node, index, node)); return this; }
        on(event, selector, fn) {
            return this.each(function () { this.events[fn ? selector : event] = fn || selector; });
        }
        bind(event, fn) { return this.on(event, fn); }
        change(fn) { return this.on('change', fn); }
        val(value) {
            if (value === undefined) return this[0].value;
            return this.each(function () { this.value = String(value); });
        }
        html(value) {
            if (value === undefined) return this[0].html;
            return this.each(function () {
                if (this.write) this.write(value);
                else this.html = String(value);
            });
        }
        serialize() {
            return Object.entries(this[0]).map(([key, field]) =>
                key + '=' + encodeURIComponent(field.value)
            ).join('&');
        }
        validate(options) { if (this[0] === form) submit = options.submitHandler; return this; }
        find(selector) { return $(selector); }
        addClass() { return this; }
        removeClass() { return this; }
    }

    function $(selector, parent) {
        const nodes = {
            '#pager': pager, '#tbody': tbody, '#tpl_list': {html: template}, form,
            '#main': main, '#ifr_main': frame,
        };
        if (parent === pager) return Selection.of(cells[selector]);
        if (selector === 'a[href^="#!operator_group.edit"]') return Selection.of(...links);
        const node = typeof selector === 'string' ? nodes[selector] : selector;
        return new Selection(...(Array.isArray(node) ? node : node ? [node] : []));
    }
    const main = view(), frame = view(), document = view();
    $.fn = Selection.prototype;
    $.extend = Object.assign;
    $.now = () => timers.length;
    $.each = (array, fn) => array.forEach((value, index) => fn(index, value));
    $.ajaxSetup = () => {};
    $.ajax = request => { requests.push(request); };
    $.alert = message => { alerts.push(message); };

    const context = vm.createContext({
        $, jQuery: $, document, navigator: {userAgent: 'offline'}, SESSIONID: '',
        Global: {Privileges: {}},
        location: {href: 'http://fixture.invalid/'},
        setTimeout: fn => timers.push(fn),
        clearTimeout: () => {},
    });
    context.window = context;
    vm.runInContext(section(app, '!function(){var f=function(e,t)', ',!function(r,i){var e,n,a,t,s,o,l,u="hashchange"'), context);
    context.template.config('openTag', '{{');
    context.template.config('closeTag', '}}');
    const pagerStart = app.lastIndexOf('!function(e){', app.indexOf('(function(n){function i(e,t,i){this.d=e'));
    vm.runInContext(section(app.slice(pagerStart), '!function(e){', ',window.console||'), context);
    vm.runInContext(section(app, '!function(window,$){var win=', ',$(function(){G.hash=G.InitHash'), context);
    vm.runInContext(section(app, '$.extend($,{unparam:', ',$.extend(G,{subcompanyid:'), context);

    function load(name) {
        const moduleName = 'operatorgroup.' + name;
        context.define = (...args) => { context.exported = args.at(-1)(); };
        const code = variant === 'bundle'
            ? section(bundle, 'define("OperatorGroup/' + moduleName + '"', 'define("')
            : read('Scripts/OperatorGroup/' + moduleName + '.js');
        vm.runInContext(code, context, {filename: variant + '/' + moduleName});
        return context.exported;
    }

    const applied = initial.response.Data;
    const List = load('list');
    const node = {...view(), json: {
        ...initial.response, Param: {keyword: initial.keyword, pagesize: applied.PageSize},
    }};
    tbody.write(context.G.util.compile(template, {...node.json, ...context.Global}));
    new List(node).init();
    return {
        requests, alerts,
        pageSize() { return cells['.pagesize'].value; },
        updatePager(data) { $(pager).pagination({data}); },
        nextPage() { cells['.btn-next'].events.click(); },
        search(keyword) { form.keyword.value = keyword; submit(); },
        resize(keyword, size) {
            form.keyword.value = keyword;
            const control = cells['.pagesize'];
            control.value = String(size);
            control.events.change.call(control);
        },
        deliver(request, response) {
            request.success(structuredClone(response));
            while (timers.length) timers.shift()();
        },
        rows() {
            return Array.from(tbody.html.matchAll(/<tr>\s*<td[^>]*>\s*(\d+)\s*<\/td>\s*<td[^>]*>\s*(\d+)\s*<\/td>\s*<td>\s*([^\s<]+)\s*<\/td>/g),
                ([, ordinal, id, name]) => [Number(ordinal), Number(id), name]);
        },
        assertQueryMatches(page) {
            const {PageIndex, PageSize, PageCount, RecordCount, Data: [group]} = page.response.Data;
            const fields = Object.fromEntries(
                Object.entries(form).map(([key, field]) => [key, String(field.value)])
            );
            const pagination = ['.pageindex', '.pagecount', '.recordcount']
                .map(key => Number(cells[key].html)).concat(Number(cells['.pagesize'].value));
            const editRoute = context.G.util.formatHash(links[0].getAttribute('href'));
            assert.equal(Number(editRoute.param.groupid), group.GroupId);
            const Edit = load('edit');
            const detail = {...view(), json: {Data: {GroupId: group.GroupId}, Param: editRoute.param}};
            new Edit(detail).init();
            const permissions = requests.pop();
            assert.equal(permissions.url, '/Operator/GetPrivilegeList');
            assert.equal(permissions.type, 'post');
            let returned;
            context.G.hashFn = {operator_group: route => { returned = {...route.param}; }};
            detail.events['.fn-back']();
            const query = {keyword: page.keyword, pageindex: String(PageIndex), pagesize: String(PageSize)};
            assert.deepEqual({fields, pagination, returned}, {
                fields: query, pagination: [PageIndex, PageCount, RecordCount, PageSize], returned: query,
            }, 'search fields, pagination and detail return must match the rendered rows');
        },
    };
}

for (const variant of ['source', 'bundle']) {
    test(variant + ': a single successful query replaces the rendered rows', () => {
        const initial = groupPage('seed', 2, 30, 75, 701);
        const queried = groupPage('fresh', 1, 30, 35, 901);
        const page = pageHarness(variant, initial);
        assert.equal(page.rows()[0][1], 701);
        page.search(queried.keyword);
        assert.equal(page.requests.length, 1);
        page.deliver(page.requests[0], queried.response);
        assert.deepEqual(page.rows(), queried.response.Data.Data.map((group, i) => [
            i + 1, group.GroupId, group.GroupName,
        ]));
        page.assertQueryMatches(queried);
    });

    for (const order of ['reject first', 'slow response first']) {
        for (const earlierSucceeds of [true, false]) {
            test(variant + ': ' + order + ', earlier ' + (earlierSucceeds ? 'succeeds' : 'rejects'), () => {
                const initial = groupPage('seed', 2, 30, 75, 701);
                const slow = groupPage('slow', 1, 30, 32, 801);
                const page = pageHarness(variant, initial);
                page.search(slow.keyword);
                page.resize('denied', 60);
                assert.equal(page.requests.length, 2);
                const [earlier, later] = page.requests;
                for (const request of page.requests) {
                    assert.equal(request.url, '/Operator/GetOperatorGroupList');
                    assert.equal(request.type, 'get');
                }
                assert.deepEqual({...earlier.data}, {keyword: 'slow', pageindex: '1', pagesize: '30'});
                assert.deepEqual({...later.data}, {keyword: 'denied', pageindex: '1', pagesize: '60'});
                const deliverEarlier = () => page.deliver(earlier, earlierSucceeds ? slow.response : reject);
                const deliverLater = () => {
                    const before = page.rows();
                    page.deliver(later, reject);
                    assert.deepEqual(page.rows(), before, 'rejection changed rendered rows');
                };
                if (order === 'reject first') {
                    deliverLater();
                    deliverEarlier();
                } else {
                    deliverEarlier();
                    deliverLater();
                }
                assert.deepEqual(page.alerts, Array(earlierSucceeds ? 1 : 2).fill(reject.Data));
                const rows = page.rows();
                const rendered = [initial, slow].find(candidate =>
                    candidate.response.Data.Data[0].GroupId === rows[0]?.[1]);
                assert.ok(rendered, 'expected a known rendered synthetic row');
                const data = rendered.response.Data;
                assert.deepEqual(rows, data.Data.map((group, i) => [
                    (data.PageIndex - 1) * data.PageSize + i + 1, group.GroupId, group.GroupName,
                ]));
                if (!earlierSucceeds) assert.equal(rendered, initial);
                page.assertQueryMatches(rendered);
            });
        }
    }
}

test('ordinary pagination refresh keeps the selected page size', () => {
    const page = pageHarness('source', groupPage('seed', 2, 30, 180, 701));
    assert.equal(page.pageSize(), '30');
    page.resize('seed', 60);
    assert.equal(page.requests[0].data.pagesize, '60');

    // Packagelist refreshes pass their initial pageSize along with fresh counts.
    page.updatePager({pageIndex: 1, pageCount: 3, recordCount: 180, pageSize: 30});
    assert.equal(page.pageSize(), '60', 'refresh must keep the visible selection');
    page.nextPage();
    assert.equal(page.requests.length, 2);
    assert.deepEqual({...page.requests[1].data}, {
        keyword: 'seed', pageindex: '2', pagesize: '60',
    });
});
