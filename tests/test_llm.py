"""Tests del adaptador LLM (README §4.6) y del scoring de evals/tag_adherence.

Usa un servidor HTTP local falso que emite SSE como ollama / llama.cpp server.
Ejecutar desde la raíz del repo:  python -m unittest discover -s tests
"""
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from monika.emotion import EmotionEvent, Repertoire  # noqa: E402
from monika.llm import (  # noqa: E402
    ChatClient, LLMConfig, ThinkFilter, build_system_prompt, format_user_message,
)

spec = importlib.util.spec_from_file_location('tag_eval', ROOT / 'evals' / 'tag_adherence' / 'run.py')
tag_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tag_eval)


class FakeLLM(BaseHTTPRequestHandler):
    pieces = []          # fragmentos que se mandan como deltas
    last_body = None

    def do_POST(self):
        FakeLLM.last_body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        self.wfile.write(b': keep-alive\n\n')
        self.wfile.write(b'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n')
        self.wfile.write(b'data: {"choices":[{"delta":{"reasoning_content":"pensando"}}]}\n\n')
        for p in FakeLLM.pieces:
            chunk = {'choices': [{'delta': {'content': p}}]}
            self.wfile.write(f'data: {json.dumps(chunk)}\n\n'.encode())
        self.wfile.write(b'data: [DONE]\n\n')

    def log_message(self, *a):
        pass


class ServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(('127.0.0.1', 0), FakeLLM)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.cfg = LLMConfig(base_url=f'http://127.0.0.1:{cls.server.server_port}/v1',
                            model='fake', persona='Eres MONIKA.', extra={'think': False})

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()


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


class TestClient(ServerCase):
    def test_streams_content_without_think_or_reasoning(self):
        FakeLLM.pieces = ['<thi', 'nk>x</think>', '<joy>', ' Hola', ' mundo.']
        out = list(ChatClient(self.cfg).stream([{'role': 'user', 'content': 'hola'}]))
        self.assertEqual(''.join(out), '<joy> Hola mundo.')
        body = FakeLLM.last_body
        self.assertTrue(body['stream'])
        self.assertEqual(body['model'], 'fake')
        self.assertFalse(body['think'])                 # campos extra pasan al request

    def test_requires_model(self):
        with self.assertRaises(ValueError):
            ChatClient(LLMConfig(base_url='http://x', model=''))

    def test_config_env_overrides(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'llm.json'
            path.write_text(json.dumps({'_comment': 'x', 'base_url': 'http://a/v1', 'model': 'm1'}))
            with mock.patch.dict(os.environ, {'MONIKA_LLM_MODEL': 'm2', 'MONIKA_LLM_URL': 'http://b/v1'}):
                cfg = LLMConfig.load(path)
        self.assertEqual((cfg.model, cfg.base_url), ('m2', 'http://b/v1'))

    def test_project_config_loads(self):
        self.assertTrue(LLMConfig.load().base_url.endswith('/v1'))


class TestPrompt(unittest.TestCase):
    def test_user_emotion_gate(self):
        ev = lambda e, c: EmotionEvent(e, c, 'user_text')
        self.assertEqual(format_user_message('hola'), 'hola')
        self.assertEqual(format_user_message('hola', ev('sadness', 0.5)), 'hola')
        self.assertEqual(format_user_message('hola', ev('neutral', 0.99)), 'hola')
        self.assertEqual(format_user_message('hola', ev('sadness', 0.812)),
                         '[emoción del usuario: sadness (0.81)]\nhola')

    def test_system_prompt_has_persona_and_repertoire(self):
        text = build_system_prompt('Eres MONIKA.', Repertoire.load())
        self.assertTrue(text.startswith('Eres MONIKA.'))
        self.assertIn('- disgust:', text)


class TestTagEval(ServerCase):
    def test_end_to_end_scoring(self):
        FakeLLM.pieces = ['<think>ok</think>', '<jo', 'y> ¡Qué', ' bien! ', '<sadness:0.6>',
                          ' Pero te', ' extrañarán [love].']
        rep = Repertoire.load()
        sc = {'id': 't', 'lang': 'es', 'kind': 'mixed', 'user': 'x', 'plausible': ['joy'],
              'user_emotion': {'emotion': 'joy', 'confidence': 0.9}}
        r = tag_eval.run_scenario(ChatClient(self.cfg), rep, 'sys', sc, tag_eval.pseudo_tag_re(rep))
        self.assertTrue(r['starts_with_tag'])
        self.assertEqual(r['emotions'], ['joy', 'sadness'])
        self.assertEqual((r['n_tags'], r['n_valid_tags'], r['n_emotion_changes']), (2, 2, 1))
        self.assertEqual(r['pseudo_tags'], ['[love]'])
        self.assertTrue(r['first_plausible'])
        self.assertIn('[emoción del usuario: joy (0.90)]', FakeLLM.last_body['messages'][1]['content'])
        self.assertIsNotNone(r['first_event_ms'])

    def test_scoring_flags_bad_format(self):
        rep = Repertoire.load()
        from monika.emotion import EmotionTagParser
        p = EmotionTagParser(rep)
        raw = 'Claro. <melancholy> *joy* hola'
        with self.assertLogs('monika.emotion.tag_parser', 'WARNING'):
            outs = p.feed(raw) + p.finish()
        r = tag_eval.score_response(raw, outs, rep, ['joy'], tag_eval.pseudo_tag_re(rep))
        self.assertFalse(r['starts_with_tag'])
        self.assertEqual(r['invalid_tags'], ['melancholy'])
        self.assertEqual(r['pseudo_tags'], ['*joy*'])
        self.assertFalse(r['first_plausible'])          # sin tag inicial → neutral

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
