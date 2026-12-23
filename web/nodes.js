'use strict';

function initNodePreview(doc, getApi) {
    const el = key => doc.getElementById('node-' + key);
    const dialog = el('dialog'), list = el('rows'), status = el('status');
    const choices = {ip: 'IP и страна', dns: 'DNS', openai: 'ChatGPT', claude: 'Claude',
        gemini: 'Gemini', youtube: 'YouTube', netflix: 'Netflix'};
    const selected = new Set(), checks = new Set(), history = new Map();
    let rows = [], active = null, busy = false, generation = 0, loaded = false;
    const make = (tag, text, cls = '') => {
        const node = doc.createElement(tag);
        node.textContent = text;
        node.className = cls;
        return node;
    };
    const activeName = () => rows[active]?.label;
    const validPort = () => {
        const value = Number(el('port').value);
        return Number.isInteger(value) && value >= 1 && value <= 65535;
    };
    function sync() {
        el('read').disabled = busy;
        el('port').disabled = busy;
        el('all').disabled = busy || !rows.some(r => r.selectable);
        el('all').textContent = selected.size && selected.size === rows.filter(r => r.selectable).length
            ? 'Снять все' : 'Все';
        el('count').textContent = 'Выбрано ' + selected.size;
        doc.getElementById('checks-all').disabled = busy;
        doc.getElementById('checks-all').textContent = checks.size === Object.keys(choices).length ? 'Снять все' : 'Все';
        el('run').disabled = busy || !checks.size || !validPort() || !selected.has(activeName());
        el('empty').hidden = !!rows.length;
        el('run').textContent = busy ? 'Подождите…' : 'Проверить активную';
    }
    function checkbox(item, name, key, set, disabled) {
        const label = make('label', '');
        const box = make('input', '');
        box.type = 'checkbox';
        box.checked = set.has(key);
        box.disabled = disabled || busy;
        box.addEventListener('change', () => {
            if (box.checked) set.add(key);
            else set.delete(key);
            sync();
        });
        label.append(box, make('span', name));
        item.append(label);
    }
    function draw() {
        list.replaceChildren();
        el('checks').replaceChildren();
        for (const [key, title] of Object.entries(choices)) checkbox(el('checks'), title, key, checks, false);
        rows.forEach((row, i) => {
            const item = make('li', '', i === active ? 'node-active' : !row.selectable ? 'node-warn' : '');
            checkbox(item, row.label || 'Не удалось прочитать', row.label, selected, !row.selectable);
            const tag = i === active ? 'Активна' : !row.selectable ? 'Сверить' : history.has(row.label) ? 'Готово' : '';
            if (tag) item.append(make('small', tag));
            list.append(item);
        });
        sync();
    }
    function results() {
        const container = el('results');
        container.replaceChildren();
        if (!history.size) return;
        const table = make('table', '');
        const keys = Object.keys(choices).filter(k => [...history.values()].some(entry => entry.data[k]));
        const head = make('tr', '');
        head.append(make('th', 'Выбор в клиенте'));
        for (const key of keys) head.append(make('th', choices[key]));
        table.append(head);
        for (const [label, entry] of history) {
            const tr = make('tr', '');
            const title = make('th', label);
            title.append(make('small', entry.time + ' · :' + entry.port));
            tr.append(title);
            for (const key of keys) {
                const value = entry.data[key];
                const td = make('td', value?.status || '—', value ? (value.ok ? 'node-ok' : 'node-warn') : '');
                if (Number.isFinite(value?.latency)) td.append(make('small', Math.round(value.latency) + ' мс'));
                tr.append(td);
            }
            table.append(tr);
        }
        container.append(table);
    }
    function render(result) {
        const labels = result.rows.map(r => r.label);
        rows = result.rows.map(row => ({...row, selectable: !!row.label && !row.uncertain &&
            labels.indexOf(row.label) === labels.lastIndexOf(row.label)}));
        active = Number.isInteger(result.active) && !result.partial && rows[result.active]?.selectable
            ? result.active : null;
        for (const name of selected) if (!rows.some(r => r.selectable && r.label === name)) selected.delete(name);
        if (!loaded && active !== null) selected.add(activeName());
        loaded = true;
        status.textContent = (result.partial ? 'Список неполный. ' : '') +
            (active === null ? 'Выбор не подтверждён. Обновите список.' : 'Активна в клиенте — ' + activeName()) +
            (rows.some(r => !r.selectable) ? ' Строки «Сверить» недоступны для выбора.' : '');
        el('read').textContent = 'Обновить список';
    }
    function reset() {
        generation++;
        rows = [];
        selected.clear();
        history.clear();
        checks.clear();
        active = null;
        loaded = false;
        status.textContent = '';
        el('read').textContent = 'Прочитать список';
        list.replaceChildren();
        el('results').replaceChildren();
    }
    el('open').addEventListener('click', () => {
        el('port').value = doc.getElementById('proxy-port').value || '';
        Object.keys(choices).forEach(key => checks.add(key));
        draw();
        dialog.showModal();
        if (busy) status.textContent = 'Завершается предыдущая операция…';
    });
    function dismiss() {
        reset();
        dialog.close();
    }
    el('close').addEventListener('click', dismiss);
    dialog.addEventListener('cancel', event => { event.preventDefault(); dismiss(); });
    el('port').addEventListener('input', sync);
    el('all').addEventListener('click', () => {
        const names = rows.filter(r => r.selectable).map(r => r.label);
        if (names.length === selected.size) selected.clear();
        else names.forEach(name => selected.add(name));
        draw();
    });
    doc.getElementById('checks-all').addEventListener('click', () => {
        if (checks.size === Object.keys(choices).length) checks.clear();
        else Object.keys(choices).forEach(k => checks.add(k));
        draw();
    });
    async function perform(run) {
        if (busy || (run && el('run').disabled)) return;
        const token = ++generation, name = activeName(), port = Number(el('port').value);
        busy = true;
        if (!run) { rows = []; active = null; }
        draw();
        status.textContent = run ? 'Сверяем ноду и выполняем выбранные проверки…' : 'Читаем список. Не прокручивайте окно клиента.';
        try {
            const api = getApi();
            if (!api?.read_nodes || (run && !api.check_current_node)) {
                status.textContent = 'Откройте раздел в приложении LOCK.IN для Windows.';
                return;
            }
            const result = run ? await api.check_current_node(name, [...checks], port) : await api.read_nodes();
            if (token !== generation) return;
            if (!result?.ok) {
                active = null;
                status.textContent = result?.error || 'Обновите список.';
            } else if (run) {
                history.set(name, {port, data: result.results, time: new Date().toLocaleTimeString('ru-RU')});
                results();
                status.textContent = 'Проверено через порт ' + port + '. В клиенте выбрано «' + name + '».';
            } else render(result);
        } catch {
            if (token === generation) {
                active = null;
                status.textContent = 'Не удалось выполнить операцию. Обновите список.';
            }
        } finally {
            busy = false;
            if (token !== generation) status.textContent = '';
            if (dialog.open) draw();
        }
    }
    el('read').addEventListener('click', () => perform(false));
    el('run').addEventListener('click', () => perform(true));
}

if (typeof module !== 'undefined' && module.exports) module.exports = initNodePreview;
if (typeof document !== 'undefined') initNodePreview(document, () => window.pywebview?.api);
