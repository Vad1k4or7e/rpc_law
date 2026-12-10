// Header navigation. This script is loaded with defer in base.html.
(() => {
    const toggle = document.querySelector('.menu-toggle');
    const navigation = document.getElementById('navlinks');
    if (!toggle || !navigation) return;
    const mobileMenu = window.matchMedia('(max-width: 800px)');

    function setMenuOpen(open) {
        navigation.classList.toggle('open', open);
        toggle.setAttribute('aria-expanded', String(open));
        toggle.setAttribute('aria-label', open ? 'Закрыть меню' : 'Открыть меню');
        navigation.inert = mobileMenu.matches && !open;
    }

    toggle.addEventListener('click', () => {
        setMenuOpen(!navigation.classList.contains('open'));
    });

    document.addEventListener('click', event => {
        if (!event.target.closest('.header')) setMenuOpen(false);
    });
    mobileMenu.addEventListener('change', () => setMenuOpen(false));
    setMenuOpen(false);

    navigation.addEventListener('click', event => {
        if (event.target.closest('a')) setMenuOpen(false);
    });

    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && navigation.classList.contains('open')) {
            setMenuOpen(false);
            toggle.focus();
        }
    });
})();

// Optional page elements must not prevent other features from initializing.
const year = document.getElementById('year');
if (year) year.textContent = new Date().getFullYear();

// Preview five documents on desktop and four on mobile.
document.querySelectorAll('[data-gallery-preview]').forEach(gallery => {
    const button = gallery.parentElement.querySelector('.folder-more');
    if (!button) return;
    const items = Array.from(gallery.querySelectorAll('.director-document'));
    let revealedCount = 0;
    const batchSize = () => window.matchMedia('(max-width: 540px)').matches ? 4 : 5;
    const visibleCount = () => Math.min(items.length, batchSize() + revealedCount);
    function updateGallery() {
        items.forEach((item, index) => { item.hidden = index >= visibleCount(); });
        button.hidden = visibleCount() >= items.length;
    }
    button.addEventListener('click', () => {
        const firstNewIndex = visibleCount();
        revealedCount += batchSize();
        if (visibleCount() >= items.length) revealedCount = items.length;
        updateGallery();
        // Keep keyboard focus in the gallery when the button disappears.
        items[firstNewIndex]?.focus();
    });
    window.addEventListener('resize', updateGallery);
    updateGallery();
});

const topic = document.getElementById('topic');
if (topic) {
    document.querySelectorAll('[data-topic]').forEach(element => {
        element.addEventListener('click', () => {
            topic.value = element.dataset.topic || '';
        });
    });
}

const leadForm = document.getElementById('leadform');
const formStatus = document.getElementById('formstatus');
const submitButton = leadForm?.querySelector('[type="submit"]');
if (leadForm && formStatus && submitButton) {
    leadForm.addEventListener('submit', async event => {
        event.preventDefault();
        if (submitButton.disabled) return;
        formStatus.style.display = 'block';
        formStatus.className = 'form-status is-pending';
        formStatus.setAttribute('role', 'status');
        formStatus.textContent = 'Отправляем обращение…';
        submitButton.disabled = true;
        try {
            const widget = leadForm.querySelector('.cf-turnstile');
            let token;
            if (widget) {
                if (!window.verifyContactTurnstile) {
                    throw new Error('Защита формы ещё не загрузилась. Подождите или проверьте блокировщик рекламы и повторите отправку.');
                }
                formStatus.textContent = 'Проверяем защиту от спама…';
                token = await window.verifyContactTurnstile();
            }
            const data = new FormData(leadForm);
            if (token) data.set('cf-turnstile-response', token);
            formStatus.textContent = 'Отправляем обращение…';
            const response = await fetch(leadForm.action, {method: 'POST', body: data});
            const result = await response.json().catch(() => ({ok: false, error: 'Не удалось прочитать ответ сервера.'}));
            const completed = response.ok && typeof result.message === 'string';
            formStatus.className = 'form-status ' + (completed ? 'is-success' : 'is-error');
            formStatus.setAttribute('role', completed ? 'status' : 'alert');
            formStatus.textContent = result.message || result.error || 'Не удалось отправить обращение.';
            // A successful response confirms that the enquiry was saved.
            if (completed) leadForm.reset();
        } catch (error) {
            formStatus.className = 'form-status is-error';
            formStatus.setAttribute('role', 'alert');
            formStatus.textContent = error.message || 'Не удалось подтвердить отправку. Свяжитесь с нами по телефону.';
        } finally {
            submitButton.disabled = false;
            const widget = leadForm.querySelector('.cf-turnstile');
            if (window.turnstile && widget?.dataset.widgetId !== undefined) {
                window.turnstile.reset(widget.dataset.widgetId);
            }
        }
    });
}
