// Native dialog supplies focus containment, Escape and focus restoration.
document.addEventListener('click', event => {
    const trigger = event.target.closest('[data-delete-url]');
    const dialog = document.getElementById('delete-dialog');
    if (!dialog) return;
    if (trigger) {
        const form = dialog.querySelector('form');
        form.action = trigger.dataset.deleteUrl;
        form.querySelector('[type="submit"]').disabled = false;
        document.getElementById('delete-title').textContent = `Удалить обращение №${trigger.dataset.messageId}?`;
        document.getElementById('delete-error').hidden = true;
        dialog.showModal();
    }
    if (event.target.closest('[data-cancel-delete]')) dialog.close();
});

document.addEventListener('submit', async event => {
    if (event.target.id !== 'delete-form') return;
    event.preventDefault();
    const form = event.target;
    const dialog = form.closest('dialog');
    const buttons = form.querySelectorAll('button');
    const error = document.getElementById('delete-error');
    const submit = form.querySelector('[type="submit"]');
    if (submit.disabled) return;
    buttons.forEach(button => { button.disabled = true; });
    let deleted = false;
    try {
        const response = await fetch(form.action, {
            method: 'POST', body: new FormData(form), headers: {Accept: 'application/json'}
        });
        if (!response.ok || (await response.json()).ok !== true) throw new Error();
        deleted = true;
        // Refresh counts and page links without navigating away from the inbox.
        const url = new URL(window.location.href);
        let refresh = await fetch(url);
        if (refresh.status === 404 && Number(url.searchParams.get('page')) > 1) {
            url.searchParams.set('page', Number(url.searchParams.get('page')) - 1);
            refresh = await fetch(url);
        }
        if (!refresh.ok || refresh.redirected) throw new Error();
        const page = new DOMParser().parseFromString(await refresh.text(), 'text/html');
        if (!page.getElementById('delete-dialog')) throw new Error();
        dialog.close();
        document.querySelector('main').replaceWith(page.querySelector('main'));
        history.replaceState(null, '', url);
        const heading = document.querySelector('main h1');
        heading.tabIndex = -1;
        heading.focus();
    } catch {
        error.textContent = deleted
            ? 'Обращение удалено. Обновите страницу, чтобы увидеть изменения.'
            : 'Не удалось подтвердить удаление. Обновите страницу перед повторной попыткой.';
        error.hidden = false;
    } finally {
        buttons.forEach(button => { button.disabled = false; });
        if (deleted) submit.disabled = true;
    }
});
