'use strict';

function initNodePreview(doc, getApi) {
    const dialog = doc.getElementById('node-dialog');
    const read = doc.getElementById('node-read');
    const status = doc.getElementById('node-status');
    const list = doc.getElementById('node-rows');
    let busy = false;
    let generation = 0;

    function clear() {
        list.replaceChildren();
        status.textContent = '';
        status.className = '';
    }

    function render(result) {
        const rows = result.rows;
        const active = Number.isInteger(result.active) && !result.partial
            && rows[result.active] && !rows[result.active].uncertain ? result.active : null;
        const time = new Date().toLocaleTimeString('ru-RU');
        const details = [time, 'Строк в списке — ' + rows.length + '.'];
        if (result.partial) details.push('Прочитана только часть списка.');
        details.push(active === null ? 'Выбор не подтверждён.' : 'В клиенте выбрана нода «' + rows[active].label + '».');
        details.push('Распознавание может ошибаться. Маршрут не проверялся.');
        status.className = active === null ? 'node-warn' : '';
        status.textContent = details.join(' ');
        rows.forEach((row, i) => {
            const item = doc.createElement('li');
            const label = doc.createElement('span');
            label.textContent = row.label || 'Не удалось прочитать';
            item.append(label);
            if (i === active || row.uncertain) {
                const badge = doc.createElement('small');
                badge.textContent = i === active ? 'Выбрана' : 'Сверить';
                item.className = i === active ? 'node-active' : 'node-warn';
                item.append(badge);
            }
            list.append(item);
        });
    }

    doc.getElementById('node-open').addEventListener('click', () => {
        dialog.showModal();
        if (busy) status.textContent = 'Завершается предыдущее чтение…';
    });
    // A hidden WebView can defer the native close event until the next frame.
    function dismiss() {
        generation++;
        clear();
        read.textContent = 'Прочитать список';
        dialog.close();
    }
    doc.getElementById('node-close').addEventListener('click', dismiss);
    dialog.addEventListener('cancel', event => {
        event.preventDefault();
        dismiss();
    });
    read.addEventListener('click', async () => {
        if (busy) return;
        const current = ++generation;
        clear();
        busy = read.disabled = true;
        status.textContent = 'Читаем список. Пока не прокручивайте окно клиента.';
        try {
            const api = getApi();
            if (!api || typeof api.read_nodes !== 'function') {
                status.textContent = 'Чтение доступно в приложении LOCK.IN для Windows.';
                return;
            }
            const result = await api.read_nodes();
            if (current !== generation) return;
            if (result && result.ok) {
                render(result);
                read.textContent = 'Обновить список';
            } else {
                status.className = 'node-warn';
                status.textContent = result?.error || 'Список недоступен.';
            }
        } catch {
            if (current === generation) {
                clear();
                status.textContent = 'Не удалось прочитать список. Повторите попытку.';
            }
        } finally {
            busy = read.disabled = false;
            if (current !== generation) clear();
        }
    });
}

if (typeof module !== 'undefined' && module.exports) module.exports = initNodePreview;
if (typeof document !== 'undefined') initNodePreview(document, () => window.pywebview?.api);
