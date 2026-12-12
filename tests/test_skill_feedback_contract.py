"""Check the operator instructions shipped with the GEPA skills, without inference."""

import pytest

from gepa_engine.install import skill_source


def section(title):
    checks = skill_source('preflight-gepa-experiment') / 'checks.md'
    text = checks.read_text(encoding='utf-8')
    heading = f'## {title}\n'
    assert heading in text
    return ' '.join(text.split(heading, 1)[1].split('\n## ', 1)[0].split())


def test_preflight_checks_the_final_request_after_clipping():
    feedback = section('Entrega al proponente')
    for signal in (
        'solicitud final', 'componente', 'objetivo', 'entrada', 'esperado',
        'salida', 'criterio', 'paso', 'herramienta', 'latencia', 'recorte',
        'salida 235', '100 a 200', 'mismo fallo', 'diferencia al final', 'indeterminado',
        '`train`', '`val`', '`test`', 'Excluye datos privados', 'razonamiento interno',
    ):
        assert signal in feedback, signal


@pytest.mark.parametrize('skill', [
    'setup-gepa', 'prepare-gepa-experiment', 'preflight-gepa-experiment',
    'optimize-with-gepa', 'review-gepa-results',
])
def test_every_entry_point_reaches_the_same_feedback_check(skill):
    entry = skill_source(skill) / 'SKILL.md'
    target = 'checks.md'
    if skill != 'preflight-gepa-experiment':
        target = '../preflight-gepa-experiment/checks.md'
    assert f']({target}#entrega-al-proponente)' in entry.read_text(encoding='utf-8')
    assert (entry.parent / target).samefile(skill_source('preflight-gepa-experiment') / 'checks.md')


def test_prepare_distinguishes_optional_citations_and_unknown_support():
    prepare = (skill_source('prepare-gepa-experiment') / 'SKILL.md').read_text(encoding='utf-8')
    assert 'citas opcionales, su ausencia no penaliza' in prepare
    assert 'respaldo indeterminado' in prepare


def test_variability_check_is_available_before_spending_and_during_review():
    comparison = section('Variabilidad')
    for signal in (
        'reutiliza la línea base', 'mismo artefacto', 'dispersión',
        'puede cambiar la decisión', 'control pareado mínimo',
        'presupuesto autorizado', 'atribución indeterminada', 'sin tocar la prueba reservada',
    ):
        assert signal in comparison, signal
    for skill in ('preflight-gepa-experiment', 'optimize-with-gepa', 'review-gepa-results'):
        entry = (skill_source(skill) / 'SKILL.md').read_text(encoding='utf-8')
        assert 'checks.md#variabilidad)' in entry
