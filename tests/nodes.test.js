'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const init = require('../web/nodes.js');

function fixture(readNodes, check) {
    const createElement = () => ({
        children: [], events: {}, textContent: '',
        addEventListener(name, fn) { this.events[name] = fn; },
        append(...items) { this.children.push(...items); },
        replaceChildren() { this.children = []; },
        showModal() { this.open = true; },
        close() { this.open = false; },
        click() { return this.events.click(); }
    });
    const tags = {};
    const getElementById = id => tags[id] ??= createElement();
    getElementById('proxy-port').value = '10809';
    init({ createElement, getElementById }, () => ({ read_nodes: readNodes, check_current_node: check }));
    return name => tags['node-' + name];
}

const data = {ok: true, active: 0, rows: [{label: '<b>test</b>'}, {label: '', uncertain: true}]};

test('нет чтения при открытии, названия выводятся как текст и очищаются при закрытии', async () => {
    let calls = 0;
    const ui = fixture(async () => { calls++; return data; });
    ui('open').click();
    assert.equal(calls, 0);
    await ui('read').click();
    assert.equal(calls, 1);
    assert.equal(ui('rows').children[0].children[0].children[1].textContent, '<b>test</b>');
    assert.equal(ui('rows').children[0].className, 'node-active');
    assert.equal(ui('rows').children[1].className, 'node-warn');
    ui('close').click();
    assert.equal(ui('rows').children.length, 0);
    assert.equal(ui('status').textContent, '');
});

test('Escape очищает список сразу без события close', async () => {
    const ui = fixture(async () => data);
    ui('open').click();
    await ui('read').click();
    ui('dialog').events.cancel({ preventDefault() {} });
    assert.equal(ui('dialog').open, false);
    assert.equal(ui('rows').children.length, 0);
    assert.equal(ui('status').textContent, '');
});

test('нет параллельного запуска и запоздалого ответа после закрытия', async () => {
    let resolve, calls = 0;
    const ui = fixture(() => { calls++; return new Promise(r => { resolve = r; }); });
    ui('open').click();
    const first = ui('read').click();
    await ui('read').click();
    assert.equal(calls, 1);
    ui('close').click();
    ui('open').click();
    resolve(data);
    await first;
    assert.equal(ui('rows').children.length, 0);
    assert.equal(ui('read').disabled, false);
});

test('при ошибке и неполном списке старый выбор сброшен', async () => {
    const responses = [data, {...data, partial: true}, {ok:false, error:'Повторите'}];
    const ui = fixture(async () => responses.shift());
    ui('open').click();
    await ui('read').click();
    await ui('read').click();
    assert.match(ui('status').textContent, /Выбор не подтверждён/);
    await ui('read').click();
    assert.equal(ui('rows').children.length, 0);
    assert.equal(ui('status').textContent, 'Повторите');
});

test('выбор двух нод, ручная смена и сравнение без команд переключения', async () => {
    let active = 0;
    const calls = [];
    const ui = fixture(async () => ({ok:true, rows:[{label:'A'}, {label:'B'}], active}),
        async (...args) => { calls.push(args); return {ok:true, results:{dns:{ok:true,status:'OK'}}}; });
    ui('open').click();
    await ui('read').click();
    ui('all').click();
    ui('checks').children.forEach((label, i) => {
        const box = label.children[0];
        box.checked = i === 1;
        box.events.change();
    });
    await ui('run').click();
    assert.deepEqual(calls, [['A', ['dns'], 10809]]);
    active = 1;
    await ui('read').click();
    await ui('run').click();
    assert.deepEqual(calls[1], ['B', ['dns'], 10809]);
    assert.equal(ui('results').children[0].children.length, 3);
    ui('all').click();
    assert.equal(ui('run').disabled, true);
    ui('close').click();
    assert.equal(ui('results').children.length, 0);
});
