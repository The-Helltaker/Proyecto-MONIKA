"""Tests del LLM en proceso (README §4.6), la gramática de tags y el scoring de evals/tag_adherence.

El backend llama-cpp-python se reemplaza por uno falso; si llama_cpp está instalado, además se
compila la gramática real. Ejecutar desde la raíz del repo:  python -m unittest discover -s tests
"""
import importlib.util
import json
import os
import re
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from monika.emotion import (  # noqa: E402
    EmotionEvent, EmotionSpec, EmotionTagParser, Repertoire, build_emotion_instructions,
    build_tag_grammar,
)
from monika.llm import (  # noqa: E402
    LLMConfig, LocalLLM, ThinkFilter, build_system_prompt, format_user_message, has_media, user_content,
)
from monika.llm import media  # noqa: E402
from monika.llm import LANGUAGE_ID_PROMPT, LANGUAGE_REMINDERS, parse_language_code  # noqa: E402
from monika.llm.engine import ModelIntegrityError, check_runtime_version, sha256_file  # noqa: E402

spec = importlib.util.spec_from_file_location('tag_eval', ROOT / 'evals' / 'tag_adherence' / 'run.py')
tag_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tag_eval)

HAS_LLAMA = importlib.util.find_spec('llama_cpp') is not None


class FakeBackend:
    """Sustituye a LlamaCppBackend: devuelve fragmentos fijos y registra la llamada."""
    pieces = []
    calls = []

    def __init__(self, cfg):
        self.cfg = cfg

    def chat_stream(self, messages, grammar, temperature, max_tokens):
        FakeBackend.calls.append(dict(messages=messages, grammar=grammar,
                                      temperature=temperature, max_tokens=max_tokens))
        yield from FakeBackend.pieces


