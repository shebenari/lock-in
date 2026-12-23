'use strict';

(() => {
    const dialog = document.getElementById('updates');
    const open = document.getElementById('updates-open');
    const status = document.getElementById('updates-status');
    const notes = document.getElementById('updates-notes');
    const check = document.getElementById('updates-check');
    const install = document.getElementById('updates-install');
    const close = document.getElementById('updates-close');
    let api;
    let busy = false;
    let release = null;

    function setBusy(value) {
        busy = value;
        check.disabled = install.disabled = close.disabled = value;
    }

    async function checkForUpdates(background = false) {
        if (busy) return;
        release = null;
        notes.hidden = install.hidden = true;
        setBusy(true);
        status.textContent = translate('Проверяем обновления…');
        let result;
        try {
            result = await api.check_for_updates();
        } catch {
            result = {status: 'check_failed'};
        } finally {
            setBusy(false);
        }
        open.classList.toggle('has-update', result?.status === 'available');
        open.textContent = result?.status === 'available'
            ? translate('Есть обновление') : translate('Обновления');
        if (result?.status === 'available') {
            release = result;
            const available = translate('Доступна версия {version}.', {version: result.version});
            status.textContent = result.installable
                ? available
                : available + ' ' + translate('Для установки из приложения нужен проверяемый установщик и сборка для Windows.');
            notes.textContent = result.notes || translate('Список изменений отсутствует.');
            notes.hidden = false;
            install.hidden = !result.installable;
            if (background && !dialog.open) dialog.showModal();
        } else {
            status.textContent = result?.status === 'current'
                ? translate('Обновлений нет.')
                : translate('Не удалось проверить обновления. Попробуйте ещё раз.');
        }
    }

    open.onclick = () => dialog.showModal();
    close.onclick = () => dialog.close();
    check.onclick = () => checkForUpdates();
    dialog.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
    install.onclick = async () => {
        if (busy || !release?.installable) return;
        setBusy(true);
        status.textContent = translate('Скачиваем установщик и проверяем SHA-256…');
        const messages = {
            launched: 'Установщик запущен. Следуйте указаниям мастера установки.',
            integrity_failed: 'Контрольная сумма или размер файла не совпали. Установщик не запущен.',
            busy: 'Установщик уже запущен.',
            unavailable: 'Установщик недоступен. Проверьте обновления ещё раз.',
            download_failed: 'Не удалось скачать или запустить установщик. Попробуйте ещё раз.'
        };
        try {
            const result = await api.install_update(release.version, document.documentElement.lang);
            status.textContent = translate(messages[result?.status] || messages.download_failed);
        } catch {
            status.textContent = translate(messages.download_failed);
        } finally {
            setBusy(false);
        }
    };

    function connect() {
        if (api || !window.pywebview?.api?.check_for_updates) return;
        api = window.pywebview.api;
        open.hidden = false;
        checkForUpdates(true);
    }
    window.addEventListener('pywebviewready', connect);
    connect();
})();
