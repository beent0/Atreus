"""Nothing moves for someone who asked the system for less motion (#47)."""

MOVING = """() => [...document.querySelectorAll('*')].flatMap(el => [null, '::before', '::after']
    .filter(pseudo => {
        const style = getComputedStyle(el, pseudo);
        return style.animationName !== 'none' || style.transitionDuration.split(', ').some(d => d !== '0s');
    })
    .map(pseudo => `${el.tagName}.${el.getAttribute('class')}${pseudo || ''}`))"""


def test_no_animation_or_transition(open_page):
    page = open_page(reduced_motion="reduce")
    page.click("#sidebar-quick-add-btn")
    assert page.evaluate(MOVING) == []


def test_motion_stays_otherwise(page):
    assert page.evaluate(MOVING) != []