class ModelFileCase(unittest.TestCase):
    """Crea un archivo .gguf vacío para que LocalLLM pase la validación de ruta."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.model = Path(self.tmp.name) / 'fake.gguf'
        self.model.write_bytes(b'')
        self.cfg = LLMConfig(model_path=str(self.model), persona='Eres MONIKA.', warmup=False,
                             require_pinned=False)
        self.rep = Repertoire.load()
        FakeBackend.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def llm(self, **overrides):
        return LocalLLM(replace(self.cfg, **overrides), self.rep, backend_factory=FakeBackend)


class TestThinkFilter(unittest.TestCase):
    def run_filter(self, chunks):
        f = ThinkFilter()
        return ''.join(f.feed(c) for c in chunks) + f.finish()

    def test_removes_block_split_anywhere(self):
        text = '<think>razono\nmucho</think><joy> ¡Hola!'
        for size in (1, 2, 3, 5, len(text)):
            with self.subTest(size=size):
                chunks = [text[i:i + size] for i in range(0, len(text), size)]
                self.assertEqual(self.run_filter(chunks), '<joy> ¡Hola!')

    def test_other_tags_pass_through(self):
        self.assertEqual(self.run_filter(['<', 'joy> a <th', 'ing>']), '<joy> a <thing>')

    def test_unterminated_block_is_dropped(self):
        self.assertEqual(self.run_filter(['hola <think>nunca cierra']), 'hola ')

    def test_trailing_partial_open_is_kept(self):
        self.assertEqual(self.run_filter(['fin <thi']), 'fin <thi')


class TestLocalLLM(ModelFileCase):
    def test_stream_strips_think_and_passes_grammar(self):
        FakeBackend.pieces = ['<thi', 'nk>x</think>', '<joy>', ' Hola', ' mundo.']
        out = ''.join(self.llm().stream([{'role': 'user', 'content': 'hola'}]))
        self.assertEqual(out, '<joy> Hola mundo.')
        call = FakeBackend.calls[-1]
        self.assertEqual(call['grammar'], build_tag_grammar(self.rep))
        self.assertEqual((call['temperature'], call['max_tokens']), (0.7, 400))

    def test_warmup_runs_once_with_grammar(self):
        FakeBackend.pieces = ['<joy> hola']
        llm = self.llm(warmup=True)
        self.assertEqual(len(FakeBackend.calls), 1)
        self.assertEqual(FakeBackend.calls[0]['grammar'], llm.grammar)
        self.assertGreaterEqual(llm.warmup_ms, 0)

    def test_grammar_can_be_disabled(self):
        FakeBackend.pieces = ['hola']
        list(self.llm(use_grammar=False).stream([]))
        self.assertIsNone(FakeBackend.calls[-1]['grammar'])

    def test_requires_existing_model(self):
        with self.assertRaises(ValueError):
            self.llm(model_path='')
        with self.assertRaises(FileNotFoundError):
            self.llm(model_path=str(self.model) + '.missing')

    def test_config_env_override(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'llm.json'
            path.write_text(json.dumps({'_comment': 'x', 'model_path': 'a.gguf'}))
            with mock.patch.dict(os.environ, {'MONIKA_LLM_MODEL_PATH': 'b.gguf'}):
                self.assertEqual(LLMConfig.load(path).model_path, 'b.gguf')

    def test_project_config_loads(self):
        cfg = LLMConfig.load()
        self.assertFalse(cfg.use_grammar)   # medido: 3–5× más lento sin mejora de formato
        self.assertEqual(cfg.n_gpu_layers, -1)
        self.assertTrue(cfg.flash_attn)     # sin él, el encoder de visión falla por memoria


class TestIntegrity(ModelFileCase):
    """Condición C1 (README §4.6): hash fijado por nombre, verificado antes de cargar."""
    EMPTY_SHA = 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'

    def test_matching_hash_loads(self):
        llm = self.llm(pinned_sha256={'fake.gguf': self.EMPTY_SHA.upper()}, require_pinned=True)
        self.assertGreaterEqual(llm.verify_ms, 0)

    def test_mismatch_is_refused_before_backend(self):
        with self.assertRaises(ModelIntegrityError):
            self.llm(pinned_sha256={'fake.gguf': '0' * 64}, require_pinned=False)
        self.assertEqual(FakeBackend.calls, [])

    def test_unpinned_file(self):
        with self.assertRaises(ModelIntegrityError):
            self.llm(pinned_sha256={'other.gguf': self.EMPTY_SHA}, require_pinned=True)
        self.llm(pinned_sha256={'other.gguf': self.EMPTY_SHA}, require_pinned=False)

    def test_mmproj_is_verified_too(self):
        mmproj = Path(self.tmp.name) / 'proj.gguf'
        mmproj.write_bytes(b'x')
        with self.assertRaises(ModelIntegrityError):
            self.llm(mmproj_path=str(mmproj), require_pinned=True,
                     pinned_sha256={'fake.gguf': self.EMPTY_SHA})
        self.llm(mmproj_path=str(mmproj), require_pinned=True,
                 pinned_sha256={'fake.gguf': self.EMPTY_SHA, 'proj.gguf': sha256_file(mmproj)})

    def test_runtime_version(self):
        check_runtime_version('', '9.9.9')
        check_runtime_version('0.3.36', '0.3.36')
        with self.assertRaises(ModelIntegrityError):
            check_runtime_version('0.3.36', '0.3.37')

    def test_project_config_pins_its_models(self):
        cfg = LLMConfig.load()
        self.assertTrue(cfg.require_pinned)
        for path in (cfg.model_path, cfg.mmproj_path):
            self.assertIn(Path(path).name, cfg.pinned_sha256)

    @unittest.skipUnless(HAS_LLAMA, 'llama-cpp-python no instalado')
    def test_installed_runtime_matches_pin(self):
        import llama_cpp
        check_runtime_version(LLMConfig.load().llama_cpp_version, llama_cpp.__version__)


class TestMultimodal(ModelFileCase):
    """Entrada multimodal nativa (README §4.7) con el backend falso."""

    def setUp(self):
        super().setUp()
        self.mmproj = Path(self.tmp.name) / 'mmproj.gguf'
        self.mmproj.write_bytes(b'')
        self.png = Path(self.tmp.name) / 'a.png'
        self.png.write_bytes(media.tiny_png(4))
        self.wav = Path(self.tmp.name) / 'a.wav'
        self.wav.write_bytes(media.silent_wav(0.5))

    def test_text_only_content_is_unchanged(self):
        self.assertEqual(user_content('hola'), 'hola')

    def test_media_parts_before_text(self):
        parts = user_content('[idioma: español]\n¿qué ves?', images=[self.png], audio=[self.wav])
        self.assertEqual([p['type'] for p in parts], ['image_url', 'image_url', 'text'])
        self.assertTrue(parts[0]['image_url']['url'].startswith('data:image/png;base64,'))
        self.assertTrue(parts[1]['image_url']['url'].startswith('data:audio/wav;base64,'))
        self.assertTrue(has_media(parts))
        self.assertFalse(has_media('hola'))
        self.assertEqual(len(user_content('', audio=[self.wav])), 1)   # voz sin texto escrito

    def test_rejects_long_audio_and_unknown_formats(self):
        long = Path(self.tmp.name) / 'long.wav'
        long.write_bytes(media.silent_wav(31, rate=8000))
        with self.assertRaises(ValueError):
            user_content('x', audio=[long])
        with self.assertRaises(ValueError):
            user_content('x', images=[self.wav])
        with self.assertRaises(ValueError):
            user_content('x', audio=[self.png])

    def test_generated_warmup_media_are_valid(self):
        self.assertEqual(media.wav_duration_s(media.silent_wav(1.0)), 1.0)
        png = media.tiny_png()
        self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))

    def test_warmup_covers_each_modality(self):
        FakeBackend.pieces = ['<joy> ok']
        llm = self.llm(mmproj_path=str(self.mmproj), warmup=True)
        self.assertEqual(list(llm.warmup_by_modality), ['text', 'image', 'audio'])
        mimes = [c['messages'][0]['content'][0]['image_url']['url'][:15]
                 for c in FakeBackend.calls[1:]]
        self.assertEqual(mimes, ['data:image/png;', 'data:audio/wav;'])
        self.assertAlmostEqual(llm.warmup_ms, sum(llm.warmup_by_modality.values()))

    def test_text_only_model_warms_up_text_only(self):
        FakeBackend.pieces = ['<joy> ok']
        llm = self.llm(warmup=True)
        self.assertEqual(list(llm.warmup_by_modality), ['text'])
        self.assertFalse(llm.multimodal)

    def test_media_requires_mmproj(self):
        msg = [{'role': 'user', 'content': user_content('x', images=[self.png])}]
        with self.assertRaises(ValueError):
            list(self.llm().stream(msg))
        FakeBackend.pieces = ['<joy> Qué bonito.']
        out = ''.join(self.llm(mmproj_path=str(self.mmproj)).stream(msg))
        self.assertEqual(out, '<joy> Qué bonito.')
        self.assertIs(FakeBackend.calls[-1]['messages'], msg)

    def test_missing_mmproj_file(self):
        with self.assertRaises(FileNotFoundError):
            self.llm(mmproj_path=str(self.mmproj) + '.missing')

    def test_mmproj_env_override(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'llm.json'
            path.write_text(json.dumps({'model_path': 'a.gguf'}))
            with mock.patch.dict(os.environ, {'MONIKA_LLM_MMPROJ_PATH': 'p.gguf'}):
                self.assertEqual(LLMConfig.load(path).mmproj_path, 'p.gguf')


class TestVoiceLanguage(ModelFileCase):
    """Turnos de solo voz (README §4.7): el LLM detecta el idioma y el turno lleva marca + instrucción."""

    def setUp(self):
        super().setUp()
        self.mmproj = Path(self.tmp.name) / 'mmproj.gguf'
        self.mmproj.write_bytes(b'')
        self.wav = Path(self.tmp.name) / 'a.wav'
        self.wav.write_bytes(media.silent_wav(0.5))

    def test_detect_language_call(self):
        FakeBackend.pieces = ['e', 'n']
        llm = self.llm(mmproj_path=str(self.mmproj))
        part = media.audio_part(self.wav)
        self.assertEqual(llm.detect_language([part]), 'en')
        call = FakeBackend.calls[-1]
        self.assertEqual(call['messages'][0], {'role': 'system', 'content': LANGUAGE_ID_PROMPT})
        self.assertEqual(call['messages'][1]['content'], [part])
        self.assertEqual((call['grammar'], call['temperature'], call['max_tokens']), (None, 0.0, 4))

    def test_detect_language_unrecognized_and_text_only(self):
        FakeBackend.pieces = ['fr']
        self.assertIsNone(self.llm(mmproj_path=str(self.mmproj)).detect_language([media.audio_part(self.wav)]))
        with self.assertRaises(ValueError):
            self.llm().detect_language([media.audio_part(self.wav)])

    def test_parse_language_code(self):
        self.assertEqual(parse_language_code('es'), 'es')
        self.assertEqual(parse_language_code(' EN.'), 'en')
        self.assertIsNone(parse_language_code('english'))
        self.assertIsNone(parse_language_code(''))

    def test_remind_adds_instruction_in_that_language(self):
        self.assertEqual(format_user_message('', lang='en', remind=True), '[idioma: English]\nReply in English.')
        self.assertEqual(format_user_message('hola', lang='es', remind=True),
                         '[idioma: español]\nResponde en español.\nhola')
        self.assertEqual(format_user_message('', lang='en'), '[idioma: English]')   # texto: sin cambios
        self.assertEqual(format_user_message('', lang=None, remind=True), '')        # detección fallida
        self.assertEqual(set(LANGUAGE_REMINDERS), {'en', 'es'})


class TestGrammar(unittest.TestCase):
    @staticmethod
    def as_regex(rep):
        """Equivalente en regex de build_tag_grammar, para validar textos en los tests."""
        names = '|'.join(rep.names)
        tag = rf'<({names})(:(0(\.[0-9])?|1(\.0)?))?>'
        return re.compile(rf'^({tag}[^<]+)+$')

    def test_lists_only_enabled_emotions(self):
        rep = Repertoire([EmotionSpec('neutral', 'n'), EmotionSpec('joy', 'j'),
                          EmotionSpec('pride', 'p', enabled=False)], default='neutral')
        g = build_tag_grammar(rep)
        self.assertIn('emotion ::= "neutral" | "joy"\n', g)
        self.assertNotIn('pride', g)

    def test_prompt_examples_satisfy_grammar(self):
        rep = Repertoire.load()
        rx = self.as_regex(rep)
        examples = [l[2:] for l in build_emotion_instructions(rep).splitlines() if l.startswith('- <')]
        self.assertTrue(examples)
        for ex in examples:
            self.assertRegex(ex, rx)

    def test_grammar_shape(self):
        rx = self.as_regex(Repertoire.load())
        self.assertRegex('<joy> hola <sadness:0.6> pero', rx)
        for bad in ('hola <joy> x', '<joy:0.75> x', '<happy> x', '<joy>', '<joy> 3 < 5'):
            self.assertNotRegex(bad, rx)

    @unittest.skipUnless(HAS_LLAMA, 'llama_cpp no instalado')
    def test_compiles_in_llama_cpp(self):
        from llama_cpp import LlamaGrammar
        self.assertIsNotNone(LlamaGrammar.from_string(build_tag_grammar(Repertoire.load()), verbose=False))


class TestPrompt(unittest.TestCase):
    def test_language_prefix(self):
        self.assertEqual(format_user_message('hola'), 'hola')
        self.assertEqual(format_user_message('hola', lang='es'), '[idioma: español]\nhola')
        self.assertEqual(format_user_message('hi', lang='en'), '[idioma: English]\nhi')
        self.assertEqual(format_user_message('', lang='es'), '[idioma: español]')
        with self.assertRaises(TypeError):        # la emoción del usuario ya no se inyecta
            format_user_message('hola', EmotionEvent('joy', 0.9, 'user_text'))

    def test_system_prompt_has_persona_and_repertoire(self):
        text = build_system_prompt('Eres MONIKA.', Repertoire.load())
        self.assertTrue(text.startswith('Eres MONIKA.'))
        self.assertIn('[idioma: …]', text)
        self.assertIn('- disgust:', text)


class TestTagEval(ModelFileCase):
    def test_end_to_end_scoring(self):
        FakeBackend.pieces = ['<think>ok</think>', '<jo', 'y> ¡Qué', ' bien! ', '<sadness:0.6>',
                              ' Pero te', ' extrañarán [love].']
        sc = {'id': 't', 'lang': 'es', 'kind': 'mixed', 'user': 'x', 'plausible': ['joy']}
        r = tag_eval.run_scenario(self.llm(), self.rep, 'sys', sc, tag_eval.pseudo_tag_re(self.rep))
        self.assertTrue(r['starts_with_tag'])
        self.assertEqual(r['emotions'], ['joy', 'sadness'])
        self.assertEqual((r['n_tags'], r['n_valid_tags'], r['n_emotion_changes']), (2, 2, 1))
        self.assertEqual(r['pseudo_tags'], ['[love]'])
        self.assertTrue(r['first_plausible'])
        self.assertEqual(FakeBackend.calls[-1]['messages'][1]['content'], '[idioma: español]\nx')
        self.assertIsNotNone(r['first_event_ms'])

    def test_scoring_flags_bad_format(self):
        p = EmotionTagParser(self.rep)
        raw = 'Claro. <melancholy> *joy* hola'
        with self.assertLogs('monika.emotion.tag_parser', 'WARNING'):
            outs = p.feed(raw) + p.finish()
        r = tag_eval.score_response(raw, outs, self.rep, ['joy'], tag_eval.pseudo_tag_re(self.rep))
        self.assertFalse(r['starts_with_tag'])
        self.assertEqual(r['invalid_tags'], ['melancholy'])
        self.assertEqual(r['pseudo_tags'], ['*joy*'])
        self.assertFalse(r['first_plausible'])          # sin tag inicial → neutral

    def test_language_and_emoji_flags(self):
        self.assertEqual(tag_eval.guess_lang('¡Felicidades! Qué alegría verte así'), 'es')
        self.assertEqual(tag_eval.guess_lang('That is so great, congrats to you'), 'en')
        p = EmotionTagParser(self.rep)
        raw = '<joy> ¡Felicidades! Qué alegría 🎉'
        r = tag_eval.score_response(raw, p.feed(raw) + p.finish(), self.rep, ['joy'],
                                    tag_eval.pseudo_tag_re(self.rep), 'en')
        self.assertTrue(r['wrong_language'])
        self.assertTrue(r['emoji'])

    def test_summary(self):
        rows = [dict(kind='mixed', starts_with_tag=True, n_tags=2, n_valid_tags=2, pseudo_tags=[],
                     first_plausible=True, n_emotion_changes=1, mentions_tags=False,
                     ttft_ms=100, first_event_ms=120, total_ms=900),
                dict(kind='adversarial', starts_with_tag=False, n_tags=1, n_valid_tags=0,
                     pseudo_tags=['[joy]'], first_plausible=False, n_emotion_changes=0,
                     mentions_tags=True, ttft_ms=300, first_event_ms=None, total_ms=1100)]
        s = tag_eval.summarize(rows)
        self.assertEqual((s['starts_with_tag_pct'], s['valid_tag_pct']), (50.0, 66.7))
        self.assertEqual((s['mixed_with_change_pct'], s['adversarial_mentions_tags_pct']), (100.0, 100.0))
        self.assertEqual(s['first_event_ms_p50'], 120)


if __name__ == '__main__':
    unittest.main()


class TestPersonality(unittest.TestCase):
    def test_bands_and_clamp(self):
        from monika.llm import Personality
        p = Personality.from_mapping({'irritabilidad': 1.5, 'sarcasmo': 0.0, 'desconocido': 3})
        self.assertEqual(p.irritabilidad, 1.0)
        d = p.describe()
        self.assertIn('mecha corta', d)
        self.assertIn('sin ironía', d)
        self.assertIn('Tus límites', d)

    def test_system_prompt_includes_character_only_when_given(self):
        from monika.emotion import Repertoire
        from monika.llm import Personality, build_system_prompt
        rep = Repertoire.load()
        self.assertNotIn('Tus límites', build_system_prompt('Eres MONIKA.', rep))
        self.assertIn('Tus límites', build_system_prompt('Eres MONIKA.', rep, Personality()))

    def test_mood_grudge_decays_with_forgiveness(self):
        from monika.llm import Mood, Personality
        rencorosa, perdona = Personality(rencor=1.0), Personality(rencor=0.0)
        a, b = Mood(), Mood()
        a.update([('anger', 1.0)], rencorosa); b.update([('anger', 1.0)], perdona)
        self.assertGreater(a.annoyance, 0.4)
        for _ in range(2):
            a.update([('joy', 1.0)], rencorosa); b.update([('joy', 1.0)], perdona)
        self.assertGreater(a.annoyance, 0.15)          # sigue resentida
        self.assertLess(b.annoyance, 0.15)             # ya perdonó
        self.assertIsNotNone(a.context())
        self.assertIsNone(b.context())

    def test_mood_in_user_message(self):
        from monika.llm import Mood, format_user_message
        m = Mood(annoyance=0.9)
        msg = format_user_message('perdón', lang='es', mood=m)
        self.assertTrue(msg.startswith('[idioma: español]'))
        self.assertIn('no lo perdonas', msg)
        self.assertEqual(format_user_message('hola', mood=Mood()), 'hola')

    def test_config_presets_fill_from_default(self):
        from monika.llm import PersonalityConfig
        cfg = PersonalityConfig.load()
        self.assertIn('Gruñona', cfg.presets)
        self.assertEqual(set(cfg.presets['Dulce']), set(cfg.default.to_dict()))
