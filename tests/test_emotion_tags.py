"""Tests del Emotion Tag Parser, el repertorio y el prompt (README §4.5).

Ejecutar desde la raíz del repo:  python -m unittest discover -s tests
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from monika.emotion import (  # noqa: E402
    EmotionEvent, EmotionSpec, EmotionTagParser, Repertoire, Segment,
    build_emotion_instructions,
)


def rep():
    return Repertoire([
        EmotionSpec('neutral', 'tono neutro'),
        EmotionSpec('joy', 'alegría', aliases=('happy',)),
        EmotionSpec('curiosity', 'curiosidad'),
        EmotionSpec('sadness', 'tristeza'),
        EmotionSpec('optimism', 'ánimo'),
        EmotionSpec('pride', 'orgullo', enabled=False),
    ], default='neutral')


def run(text, chunk_size=1, parser=None):
    """Alimenta el texto en chunks del tamaño dado y devuelve todas las salidas."""
    p = parser or EmotionTagParser(rep())
    out = []
    for i in range(0, len(text), chunk_size):
        out += p.feed(text[i:i + chunk_size])
    return out + p.finish()


def summary(out):
    return [(('E', o.emotion, o.confidence) if isinstance(o, EmotionEvent)
             else ('S', o.text, o.emotion, o.intensity)) for o in out]


class TestTagParser(unittest.TestCase):
    def test_basic_stream_any_chunking(self):
        expected = [('E', 'joy', 1.0), ('S', '¡Hola!', 'joy', 1.0),
                    ('E', 'curiosity', 0.6), ('S', '¿Qué tal?', 'curiosity', 0.6)]
        text = '<joy> ¡Hola! <curiosity:0.6> ¿Qué tal?'
        for size in (1, 2, 3, 7, len(text)):
            with self.subTest(chunk_size=size):
                self.assertEqual(summary(run(text, size)), expected)

    def test_tag_split_across_tokens(self):
        p = EmotionTagParser(rep())
        out = p.feed('<jo') + p.feed('y> bien') + p.finish()
        self.assertEqual(summary(out), [('E', 'joy', 1.0), ('S', 'bien', 'joy', 1.0)])

    def test_no_tag_uses_default(self):
        self.assertEqual(summary(run('Hola.')),
                         [('E', 'neutral', 1.0), ('S', 'Hola.', 'neutral', 1.0)])

    def test_alias_and_case(self):
        self.assertEqual(summary(run('<HAPPY> sí'))[0], ('E', 'joy', 1.0))

    def test_unknown_and_disabled_tags_fall_back(self):
        p = EmotionTagParser(rep())
        with self.assertLogs('monika.emotion.tag_parser', 'WARNING'):
            out = run('<melancholy> a <pride> b', parser=p)
        self.assertEqual(p.unknown_tags, ['melancholy', 'pride'])
        self.assertEqual(summary(out), [('E', 'neutral', 1.0), ('S', 'a', 'neutral', 1.0),
                                        ('S', 'b', 'neutral', 1.0)])

    def test_literal_angle_brackets_and_decimals(self):
        out = run('<joy> Si x < 5 tarda 3.1 ms. Fin')
        self.assertEqual([o.text for o in out if isinstance(o, Segment)],
                         ['Si x < 5 tarda 3.1 ms.', 'Fin'])

    def test_sentence_split_keeps_single_event(self):
        out = summary(run('<joy> Uno. Dos! Tres'))
        self.assertEqual(out, [('E', 'joy', 1.0), ('S', 'Uno.', 'joy', 1.0),
                               ('S', 'Dos!', 'joy', 1.0), ('S', 'Tres', 'joy', 1.0)])

    def test_newline_splits(self):
        texts = [o.text for o in run('<joy> lista:\n- uno') if isinstance(o, Segment)]
        self.assertEqual(texts, ['lista:', '- uno'])

    def test_repeated_tag_does_not_reemit(self):
        events = [o for o in run('<joy> a <joy> b') if isinstance(o, EmotionEvent)]
        self.assertEqual(len(events), 1)

    def test_intensity_change_reemits_and_clamps(self):
        out = summary(run('<joy:1.7> a <joy:0.3> b <joy:abc> c'))
        self.assertEqual([o for o in out if o[0] == 'E'],
                         [('E', 'joy', 1.0), ('E', 'joy', 0.3), ('E', 'joy', 1.0)])

    def test_overlong_or_unterminated_capture_is_text(self):
        long = 'a' * 40
        texts = [o.text for o in run(f'<joy> <{long}> fin <jo') if isinstance(o, Segment)]
        self.assertEqual(texts, [f'<{long}> fin <jo'])

    def test_empty_brackets_are_text(self):
        texts = [o.text for o in run('<joy> a <> b') if isinstance(o, Segment)]
        self.assertEqual(texts, ['a <> b'])

    def test_state_resets_between_turns(self):
        p = EmotionTagParser(rep())
        run('<sadness> triste', parser=p)
        self.assertEqual(summary(run('hola', parser=p))[0], ('E', 'neutral', 1.0))

    def test_callbacks_and_event_before_text(self):
        p = EmotionTagParser(rep())
        order = []
        p.on_emotion(lambda e: order.append(('E', e.emotion, e.source)))
        p.on_segment(lambda s: order.append(('S', s.text)))
        run('<joy> hola', parser=p)
        self.assertEqual(order, [('E', 'joy', 'assistant_tag'), ('S', 'hola')])


class TestRepertoire(unittest.TestCase):
    def test_project_config_loads(self):
        r = Repertoire.load()
        self.assertEqual(r.default, 'neutral')
        self.assertEqual(len(r.names), 10)
        self.assertEqual(r.resolve('Happy'), 'joy')
        self.assertIsNone(r.resolve('melancholy'))

    def test_default_must_be_enabled(self):
        bad = {'default': 'joy', 'emotions': {
            'joy': {'description': 'x', 'enabled': False},
            'neutral': {'description': 'y'}}}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'emotions.json'
            path.write_text(json.dumps(bad), encoding='utf-8')
            with self.assertRaises(ValueError):
                Repertoire.load(path)

    def test_duplicate_alias_rejected(self):
        with self.assertRaises(ValueError):
            Repertoire([EmotionSpec('a', 'x', aliases=('z',)),
                        EmotionSpec('b', 'y', aliases=('z',))], default='a')


class TestPrompt(unittest.TestCase):
    def test_lists_only_enabled_emotions_with_examples(self):
        text = build_emotion_instructions(rep())
        for name in ('neutral', 'joy', 'curiosity', 'sadness', 'optimism'):
            self.assertIn(f'- {name}:', text)
        self.assertNotIn('pride', text)
        self.assertIn('<joy> ¡Claro', text)
        self.assertIn('<neutral>', text)

    def test_examples_parse_cleanly(self):
        r = rep()
        p = EmotionTagParser(r)
        for line in build_emotion_instructions(r).splitlines():
            if line.startswith('- <'):
                run(line[2:], parser=p)
        self.assertEqual(p.unknown_tags, [])


if __name__ == '__main__':
    unittest.main()
