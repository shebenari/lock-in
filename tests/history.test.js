'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {historyMetrics} = require('../web/history.js');

test('сравнение по идентификатору, пропуски и разница относительно первого', () => {
    const a = {id: 'a', name: 'A', latency: 42, status: 'OK'};
    const b = {id: 'b', name: 'B', status: 'OK'};
    const base = {mode: 'direct', dns: {}, services: [a, b]};
    const rows = historyMetrics([base,
        {...base, services: [b, {...a, latency: 20}]},
        {...base, services: [{...a, status: 'Ошибка', latency: 0}]}
    ]);
    const first = rows.find(row => row.label === 'A');
    assert.deepEqual(first.cells.map(c => c.delta), [0, -22, -42]);
    assert.ok(first.changed);
    assert.equal(rows.find(row => row.label === 'B').cells[2].text, 'Не проверялся');
});

test('нет ложной задержки при отсутствии исходного измерения', () => {
    const base = {mode: 'proxy', port: 10809, dns: {latency: null}, services: []};
    const rows = historyMetrics([base, {...base, dns: {latency: 10}}]);
    assert.equal(rows[2].cells[1].delta, undefined);
    assert.equal(rows[0].changed, false);
});
