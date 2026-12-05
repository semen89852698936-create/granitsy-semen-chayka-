"""Browser regression tests on synthetic profiles; no real personal data or AI."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
KEY = "granitsy-v2-cases-20261129"


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/v2", "/v2/"):
            self.path = "/v2/index.html"
        super().do_GET()


def run():
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/v2"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width, height in [(1440, 900), (390, 844)]:
                context = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="no-preference")
                # No external network or real provider calls.
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url.rsplit("/v2", 1)[0]) else route.abort())
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)
                def nav(name):
                    page.locator(".nav").get_by_role("button", name=name, exact=False).click()
                    if name == "Твой портрет":
                        legacy = page.locator("#legacy-boundaries")
                        if legacy.count() and legacy.get_attribute("open") is None:
                            legacy.locator("summary").first.click()
                def open_sim(scenario_id):
                    group = page.locator(f'[data-sim-chapter="{scenario_id.split("-")[0]}"]')
                    if group.get_attribute("open") is None:
                        group.locator("summary").first.click()
                    page.locator(f'[data-action="sim-open"][data-sim="{scenario_id}"]').click()
                # Check the actual responsive type size, not merely the presence of a CSS rule.
                intro_size = "22px" if width == 1440 else "20px"
                def check_intro(locator):
                    expect(locator).to_be_visible()
                    expect(locator).to_have_css("font-size", intro_size)
                expect(page.locator('.nav [data-v="consultation"]')).to_contain_text("Он-лайн консультация")
                expect(page.locator(".nav [data-review-quota], .nav [data-feedback-link]")).to_have_count(0)
                expect(page.locator(".nav")).not_to_contain_text("Мои авторские разборы")
                expect(page.locator(".nav")).not_to_contain_text("Индивидуальные разборы")
                # The hero starts at the old top header boundary; no empty header remains.
                expect(page.locator(".main > .top")).to_have_count(0)
                assert page.locator(".hero").evaluate("(e) => {const m=e.closest(\x27.main\x27);return Math.abs(e.getBoundingClientRect().top-m.getBoundingClientRect().top-parseFloat(getComputedStyle(m).paddingTop))<1}")
                # First visible opening and reload: reveal letters once per page load, preserve the complete text.
                notice = page.locator("#course-hero-intro")
                intro_audio = page.locator("#author-intro-audio")
                expect(intro_audio).to_be_visible()
                expect(intro_audio).to_have_attribute("src", "/v2/author-intro.m4a")
                expect(intro_audio).to_have_attribute("preload", "metadata")
                expect(intro_audio).to_have_attribute("controlslist", "nodownload")
                assert intro_audio.evaluate("(e) => e.controlsList.contains('nodownload')")
                assert intro_audio.evaluate("(e) => e.controls && !e.autoplay && e.paused && e.getBoundingClientRect().right <= innerWidth")
                intro_text = "Этот курс не пытается научить вас побеждать других людей. Он учит не проигрывать самому себе в отношениях с другими."
                footer_notice = page.locator("#app .notice").filter(has_text="Самостоятельный курс: изучай главы, разбирай жизненные ситуации и практикуйся в жизни.")
                expect(footer_notice.locator(".course-intro-chars")).to_have_count(0)
                letters = notice.locator(".course-intro-chars > span")
                try:
                    expect(notice).to_be_visible()
                    expect(letters).to_have_count(len(intro_text))
                except AssertionError as error:
                    diagnostics = page.evaluate("""() => ({intro: document.getElementById('course-hero-intro')?.outerHTML, reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches, intersectionObserver: typeof IntersectionObserver, appLength: document.getElementById('app')?.innerHTML.length})""")
                    raise AssertionError(f"Intro animation failed at {width}x{height}; browser errors: {errors}; diagnostics: {diagnostics}") from error
                assert "".join(letters.all_text_contents()) == intro_text
                expect(notice.locator(".course-intro-sr")).to_have_text(intro_text)
                expect(notice.locator(".course-intro-chars")).to_have_attribute("aria-hidden", "true")
                notice.scroll_into_view_if_needed()
                expect(notice.locator(".course-intro-chars")).to_have_class("course-intro-chars typing")
                assert letters.first.evaluate("(e) => parseFloat(getComputedStyle(e).animationDelay)") == 0
                assert letters.last.evaluate("(e) => parseFloat(getComputedStyle(e).animationDelay)") > 2
                expect(letters.last).to_have_css("opacity", "1", timeout=10000)
                expect(notice.locator(".course-intro-chars")).to_have_class("course-intro-chars typing finished", timeout=10000)
                assert letters.evaluate_all("(els) => els.every(e => getComputedStyle(e).opacity === '1')")
                # Even a browser that saw the old animation must replay after reload.
                page.evaluate("localStorage.setItem('granitsy-v2-hero-intro-seen', '1')")
                page.reload()
                notice.scroll_into_view_if_needed()
                expect(letters).to_have_count(len(intro_text))
                expect(notice.locator(".course-intro-chars")).to_have_class("course-intro-chars typing")
                expect(notice.locator(".course-intro-chars")).to_have_class("course-intro-chars typing finished", timeout=10000)
                assert letters.evaluate_all("(els) => els.every(e => getComputedStyle(e).opacity === '1')")
                page.emulate_media(reduced_motion="reduce")
                page.reload()
                expect(notice).to_have_text(intro_text)
                expect(notice.locator(".course-intro-chars")).to_have_count(0)
                life = page.locator("[data-life-questions]")
                life_paragraphs = life.locator(".read p")
                expect(life.locator("h2")).to_have_count(0)
                expect(life_paragraphs).to_have_count(6)
                assert life_paragraphs.evaluate_all("(els) => els.every(e => getComputedStyle(e).color === 'rgb(166, 76, 61)')")
                expect(life_paragraphs.last).to_have_text("На курсе мы будем разбирать именно такие ситуации и пробовать другие способы общения.")
                assert life.evaluate("(e) => Math.abs(e.getBoundingClientRect().width-document.querySelector('.hero').getBoundingClientRect().width)<1 && e.scrollWidth <= e.clientWidth+1")
                assert life_paragraphs.evaluate_all("(els) => els.every(e => e.getBoundingClientRect().height <= 2*parseFloat(getComputedStyle(e).lineHeight)+1)")
                life.scroll_into_view_if_needed()
                expect(life).to_have_class("section life-questions compact revealing")
                assert life_paragraphs.evaluate_all("(els) => els.every(e => getComputedStyle(e).animationName.startsWith('life-question-instant'))")
                page.emulate_media(reduced_motion="no-preference")
                page.reload()
                notice.scroll_into_view_if_needed()
                expect(letters.last).to_have_css("opacity", "1", timeout=10000)
                expect(notice.locator(".course-intro-chars")).to_have_class("course-intro-chars typing finished", timeout=10000)
                assert letters.evaluate_all("(els) => els.every(e => getComputedStyle(e).opacity === '1')")
                life.scroll_into_view_if_needed()
                expect(life).to_have_class("section life-questions compact revealing")
                assert life_paragraphs.evaluate_all("(els) => els.map(e => parseFloat(getComputedStyle(e).animationDelay))") == [0, 4, 8, 12, 16, 20]
                assert life.evaluate("(e) => Math.abs(e.getBoundingClientRect().width-document.querySelector('.hero').getBoundingClientRect().width)<1")
                assert life_paragraphs.evaluate_all("(els) => els.every(e => e.getBoundingClientRect().height <= 2*parseFloat(getComputedStyle(e).lineHeight)+1)")
                assert life_paragraphs.evaluate_all("(els) => els.every(e => getComputedStyle(e).animationIterationCount === 'infinite' && getComputedStyle(e).animationDuration === '24s')")
                for index in range(12):
                    life_paragraphs.evaluate_all("(els, time) => els.forEach(e => e.getAnimations().forEach(a => {a.pause(); a.currentTime=time}))", index*4000+1000)
                    assert life_paragraphs.evaluate_all("(els) => els.map(e => Number(getComputedStyle(e).opacity))") == [int(j == index % 6) for j in range(6)]
                expect(page.locator('.nav [data-v="portrait"]')).to_contain_text("Твой портрет")
                expect(page.locator('.nav [data-v="consultation"]')).to_contain_text("Он-лайн консультация")
                page.reload()
                # The author removed the 30-day checklist; the course and portrait remain.
                expect(page.locator('.nav [data-v="days"]')).to_have_count(0)
                expect(page.locator("#app")).not_to_contain_text("дней практики")
                page.evaluate("chapter=11;go('lesson')")
                finish = page.get_by_role("button", name="Вернуться к твоему пути", exact=True)
                expect(finish).to_be_visible()
                expect(page.locator('#app [data-v="days"]')).to_have_count(0)
                finish.click()
                assert page.evaluate("view === 'route'")
                nav("О курсе")
                expect(page.locator("#app")).not_to_contain_text("30-дневный практикум")
                # Preserve the exact course overview approved by the author.
                overview = page.locator("#app h2").filter(has_text="Что входит в курс").locator("xpath=following-sibling::p[1]")
                expect(overview).to_have_text("12 кратких оригинальных глав, 120 ситуаций с 600 комментариями, 120 практических упражнений (48 базовых и 72 углублённых) с конкретными действиями и самопроверкой, 30 вопросов самонаблюдения. Тренажёр включает самостоятельный разбор своих ситуаций, подготовку разговора и анализ его последствий.")
                page.reload()
                # Shared page navigation: no history on the initial home screen.
                back = page.locator("#page-back")
                top = page.locator("#page-top")
                expect(back).to_be_visible()
                expect(back).to_be_disabled()
                expect(top).to_be_hidden()
                page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
                expect(top).to_be_visible()
                gold = page.locator(".hero").evaluate("(e) => getComputedStyle(e).backgroundImage")
                assert "linear-gradient" in gold
                expect(top).to_have_css("background-image", gold)
                expect(top).to_have_css("color", "rgb(32, 36, 43)")
                expect(back).to_have_css("background-image", "none")
                assert top.evaluate("(e) => {const r=e.getBoundingClientRect();return r.left>=0 && r.right<=innerWidth && r.top>=0 && r.bottom<=innerHeight}")
                top.click()
                page.wait_for_function("window.scrollY === 0")
                expect(top).to_be_hidden()
                # Back must restore the actual preceding screen, not a hardcoded section.
                page.locator('[data-learning-phase] .chapter[data-i="0"]').click()
                expect(back).to_be_enabled()
                page.locator('#app [data-action="case"][data-i="0"][data-j="0"]').first.click()
                assert page.evaluate("view === 'exercise' && chapter === 0 && caseId === 0")
                back.click()
                assert page.evaluate("view === 'lesson' && chapter === 0")
                page.locator('#app [data-action="chapter"][data-i="1"]').last.click()
                assert page.evaluate("view === 'lesson' && chapter === 1")
                back.click()
                assert page.evaluate("view === 'lesson' && chapter === 0")
                back.click()
                assert page.evaluate("view === 'home'")
                expect(back).to_be_disabled()
                for section in ("portrait", "route", "practice", "tasks", "about", "consultation"):
                    page.locator(f'.nav [data-v="{section}"]').click()
                    expect(back).to_be_visible()
                    expect(back).to_be_enabled()
                    back.click()
                    assert page.evaluate("view === 'home'")
                expect(back).to_be_disabled()
                page.evaluate("window.scrollTo(0,0)")
                assert page.locator("[data-learning-phase]").count() == 4
                assert page.locator("[data-learning-phase] .chapter").count() == 12
                # Home is the catalogue; My path is the participant's progress.
                assert page.locator("[data-personal-progress]").count() == 0
                nav("Твой путь")
                expect(page.locator("[data-personal-progress]")).to_be_visible()
                assert page.locator("[data-learning-phase]").count() == 0
                assert page.locator("[data-chapter-status-list] .card").count() == 12
                page.evaluate("chapter=2;go('lesson')")
                page.reload()
                nav("Твой путь")
                expect(page.locator("[data-current-learning-step]")).to_have_count(0)
                expect(page.locator("[data-chapter-status-list] h2")).to_have_text("Главы курса")
                expect(page.get_by_role("button", name="Продолжить обучение", exact=True)).to_have_count(0)
                expect(page.locator('[data-current-learning-step] [data-action="chapter"]')).to_have_count(0)
                page.locator('[data-chapter-status-list] [data-action="chapter"][data-i="2"]').click()
                assert page.evaluate("view === 'lesson' && chapter === 2")
                nav("Главная")
                expect(page.locator("#learning-cycle")).to_be_visible()
                expect(page.locator("[data-life-questions]")).to_be_visible()
                expect(page.locator("[data-author-bio]")).to_be_visible()
                for selector in ("#learning-outcomes > .card", "[data-author-bio] > .card"):
                    assert page.locator(selector).evaluate("(e) => Math.abs(e.getBoundingClientRect().width-document.querySelector('.hero').getBoundingClientRect().width)<1 && e.scrollWidth<=e.clientWidth+1")
                expect(page.locator("#learning-outcomes li")).to_have_count(7)
                expect(page.locator("#learning-outcomes ul")).to_have_css("column-count", "2" if width > 760 else "1")
                expect(page.locator("[data-author-bio]")).to_contain_text("Радио- и телеведущий, режиссёр, педагог.")
                expect(page.locator("[data-author-bio]")).to_contain_text("работает в разговорном жанре")
                expect(page.locator("[data-author-bio]")).to_contain_text("ведущим программы «Живые»")
                expect(page.locator("[data-author-bio]")).to_contain_text("понятным языком с любой аудиторией")
                labels = page.locator("#learning-cycle .eyebrow")
                expect(labels).to_have_count(4)
                assert labels.all_text_contents() == ["1. Наблюдай", "2. Разбирай", "3. Пробуй", "4. Проверяй"]
                assert labels.evaluate_all("(els) => els.every(e => parseFloat(getComputedStyle(e).fontSize) >= 22 && parseInt(getComputedStyle(e).fontWeight) >= 700 && e.scrollWidth <= e.clientWidth+1)")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2")
                for chapter_index in range(12):
                    page.locator(f'[data-learning-phase] .chapter[data-i="{chapter_index}"]').click()
                    bridge = page.locator(f'[data-chapter-bridge="{chapter_index}"]')
                    expect(bridge).to_be_visible()
                    if chapter_index == 10:
                        assert bridge.locator('[data-action="mode"]').count() == 0
                    nav("Главная")
                # Preparing a real conversation opens the worksheet; the simulator remains in the menu.
                page.locator('#learning-cycle [data-action="mode"][data-i="1"]').click()
                assert page.evaluate("view === 'mode' && mode === 1")
                expect(page.locator("#guide-work")).to_be_visible()
                expect(page.locator("[data-dialogue-method]")).to_be_visible()
                expect(page.locator('[data-action="sim-open"]')).to_have_count(0)
                nav("Тренажёр")
                assert page.evaluate("view === 'practice'")
                # Validate the authored dialogue collection across all twelve chapters.
                expected_sim_ids = {f"{chapter}-{i}" for chapter in range(12) for i in range(10)}
                cards = page.locator('[data-action="sim-open"]')
                expect(cards).to_have_count(len(expected_sim_ids))
                expect(page.locator("[data-sim-chapter]")).to_have_count(12)
                assert page.locator("[data-sim-chapter]").evaluate_all("(els) => els.every(e => e.querySelectorAll('[data-action=sim-open]').length === 10)")
                assert set(cards.evaluate_all("(els) => els.map(e => e.dataset.sim)")) == expected_sim_ids
                for scenario_id in sorted(expected_sim_ids - {"0-0", "1-1", "5-1"}):
                    open_sim(scenario_id)
                    if scenario_id.startswith("10-"):
                        opening = page.locator("[data-sim-history]")
                        expect(opening).to_contain_text("Специалист:")
                        expect(opening).not_to_contain_text("экстренные службы")
                        expect(opening).not_to_contain_text("не продолжай тренажёр")
                        expect(opening).not_to_contain_text("не проходи раунды")
                    for round_index in range(3):
                        expect(page.locator(f'[data-sim-round="{round_index}"]')).to_be_visible()
                        expect(page.locator('[data-action="sim-choice"]')).to_have_count(5)
                        page.locator('[data-action="sim-choice"]').nth(round_index).click()
                        expect(page.locator("[data-sim-history] .dialogue")).to_have_count(round_index + 1)
                    expect(page.locator("[data-sim-result]")).to_contain_text("Разбор всей беседы" if scenario_id == "7-0" else "Комментарии к выбранным ответам")
                    assert page.evaluate("(id) => state.analysisLog.filter(x => x.key === 'simulator:' + id).length", scenario_id) == 0
                    assert page.evaluate("(id) => !('simulator:' + id in state.drafts)", scenario_id)
                    nav("Тренажёр")
                # Exact authored reviews: ten different three-turn paths, not merged generic comments.
                for choices, expected in {
                    (0,0,0): "возможностью рассчитывать на тебя",
                    (1,1,1): "заботу о собственном беспокойстве",
                    (2,2,2): "какая большая история",
                    (3,3,3): "боится остаться без денег",
                    (4,4,4): "совсем другое направление",
                    (0,2,3): "Тогда в ход пошли деньги за квартиру",
                    (3,2,0): "предстоит сделать чуть более сложную вещь",
                    (4,3,2): "первоначальная уступка",
                    (0,1,2): "последняя реплика возвращает разговор",
                    (2,0,4): "получилось восстановить контакт",
                }.items():
                    open_sim("7-0")
                    for choice in choices:
                        page.locator('[data-action="sim-choice"]').nth(choice).click()
                    whole = page.locator('[data-sim-result][data-review-kind="whole"]')
                    expect(whole).to_contain_text("Разбор всей беседы")
                    expect(whole).to_contain_text(expected)
                    expect(whole).to_contain_text("Как поступить иначе")
                    expect(whole).not_to_contain_text("Комментарии к выбранным ответам")
                    assert page.evaluate("!Object.keys(state.drafts).some(k=>k.startsWith('simulator:'))")
                    nav("Тренажёр")
                # Ten distinct chapter pilots: exact combinations only, no saved history.
                for scenario, choices, expected in (
                    ("0-0", (2,2,4), "С обещанием вышла спешка"),
                    ("1-1", (0,2,0), "действует ли это правило и в твоё отсутствие"),
                    ("2-0", (2,4,1), "В вашем бизнесе постоянно работать не буду"),
                    ("3-0", (0,4,2), "не отменяет необходимости выяснить собственные обязательства"),
                    ("4-0", (1,2,0), "распределение вечерних дел заранее"),
                    ("5-1", (2,1,4), "с понедельника я не начинаю"),
                    ("6-0", (2,0,2), "сегодня мои планы остаются в силе"),
                    ("7-0", (3,0,2), "Мне не нужны доказательства"),
                    ("8-0", (2,1,0), "Подтвердите надёжный присмотр за ребёнком"),
                    ("10-1", (2,2,0), "местные экстренные службы"),
                ):
                    open_sim(scenario)
                    for choice in choices:
                        page.locator('[data-action="sim-choice"]').nth(choice).click()
                    whole = page.locator('[data-sim-result][data-review-kind="whole"]')
                    expect(whole).to_contain_text("Разбор всей беседы")
                    assert expected.casefold() in whole.inner_text().casefold()
                    assert page.evaluate("!Object.keys(state.drafts).some(k=>k.startsWith('simulator:'))")
                    nav("Тренажёр")
                # An unreviewed combination and a free-form reply cannot reuse an exact review.
                open_sim("7-0")
                for choice in (0,0,1):
                    page.locator('[data-action="sim-choice"]').nth(choice).click()
                expect(page.locator('[data-sim-result][data-review-kind="comments"]')).to_contain_text("Комментарии к выбранным ответам")
                nav("Тренажёр")
                open_sim("7-0")
                expect(page.locator("#sim-own")).to_have_attribute("placeholder", "Если хотите получить авторский разбор - напишите свой ответ здесь")
                expect(page.locator("#sim-own")).to_have_attribute("data-feedback-source", "sim:7-0:0:start")
                page.locator("#sim-own").fill("Собственная пробная реплика")
                page.locator('[data-action="sim-own"]').click()
                expect(page.locator("#sim-own")).to_have_attribute("data-feedback-source", "sim:7-0:1:-1")
                for choice in (0,0):
                    page.locator('[data-action="sim-choice"]').nth(choice).click()
                expect(page.locator('[data-sim-result][data-review-kind="comments"]')).to_contain_text("Рекомендации")
                assert page.evaluate("!JSON.stringify(localStorage).includes('Собственная пробная реплика')")
                nav("Тренажёр")
                assert page.locator("#guide-work").count() == 0
                open_sim("0-0")
                expect(page.locator("[data-sim-history]")).to_contain_text("Я уже забронировала отпуск")
                check_intro(page.locator("[data-sim-history] > p:first-of-type"))
                check_intro(page.locator(".lede:has(+[data-sim-history])"))
                for i, choice in enumerate((2, 0, 1)):
                    expect(page.locator(f'[data-sim-round="{i}"]')).to_be_visible()
                    expect(page.locator('[data-action="sim-choice"]')).to_have_count(5)
                    assert page.locator("[data-sim-result]").count() == 0
                    page.locator('[data-action="sim-choice"]').nth(choice).click()
                    expect(page.locator("[data-sim-history] .dialogue")).to_have_count(i + 1)
                    page.wait_for_function("""() => {
                        const reply = document.querySelector('[data-sim-history] > .dialogue:last-child');
                        const own = reply?.previousElementSibling;
                        if (!own?.matches('.feedback')) return false;
                        const a = own.getBoundingClientRect(), b = reply.getBoundingClientRect();
                        return a.top >= -1 && a.top <= 2 && b.top >= a.bottom && b.bottom <= window.innerHeight + 1;
                    }""")
                summary = page.locator("[data-sim-result]")
                expect(summary).to_contain_text("Комментарии к выбранным ответам")
                expect(summary).to_contain_text("Как-нибудь справлюсь")
                expect(summary).to_contain_text("Сестра всё ещё хотела бы большего")
                expect(summary).not_to_contain_text("стратегия менялась")
                expect(summary).to_contain_text("Как поступить иначе")
                assert page.evaluate("!state.analysisLog.some(x=>x.key.startsWith('simulator:'))")
                assert page.evaluate("!Object.keys(state.drafts).some(k=>k.startsWith('simulator:'))")
                page.reload()
                nav("Тренажёр")
                open_sim("0-0")
                expect(page.locator('[data-sim-round="0"]')).to_be_visible()
                expect(summary).to_have_count(0)
                nav("Тренажёр")
                open_sim("5-1")
                page.locator("#sim-own").fill("Собственная учебная реплика")
                assert page.evaluate("!JSON.stringify(localStorage).includes('Собственная учебная реплика')")
                page.locator('[data-action="sim-own"]').click()
                expect(page.locator("[data-sim-history]")).to_contain_text("Собственная учебная реплика")
                page.wait_for_function("""() => {
                        const reply = document.querySelector('[data-sim-history] > .dialogue:last-child');
                        const own = reply?.previousElementSibling;
                        if (!own?.matches('.feedback')) return false;
                        const a = own.getBoundingClientRect(), b = reply.getBoundingClientRect();
                        return a.top >= -1 && a.top <= 2 && b.top >= a.bottom && b.bottom <= window.innerHeight + 1;
                    }""")
                page.locator('[data-action="sim-choice"]').first.click()
                page.locator('[data-action="sim-choice"]').first.click()
                expect(summary).to_contain_text("Как поступить иначе")
                expect(summary).not_to_contain_text("Их смысл здесь пока не разбирается")
                expect(summary).not_to_contain_text("Разговор сохранён")
                assert page.evaluate("!JSON.stringify(state).includes('Собственная учебная реплика')")
                assert page.evaluate("!JSON.stringify(localStorage).includes('Собственная учебная реплика')")
                nav("Твой портрет")
                expect(page.locator("#app")).not_to_contain_text("Собственная учебная реплика")
                nav("Тренажёр")
                open_sim("5-1")
                expect(page.locator('[data-sim-round="0"]')).to_be_visible()
                expect(page.locator("#sim-own")).to_have_value("")
                nav("Тренажёр")
                open_sim("1-1")
                page.locator('[data-action="sim-choice"]').first.click()
                expect(page.locator("[data-sim-history]")).to_contain_text("разрешение")
                nav("Тренажёр")
                open_sim("1-1")
                expect(page.locator('[data-sim-round="0"]')).to_be_visible()
                # Legacy saved simulator records are removed without touching unrelated progress.
                page.evaluate("""() => {
                    state.drafts['simulator:0-0']={turns:[{text:'Старая реплика'}],own:'Старый черновик'};
                    state.drafts['task:0-0']={choice:0};
                    state.analysisLog.push({key:'simulator:0-0',answers:[{value:'Старая реплика'}]});
                    save();
                }""")
                page.reload()
                assert page.evaluate("!Object.keys(state.drafts).some(k=>k.startsWith('simulator:'))")
                assert page.evaluate("!state.analysisLog.some(x=>x.key.startsWith('simulator:'))")
                assert page.evaluate("state.drafts['task:0-0'].choice===0")
                assert page.evaluate("!JSON.stringify(localStorage).includes('Старая реплика')")
                assert not errors, errors
                page.evaluate("localStorage.clear()")
                page.reload()
                nav("Твой портрет")
                report = page.locator("#cumulative-portrait")
                expect(page.locator('[data-action="recommend"]')).to_have_count(0)
                expect(page.locator("#app")).not_to_contain_text("Обновить мой психологический портрет")
                def fresh():
                    page.evaluate("localStorage.clear()")
                    page.reload()
                    nav("Твой портрет")
                def answer(i, v):
                    page.locator(f'input[data-q="{i}"][value="{v}"]').check()
                    expect(page.locator(f'[data-survey-feedback="{i}"] .feedback')).to_be_visible()
                def open_detail(title):
                    report.locator("summary").filter(has_text=title).first.click()
                def stored():
                    return page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
                def fit():
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"), "page has horizontal overflow"
                # IPIP profile uses separate storage, requires 120 responses and reverses the official keys.
                expect(page.locator("#ipip-form")).to_contain_text("120 утверждений")
                assert page.locator("#ipip-result").count() == 0
                page.locator('input[data-ipip="0"][value="4"]').check()
                expect(page.locator("#ipip-count")).to_have_text("Отвечено: 1 из 120")
                assert page.evaluate("Object.keys(state.survey).length") == 0
                page.reload()
                nav("Твой портрет")
                expect(page.locator('input[data-ipip="0"][value="4"]')).to_be_checked()
                # Neutral response produces exactly 50 on all five domains and 30 facets.
                page.evaluate("""() => {
                    state['personality-ipip-neo-120-ru-v1']=Object.fromEntries(Array.from({length:120},(_,i)=>[i,2]));
                    save(); render();
                }""")
                expect(page.locator("#ipip-result")).to_be_visible()
                assert page.locator("#ipip-result > .card h3").filter(has_text="50/100").count() == 5
                assert page.locator("#ipip-result h4").filter(has_text="50/100").count() == 30
                expect(page.locator("#ipip-result")).to_contain_text("Личные границы")
                # First statement is forward keyed. A change of 2 raises N from 48 to 50/96.
                page.locator('input[data-ipip="0"][value="4"]').check()
                expect(page.locator("#ipip-result")).to_contain_text("Эмоциональная чувствительность · 52/100")
                page.evaluate("""() => {
                    delete state['personality-ipip-neo-120-ru-v1'][119]; save(); render();
                }""")
                assert page.locator("#ipip-result").count() == 0
                fresh()
                # 1. Empty and sparse answers; no inferred problems or service explanations.
                expect(report).not_to_contain_text("Свободный текст и записи дневника")
                expect(report).not_to_contain_text("Портрет развивается вместе с тобой")
                expect(page.locator(".main > .top")).to_have_count(0)
                expect(page.locator(".end")).not_to_contain_text("Демонстрация работает")
                expect(report).to_contain_text("По мере прохождения курса здесь будет формироваться твой психологический портрет с индивидуальными рекомендациями.")
                answer(8, 4)
                expect(report).not_to_contain_text("Прежний разбор не соответствует текущим ответам")
                expect(page.locator("#app .row").first).to_contain_text("1/30")
                expect(report).not_to_contain_text("Опросник:")
                expect(report).not_to_contain_text("Согласие ради сохранения близости")
                fit()
                # The frequency survey accepts only its five fixed responses.
                assert page.locator('[data-own-key^="survey:"]').count() == 0
                expect(page.locator("#app .row").first).to_contain_text("1/30")
                # 2. Convergent self-reports with a resource and limiting observation.
                fresh()
                for i, v in [(6, 4), (8, 4), (9, 0), (11, 3), (2, 4)]:
                    answer(i, v)
                open_detail("Согласие ради сохранения близости")
                expect(report.get_by_text("Что ограничивает эту гипотезу")).to_be_visible()
                expect(report.get_by_text("Возможные опоры", exact=True)).to_be_visible()
                expect(report.locator('h3').filter(has_text="Мой следующий шаг")).to_be_visible()
                link = report.locator('[data-portrait-task="2-4"]').first
                link.click()
                expect(page.locator('[data-task-card="2-4"]')).to_have_attribute("open", "")
                nav("Твой портрет")
                expect(report).to_contain_text("Согласие ради сохранения близости")
                fit()
                # 3. Repeated assessment; history preserved, no false clinical improvement.
                before = len(stored()["analysisLog"])
                answer(6, 0)
                answer(8, 0)
                answer(11, 0)
                expect(report).not_to_contain_text("Согласие ради сохранения близости")
                assert len(stored()["analysisLog"]) == before + 3
                nav("Главная")
                nav("Твой портрет")
                assert len(stored()["analysisLog"]) == before + 3
                page.reload()
                nav("Твой портрет")
                expect(page.locator('input[data-q="6"][value="0"]')).to_be_checked()
                expect(report).to_contain_text("Как меняются твои ответы")
                assert page.locator('.nav [data-v="journal"]').count() == 0
                # 4. Actual self-reported risk with archived advice.
                fresh()
                for i, v in [(6, 4), (8, 4)]:
                    answer(i, v)
                page.evaluate("""() => {
                    recordAnalysis('map','Прежний разбор',[{label:'Факты',value:'Вымышленный пример'}],['Старый комментарий'],['СТАРЫЙ СОВЕТ']);
                    setDraft('reflection:2',{choices:[3,3]});
                    go('portrait');
                }""")
                expect(report).not_to_contain_text("Условия выбора требуют внимания")
                assert report.locator("[data-portrait-task]").count() == 0
                expect(report).not_to_contain_text("СТАРЫЙ СОВЕТ")
                assert len(stored()["analysisLog"][0]["steps"]) == 1
                assert "безопасная независимая помощь" in stored()["analysisLog"][0]["steps"][0]
                # 5. Fictional safety scenario must not be treated as a real threat.
                fresh()
                page.evaluate("setDraft('reflection:10',{choices:[2,2]}); state.cases={'10-0':0}; save(); go('portrait')")
                expect(report).not_to_contain_text("Условия выбора требуют внимания")
                expect(report).not_to_contain_text("Согласие ради сохранения близости")
                # 6. Draft risk in the scenario map and explicit stop.
                fresh()
                answer(8, 4)
                page.locator('input[name="map-q0"][value="3"]').check()
                expect(report).not_to_contain_text("Условия выбора требуют внимания")
                assert report.locator("[data-portrait-task]").count() == 0
                assert page.locator("#map-unsafe").count() == 0
                expect(page.locator("#map-work")).to_be_visible()
                expect(page.locator('#map-work textarea[id^="map-"]')).to_have_count(7)
                expect(page.locator("#map-work")).not_to_contain_text("Исключения и опоры")
                expect(page.locator("#map-work")).not_to_contain_text("На что опирается твоя рабочая гипотеза?")
                expect(page.locator("#map-focus")).to_have_count(0)
                expect(page.locator('[data-action="map-clear"]')).to_have_count(0)
                page.locator('[data-action="map-review"]').click()
                expect(page.locator("#map-result")).to_contain_text("Чтобы получить разбор, ответь на оставшиеся вопросы:")
                expect(page.locator("#map-result")).to_contain_text("1. Ситуация и повторение")
                expect(page.locator("#map-result")).to_contain_text("7. Следующий шаг")
                expect(page.locator("#map-result")).not_to_contain_text("Что повторяется в разных ситуациях?")
                assert not stored()["drafts"]["map"].get("finished")
                expect(page.locator('label[for="map-6"]')).to_have_text("6. Рабочая гипотеза")
                expect(page.locator('label[for="map-7"]')).to_have_text("7. Следующий шаг")
                expect(page.locator("#map-5")).to_have_count(0)
                # Legacy draft IDs remain stable when the sixth section is removed.
                page.evaluate("setDraft('map',{f5:'Старый ответ',f6:'Гипотеза',f7:'Следующий шаг'});render()")
                expect(page.locator("#map-6")).to_have_value("Гипотеза")
                expect(page.locator("#map-7")).to_have_value("Следующий шаг")
                for field in page.locator('#map-work textarea[id^="map-"]').all():
                    field.fill("Учебное наблюдение")
                page.locator('[data-action="map-review"]').click()
                map_result = page.locator("#map-result")
                expect(map_result.locator(".card .note")).to_have_count(1)
                expect(map_result).to_contain_text("Как оценить результат:")
                assert map_result.locator('[data-action="chapter-tasks"]').count() == 0
                page.locator('input[name="map-q0"][value="0"]').check()
                page.locator('[data-action="map-review"]').click()
                expect(map_result.locator(".card .note")).to_have_count(1)
                for recommendation in map_result.locator(".card .note").all():
                    expect(recommendation).to_contain_text("Как оценить результат:")
                expect(map_result).not_to_contain_text("Письменные наблюдения сохранены")
                expect(map_result).not_to_contain_text("Исключения и опоры")
                assert len(stored()["drafts"]["map"]["finished"]["items"]) == 7
                assert len(stored()["drafts"]["map"]["finished"]["choices"]) == 1
                assert "focus" not in stored()["drafts"]["map"]["finished"]
                assert all(x["label"] != "Выбранная тема" for x in stored()["analysisLog"][0]["answers"])
                fresh()
                for field in page.locator('#map-work textarea[id^="map-"]').all():
                    field.fill("Учебное наблюдение")
                page.locator('[data-action="map-review"]').click()
                expect(page.locator("#map-result")).to_contain_text("Что повторяется в разных ситуациях?")
                expect(page.locator("#map-result")).not_to_contain_text("1. Ситуация и повторение")
                page.locator('input[name="map-q0"][value="0"]').check()
                page.locator('[data-action="map-review"]').click()
                expect(page.locator("#map-result")).to_contain_text("Твоя рабочая карта и разбор")
                expect(page.locator("#map-result")).not_to_contain_text("Чтобы получить разбор")
                # 7. Fully filled profile; exercise options limited and all details fit.
                fresh()
                for i in range(30):
                    answer(i, 4 if i not in (2,14,20,23,26,27,28,29) else 0)
                expect(page.locator("#app .row").first).to_contain_text("30/30")
                assert report.locator("details").count() >= 12
                next_step = report.locator(".card").filter(has=page.get_by_role("heading", name="Мой следующий шаг", exact=True)).first
                assert 1 <= next_step.locator("[data-portrait-task]").count() <= 5
                fit()
                report.locator("details > summary").first.click()
                fit()
                # All 180 choice-specific teaching notes must exist and differ.
                assert page.evaluate(r"""() => dialogueTeaching.length===12 && dialogueTeaching.every(c=>c.length===3&&c.every(q=>q.length===5&&q.every(s=>s.length>=330 && s.split("\n\n").length===4))) && new Set(dialogueTeaching.flat(2)).size===180""")
                assert page.evaluate('() => dialogueTeaching[3].every(q=>q.every(s=>s.split("\\n\\n").length===4 && s.length>500))')
                # Compare the DOM with the authored notes, not obsolete editorial phrases.
                def normalized(text):
                    return " ".join(text.split())
                def check_dialogue_feedback(i, j, k):
                    expected = page.evaluate("([i,j,k]) => dialogueTeaching[i][j][k]", [i,j,k]).split("\n\n")
                    feedback = page.locator('[data-dialogue-feedback]')
                    expect(feedback).to_contain_text("Разбор твоего ответа")
                    actual = feedback.locator("p").all_text_contents()
                    assert len(expected) == 4
                    assert [normalized(x) for x in actual[:4]] == [normalized(x) for x in expected], f"dialogue feedback mismatch {i}-{j}-{k}"
                    next_text = page.evaluate("([i,j,k]) => j===2 ? chapterDialogues[i].questions[j].options[k].next || '' : ''", [i,j,k])
                    assert len(actual) == 4 + bool(next_text), f"unexpected paragraph count {i}-{j}-{k}"
                    if next_text:
                        assert normalized(actual[4]) == normalized("Что попробовать: " + next_text)
                # All 180 notes (including risk options) through the HTML renderer.
                rendered = page.evaluate(r"""() => {
                    let checked=0;
                    const normalize=s=>s.replace(/\s+/g,' ').trim();
                    for(let i=0;i<12;i++)for(let j=0;j<3;j++)for(let k=0;k<5;k++){
                        const target=document.createElement('div');
                        target.innerHTML=dialogueAnswerFeedback(i,j,{...chapterDialogues[i].questions[j].options[k],choice:k});
                        const actual=[...target.querySelectorAll('p')].slice(0,4).map(p=>normalize(p.textContent));
                        const expected=dialogueTeaching[i][j][k].split('\n\n').map(normalize);
                        if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error('dialogue renderer mismatch '+i+'-'+j+'-'+k);
                        checked++;
                    }
                    return checked;
                }""")
                assert rendered == 180
                fresh()
                page.evaluate("chapter=3;go('lesson')")
                page.locator('[data-dialogue-choice]').first.click()
                check_dialogue_feedback(3, 0, 0)
                previous = page.locator('[data-dialogue-feedback]').locator("p").all_text_contents()
                page.locator('[data-dialogue-choice]').nth(1).click()
                check_dialogue_feedback(3, 0, 1)
                assert previous != page.locator('[data-dialogue-feedback]').locator("p").all_text_contents()
                fresh()
                # 8. Five options and own answer in all chapter question surfaces.
                fresh()
                for i in range(12):
                    page.evaluate(f"chapter={i};go('lesson')")
                    assert page.locator('[data-action="complete"]').count() == 0
                    assert page.locator("[data-dialogue-stop]").count() == 0
                    for j in range(3):
                        check_intro(page.locator("#chapter-dialogue > h3"))
                        assert page.locator('[data-dialogue-choice]').count() == 5
                        assert page.locator('#dialogue-own').count() == 0
                        expect(page.locator('[data-dialogue-next]')).to_be_disabled()
                        # Risk choices intentionally end the dialogue; dedicated tests below cover that path.
                        risk_choices = page.evaluate("([i,j]) => chapterDialogues[i].risk.filter(r=>r[0]===j).map(r=>r[1])", [i,j])
                        for k in range(5):
                            if k in risk_choices:
                                continue
                            page.locator('[data-dialogue-choice]').nth(k).click()
                            check_dialogue_feedback(i, j, k)
                        page.locator('[data-dialogue-choice]').first.click()
                        check_dialogue_feedback(i, j, 0)
                        expect(page.locator('[data-dialogue-next]')).to_be_enabled()
                        page.locator('[data-dialogue-next]').click()
                    expect(page.locator('[data-dialogue-result]')).to_contain_text("Твой общий разбор")
                    assert len(stored()["drafts"][f"dialogue:{i}"]["answers"]) == 3
                    assert page.evaluate(f"chapterCompleted({i})")
                    fit()
                    for j in range(10):
                        assert page.locator(f'[data-task-result="{i}-{j}"]').count() == 5
                        assert page.locator(f'[data-own-key="task:{i}-{j}"]').count() == 1
                        assert page.locator(f'[data-task-review="{i}-{j}"]').count() == 1
                        assert page.locator(f'[data-task="{i}-{j}"]').count() == 0
                    if i == 0:
                        card = page.locator('[data-task-card="0-0"]')
                        card.locator("summary").click()
                        expect(page.locator("textarea[data-task-note]")).to_have_count(0)
                        check_intro(card.locator("[data-task-question]"))
                        expect(card.locator("[data-task-result]")).to_have_count(5)
                        field = card.locator('[data-own-key="task:0-0"]')
                        send = card.locator('[data-task-review="0-0"]')
                        expect(send).to_be_hidden()
                        card.locator('[data-task-result]').first.click()
                        assert page.evaluate("taskDone('0-0')")
                        field.fill("Учебный собственный ответ")
                        assert not page.evaluate("taskDone('0-0')")
                        expect(send).to_be_visible()
                        send.click()
                        expect(card.locator('[data-task-review-status]')).to_contain_text("пока недоступны")
                        assert not page.evaluate("taskDone('0-0')")
                        card.locator('[data-task-result]').first.click()
                        assert page.evaluate("taskDone('0-0')")
                        expect(send).to_be_hidden()
                    page.evaluate(f"chapter={i};caseId=0;selected=-1;go('exercise')")
                    check_intro(page.locator(".dialogue > .eyebrow + p"))
                    assert page.locator('[data-action="option"]').count() == 5
                    page.locator('[data-action="option"]').nth(4).click()
                    assert page.locator('[data-case-feedback]').is_visible()
                    assert page.locator('[data-written-target="follow-answer"]').count() == 5
                nav("Твой путь")
                expect(page.get_by_text("Самоанализ завершён: 12/12", exact=True)).to_be_visible()
                expect(page.locator("[data-route-tasks]")).to_have_text("1 / 120")
                expect(page.locator("[data-current-learning-step]")).to_have_count(0)
                expect(page.locator("[data-chapter-status-list] h2")).to_have_text("Главы курса")
                expect(page.locator("[data-chapter-status-list] .card")).to_have_count(12)
                expect(page.get_by_role("button", name="Продолжить обучение", exact=True)).to_have_count(0)
                assert page.locator("[data-learning-phase]").count() == 0
                # Case completion retains a flag only, never the chosen answers or analyses.
                page.evaluate("chapter=0;caseId=0;selected=-1;go('exercise')")
                page.locator('[data-action="option"]').first.click()
                assert page.locator('[data-action="case-save"]').count() == 0
                page.locator('[data-written-target="follow-answer"]').first.click()
                expect(page.locator('[data-case-result]')).to_contain_text("Рекомендация")
                assert stored()["cases"]["0-0"] is True
                assert not any(r["key"] == "case:0-0" for r in stored()["analysisLog"])
                page.locator('#follow-answer').fill("Собственное учебное наблюдение")
                assert not page.evaluate("JSON.stringify(localStorage).includes('Собственное учебное наблюдение')")
                assert not any(k.startswith(("case:", "follow:", "own:case:", "own:follow:")) for k in stored()["drafts"])
                nav("Твой портрет")
                expect(report).not_to_contain_text("Собственное учебное наблюдение")
                page.reload()
                page.evaluate("chapter=0;caseId=0;selected=-1;go('exercise')")
                expect(page.locator('[data-own-key="case:0-0"]')).to_have_value("")
                expect(page.locator('#follow-answer')).to_have_value("")
                assert stored()["cases"]["0-0"] is True
                # 9. Chapter 2: fixed options, enlarged feedback, safety, saved portrait.
                page.evaluate("chapter=1;go('lesson')")
                page.locator('[data-dialogue-edit]').click()
                page.locator('[data-dialogue-choice]').nth(2).click()
                page.locator('[data-dialogue-next]').click()
                expect(page.locator('#chapter-dialogue')).to_contain_text("Приватность и конфиденциальность")
                assert page.locator('#dialogue-own').count() == 0
                expect(page.locator('[data-dialogue-next]')).to_be_disabled()
                page.locator('[data-dialogue-choice]').nth(0).click()
                expect(page.locator('[data-dialogue-feedback]')).to_have_css("font-size", "19px")
                page.locator('[data-dialogue-next]').click()
                page.locator('[data-dialogue-choice]').nth(0).click()
                page.locator('[data-dialogue-next]').click()
                expect(page.locator('[data-dialogue-result]')).to_contain_text("Твой общий разбор")
                expect(page.locator('[data-dialogue-result]')).not_to_contain_text("Разбор относится к выбранным готовым ответам.")
                nav("Твой портрет")
                page.evaluate("chapter=1;go('lesson')")
                page.locator('[data-dialogue-edit]').click()
                page.locator('[data-dialogue-next]').click()
                page.locator('[data-dialogue-choice]').nth(4).click()
                expect(page.locator('[data-dialogue-result]')).to_contain_text("Сначала безопасность")
                assert page.locator('[data-dialogue-task]').count() == 0
                nav("Твой портрет")
                expect(report).not_to_contain_text("Условия выбора требуют внимания")
                assert report.locator('[data-portrait-task]').count() == 0
                page.reload()
                page.evaluate("chapter=1;go('lesson')")
                expect(page.locator('[data-dialogue-result]')).to_contain_text("Сначала безопасность")
                page.evaluate("chapter=0;caseId=0;selected=4;go('exercise')")
                own = page.locator('[data-own-key="case:0-0"]')
                expect(own).to_be_visible()
                expect(own).to_have_attribute("placeholder", "Если хотите получить авторский разбор - напишите свой ответ здесь")
                own.fill("Учебный собственный ответ")
                assert "own:case:0-0" not in stored()["drafts"]
                assert "case:0-0" not in stored()["drafts"]
                assert page.locator("[data-case-feedback]").is_hidden()
                page.locator('[data-action="option"]').first.click()
                assert "own:case:0-0" not in stored()["drafts"]
                nav("Твой портрет")
                assert page.locator('[data-own-key^="survey:"]').count() == 0
                assert page.locator('[data-written-target^="map-"]').count() == 35
                assert page.locator('input[name="map-q0"]').count() == 5
                assert page.locator('input[name="map-q1"]').count() == 0
                for i in (0, 2):
                    page.evaluate(f"mode={i};go('mode')")
                    assert page.locator("#guide-unsafe").count() == 0
                    assert page.locator('[data-written-target^="guide-"]').count() == 30
                    for j in range(2):
                        assert page.locator(f'input[name="guide-q{j}"]').count() == 5
                    assert page.locator(f'[data-own-key^="guide:{i}:"]').count() == 2
                nav("Главная")
                expect(page.locator('.nav [data-v="journal"]')).to_have_count(0)
                expect(page.locator('[data-v="journal"]')).to_have_count(0)
                expect(page.locator("#app")).not_to_contain_text("Дневник личных границ")
                # Remove legacy journal notes while retaining unrelated course progress.
                page.evaluate("""() => {
                    state.journal=[{text:['Старая дневниковая запись']}];
                    state.drafts.journal={j1:'Старый дневниковый черновик'};
                    state.drafts['task:0-0']={choice:0};
                    save();
                }""")
                page.reload()
                assert page.evaluate("!('journal' in state) && !('journal' in state.drafts)")
                assert page.evaluate("state.drafts['task:0-0'].choice===0")
                assert page.evaluate("!JSON.stringify(localStorage).includes('Старая дневниковая запись')")
                expect(page.locator('.nav [data-v="journal"]')).to_have_count(0)
                # Consultation is a persistent native menu item, even before activation.
                consultation = page.locator('.nav button[data-v="consultation"]')
                expect(consultation).to_have_count(1)
                expect(consultation).to_have_text("☏Он-лайн консультация")
                consultation.click()
                expect(page.locator("h1.page")).to_have_text("Бесплатная онлайн-консультация")
                expect(page.locator("#consult-status")).to_have_text("Запись пока не открыта.")
                preview = page.locator("#consultation-mail")
                expect(preview).to_contain_text("Консультация длится 30 минут, в удобное для вас время, бесплатно.")
                expect(preview.locator('input[name="first_name"]')).to_have_attribute("required","")
                expect(preview.locator('input[name="last_name"]')).to_have_attribute("required","")
                expect(preview.locator('input[type="tel"]')).to_be_visible()
                expect(preview.locator("[data-phone-prefix]")).to_have_text("+7")
                expect(preview.locator('input[type="tel"]')).to_have_value("")
                expect(preview.locator("select")).to_be_visible()
                assert preview.locator("select option").evaluate_all("(options) => options.map(o => o.value)") == ["", "telegram", "whatsapp", "max"]
                expect(preview.locator('textarea[name="reason"]')).to_be_visible()
                expect(preview.locator('textarea[name="reason"]')).to_have_attribute("required","")
                assert preview.locator('input[type="datetime-local"]').count() == 0
                expect(preview.get_by_role("button", name="Отправить заявку")).to_be_disabled()
                fit()
                # Simulated mail service: never send actual contact data.
                sent = []
                def mail_mock(route):
                    if route.request.method == "POST":
                        sent.append(route.request.post_data_json)
                        route.fulfill(json={"sent":True})
                    else:
                        route.fulfill(json={"available":True,"privacy_url":"https://example.invalid/privacy"})
                page.route("**/api/v2/consultation-mail", mail_mock)
                nav("Главная")
                consultation.click()
                expect(preview.get_by_role("button", name="Отправить заявку")).to_be_enabled()
                preview.locator('input[name="first_name"]').fill("Тест")
                preview.locator('input[name="last_name"]').fill("Примеров")
                preview.locator('input[type="tel"]').fill("+7 (000) 000-00-00")
                expect(preview.locator('input[type="tel"]')).to_have_value("0000000000")
                expect(preview.locator("[data-phone-prefix]")).to_have_text("+7")
                preview.locator("select").select_option("telegram")
                preview.locator('textarea[name="reason"]').fill("Учебный пример обращения")
                preview.locator('input[type="checkbox"]').check()
                preview.get_by_role("button", name="Отправить заявку").click()
                expect(page.locator("#consult-status")).to_contain_text("Заявка отправлена")
                assert sent == [{"first_name":"Тест","last_name":"Примеров","phone":"+70000000000","messenger":"telegram","reason":"Учебный пример обращения","consent":True}]
                page.unroute("**/api/v2/consultation-mail",mail_mock)
                nav("Главная")
                expect(consultation).to_have_count(1)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2")
                # Verify every individually authored follow-up and all 600 review pairs in the rendered UI.
                audit = page.evaluate("""() => {
                    let checked=0;
                    for(let i=0;i<chapters.length;i++){
                        for(let j=0;j<chapters[i].cases.length;j++){
                            chapter=i;caseId=j;selected=0;
                            const f=chapters[i].cases[j].followUp;
                            if(!f || f.choices.length!==5) throw Error('missing follow-up '+i+'-'+j);
                            const key='own:follow:'+i+'-'+j;
                            delete state.drafts[key];
                            go('exercise');
                            const panel=document.querySelector('[data-case-follow]');
                            const labels=[...panel.querySelectorAll('[data-written-target="follow-answer"]')].map(e=>e.dataset.writtenValue);
                            if(!panel.textContent.includes(f.question) || JSON.stringify(labels)!==JSON.stringify(f.choices.map(x=>x.label))) throw Error('follow-up question/options mismatch '+i+'-'+j);
                            if(panel.querySelector('[data-action="case-save"]')) throw Error('premature save '+i+'-'+j);
                            for(const choice of f.choices){
                                const textarea=panel.querySelector('#follow-answer');
                                textarea.value=choice.label;
                                textarea.dispatchEvent(new Event('input',{bubbles:true}));
                                const result=panel.querySelector('[data-case-result]');
                                if(!result.textContent.includes(choice.comment)||!result.textContent.includes(choice.next)) throw Error('review mismatch '+i+'-'+j);
                                checked++;
                            }
                            if(document.documentElement.scrollWidth>innerWidth+2) throw Error('case horizontal overflow '+i+'-'+j);
                        }
                    }
                    return checked;
                }""")
                assert audit == 600
                print(f"PASS: all 120 follow-up questions and 600 individual reviews at {width}x{height}")
                print(f"PASS: chapter question surfaces and custom answer interaction; map and guides; journal removed at {width}x{height}")
                assert not errors, errors
                print(f"PASS: seven synthetic profile paths, Chromium {width}x{height}, no page errors or document overflow")
                context.close()
            browser.close()
    finally:
        server.shutdown()


if __name__ == "__main__":
    run()
