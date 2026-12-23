'use strict';

const historyText = typeof module !== 'undefined' ? require('./i18n.js').translate : translate;
const historyResult = typeof document === 'undefined' ? (text => text) : localizeResult;

function historyMetrics(entries) {
    const metrics = [
        [historyText('Маршрут'), e => ({text: e.mode === 'proxy' ? 'Proxy · ' + e.port : 'Direct'})],
        [historyText('Страна IP'), e => ({text: e.ip_ok ? e.country || '—' : historyText('Ошибка IP'), latency: e.latency})],
        ['DNS', e => ({text: historyResult(e.dns.status) || '—', latency: e.dns.latency})]
    ];
    const names = new Map();
    for (const entry of entries) {
        for (const item of entry.services) names.set(item.id, item.name || item.id);
    }
    for (const [id, name] of names) {
        metrics.push([name, entry => {
            const item = entry.services.find(s => s.id === id);
            if (!item) return {text: historyText('Не проверялся')};
            const origin = item.country_source === 'route' ? 'IP ' : '';
            return {
                text: historyResult(item.status) || '—', latency: item.latency,
                tone: {'badge-success': 'ok', 'badge-warning': 'warn', 'badge-danger': 'err'}[item.badge],
                detail: [item.code ? 'HTTP ' + item.code : '', item.country ? origin + item.country : '']
                    .filter(Boolean).join(' · ')
            };
        }]);
    }
    return metrics.map(([label, value]) => {
        const cells = entries.map(value);
        for (const cell of cells) {
            if (Number.isFinite(cell.latency) && Number.isFinite(cells[0].latency)) {
                cell.delta = Math.round(cell.latency - cells[0].latency);
            }
        }
        const changed = cells.some(c => c.text !== cells[0].text || c.detail !== cells[0].detail);
        return {label, cells, changed};
    });
}

function initHistory(doc, getApi) {
    const el = key => doc.getElementById(key ? 'history-' + key : 'history');
    const dialog = el(''), list = el('list'), output = el('comparison');
    const make = (tag, text, cls = '') => {
        const node = doc.createElement(tag);
        node.textContent = text;
        node.className = cls;
        return node;
    };
    const stamp = e => new Date(e.time).toLocaleString(doc.documentElement.lang);
    const title = e => e.label || historyText('Проверка №') + e.id;
    let entries = [], selected = new Set(), editing = null, generation = 0;
    function compare() {
        output.replaceChildren();
        const picked = entries.filter(e => selected.has(e.id)).reverse();
        el('status').textContent = picked.length > 1
            ? historyText('Слева — самая ранняя из выбранных. Разница задержек указана относительно неё.')
            : historyText('Отметьте ещё одну проверку для сравнения.');
        if (!picked.length) return;
        const table = make('table', '');
        const head = table.createTHead().insertRow();
        head.append(make('th', historyText('Показатель')));
        for (const entry of picked) {
            const th = make('th', title(entry));
            th.append(make('small', stamp(entry)));
            head.append(th);
        }
        const body = table.createTBody();
        for (const {label, cells, changed} of historyMetrics(picked)) {
            const row = body.insertRow();
            if (changed) row.className = 'history-diff';
            row.append(make('th', label));
            cells.forEach((c, i) => {
                const td = make('td', c.text, c.tone || '');
                if (c.detail) td.append(make('small', c.detail));
                if (Number.isFinite(c.latency)) {
                    const note = make('small', Math.round(c.latency) + historyText(' мс'));
                    if (i && c.delta) note.append(make('span', (c.delta > 0 ? ' +' : ' ') + c.delta + historyText(' мс'), c.delta > 0 ? 'warn' : 'ok'));
                    td.append(note);
                }
                row.append(td);
            });
        }
        output.append(table);
    }
    function render() {
        list.replaceChildren();
        output.replaceChildren();
        el('grid').hidden = !entries.length;
        el('clear').disabled = !entries.length;
        if (!entries.length) {
            el('status').textContent = historyText('История пока пуста. Запустите обычную проверку.');
            return;
        }
        for (const entry of entries) {
            const row = make('div', '');
            const label = make('label', '');
            const check = make('input', '');
            check.type = 'checkbox';
            check.checked = selected.has(entry.id);
            check.addEventListener('change', () => {
                if (check.checked && selected.size === 3) {
                    check.checked = false;
                    el('status').textContent = historyText('Снимите одну отметку, чтобы выбрать другую проверку.');
                    return;
                }
                if (check.checked) selected.add(entry.id);
                else selected.delete(entry.id);
                compare();
            });
            const info = make('span', title(entry));
            const passed = entry.services.filter(s => s.badge === 'badge-success').length;
            info.append(make('small', stamp(entry)), make('small',
                (entry.mode === 'proxy' ? 'Proxy' : 'Direct') + ' · ' + (entry.country || '—')
                + historyText(' · доступно ') + passed + '/' + entry.services.length));
            label.append(check, info);
            const edit = make('button', '✎', 'ghost-btn');
            edit.title = historyText('Подписать проверку');
            edit.setAttribute('aria-label', edit.title + historyText(' №') + entry.id);
            edit.addEventListener('click', () => {
                editing = entry;
                el('confirm').hidden = true;
                el('edit').hidden = false;
                el('label').value = entry.label;
                el('label').focus();
            });
            row.append(label, edit);
            list.append(row);
        }
        compare();
    }
    async function request(method, ...args) {
        const token = ++generation;
        try {
            const api = getApi();
            if (!api?.[method]) throw new Error();
            const result = await api[method](...args);
            if (token !== generation) return null;
            if (result.ok) return result;
            el('status').textContent = historyResult(result.error);
        } catch {
            if (token === generation) el('status').textContent = historyText('История недоступна. Откройте приложение LOCK.IN.');
        }
        return null;
    }
    el('open').onclick = async () => {
        el('status').textContent = historyText('Читаем историю…');
        el('clear').disabled = el('grid').hidden = true;
        dialog.showModal();
        const data = await request('get_history');
        if (!data) return;
        entries = data.entries;
        selected = new Set(entries.slice(0, 2).map(e => e.id));
        render();
    };
    el('close').onclick = () => dialog.close();
    dialog.onclose = () => {
        generation++;
        entries = [];
        selected.clear();
        el('edit').hidden = el('confirm').hidden = true;
        editing = null;
        list.replaceChildren();
        output.replaceChildren();
    };
    el('cancel').onclick = () => { el('edit').hidden = true; };
    el('edit').onsubmit = async event => {
        event.preventDefault();
        const entry = editing;
        const label = el('label').value.trim();
        if (entry && await request('rename_history', entry.id, label)) {
            entry.label = label;
            el('edit').hidden = true;
            render();
        }
    };
    el('clear').onclick = () => {
        el('edit').hidden = true;
        el('confirm').hidden = false;
        el('no').focus();
    };
    el('no').onclick = () => { el('confirm').hidden = true; };
    el('yes').onclick = async () => {
        el('confirm').hidden = true;
        if (await request('clear_history')) {
            entries = [];
            selected.clear();
            render();
        }
    };
}

if (typeof module !== 'undefined') module.exports = {historyMetrics};
if (typeof document !== 'undefined') initHistory(document, () => window.pywebview?.api);
