const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');

const requests = JSON.parse(readFileSync(0, 'utf8'));
const source = readFileSync(join(__dirname, '../daxin-agent/webroot/Scripts/Report/report.js'), 'utf8');
let route;
let Report;
const $ = Object.assign((selector, context) =>
  typeof selector === 'string' ? context.select(selector) : selector, {
  extend: Object.assign,
  param: data => new URLSearchParams(data).toString(),
});

vm.runInNewContext(source, {
  define: (_dependencies, factory) => { Report = factory(); },
  $,
  G: {util: {setHash: hash => { route = hash; }}},
});

process.stdout.write(JSON.stringify(requests.map(({parent, child}) => {
  const fields = Object.fromEntries(['startDate', 'endDate'].map(name => [name, {value: ''}]));
  const report = new Report({
    id: 'report',
    json: {Param: parent},
    select: selector => ({
      val: value => { fields[selector.match(/^input\[name=(startDate|endDate)\]$/)[1]].value = value; },
      prop: () => {},
    }),
  });
  report.form = [fields];
  if (child) {
    report.viewreport({getAttribute: key => key === 'param' ? JSON.stringify(child) : null});
    return route;
  }
  report.restore_filter();
  return Object.fromEntries(Object.entries(fields).map(([name, field]) => [name, field.value]));
})));
