"""TTS local (README §4.8) con un cargador falso: no necesita las voces reales."""
import hashlib
import io
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from monika.llm import ModelIntegrityError  # noqa: E402
from monika.tts import LocalTTS, TTSConfig  # noqa: E402

try:
    import piper  # noqa: F401
    HAS_PIPER = True
except ImportError:
    HAS_PIPER = False


class FakeVoice:
    def __init__(self, path):
        self.path, self.calls = path, []

    def synthesize_wav(self, text, w, syn_config=None):
        self.calls.append((text, syn_config.length_scale))
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(22050)
        w.writeframes(b'\x00\x00' * 100)


class TestTTS(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.paths = {}
        for lang in ('es', 'en'):
            p = d / f'{lang}.onnx'
            p.write_bytes(lang.encode())
            self.paths[lang] = str(p)
        self.pins = {f'{l}.onnx': hashlib.sha256(l.encode()).hexdigest() for l in ('es', 'en')}

    def tearDown(self):
        self.tmp.cleanup()

    def tts(self, **kw):
        cfg = TTSConfig(**{'voices': self.paths, 'pinned_sha256': self.pins, **kw})
        return LocalTTS(cfg, loader=FakeVoice)

    def test_speed_maps_to_length_scale_with_limits(self):
        t = self.tts()
        self.assertEqual(t.length_scale({'speed': 1.0, 'pitch': 1.0}), 1.0)
        self.assertEqual(t.length_scale({'speed': 0.5}), round(1 / 0.7, 4))
        self.assertEqual(t.length_scale({'speed': 2}), round(1 / 1.4, 4))
        self.assertEqual(t.length_scale(None), 1.0)

    @unittest.skipUnless(HAS_PIPER, 'piper-tts no instalado')
    def test_synthesize_picks_voice_by_language(self):
        t = self.tts()
        wav = t.synthesize('hola', 'es', {'speed': 1.25})
        with wave.open(io.BytesIO(wav)) as w:
            self.assertEqual(w.getframerate(), 22050)
        self.assertEqual(t._voices['es'].calls, [('hola', 0.8)])
        t.synthesize('hi', 'fr')                     # idioma sin voz → default_lang
        self.assertEqual(t._voices['es'].calls[-1][0], 'hi')
        t.synthesize('hi', 'en')
        self.assertEqual(t._voices['en'].calls, [('hi', 1.0)])

    def test_voice_hash_is_verified(self):
        with self.assertRaises(ModelIntegrityError):
            self.tts(pinned_sha256={**self.pins, 'en.onnx': '0' * 64})
        with self.assertRaises(ModelIntegrityError):
            self.tts(pinned_sha256={'es.onnx': self.pins['es.onnx']})
        self.tts(pinned_sha256={}, require_pinned=False)

    def test_missing_voice_and_default(self):
        with self.assertRaises(FileNotFoundError):
            self.tts(voices={'es': self.paths['es'] + '.x'})
        with self.assertRaises(ValueError):
            self.tts(default_lang='fr')

    def test_project_config_pins_its_voices(self):
        cfg = TTSConfig.load()
        self.assertTrue(cfg.require_pinned)
        self.assertIn(cfg.default_lang, cfg.voices)
        for path in cfg.voices.values():
            self.assertIn(Path(path).name, cfg.pinned_sha256)


if __name__ == '__main__':
    unittest.main()
