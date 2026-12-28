import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

from scripts.m4_eval import context_probe as probe
from scripts.m4_eval.embedding_probe import compare
from scripts.m4_eval.role_probe import fresh_cohort, prior_cohorts
from scripts.m4_eval.semantic_classifier import Classifier
from tests.test_m4_semantic_classifier import ROOT, board_for, cohorts, stress_cases


class SemanticSentence(unittest.TestCase):
    def test_balanced_fit_and_whole_source_scoring(self):
        embedding = Mock()
        embedding.dimension.return_value = 2
        training = {source: [1.0, float(target)] for target, sources in probe.TRAIN.items()
                    for source in sources}
        self.assertEqual(len(probe.TRAIN[-1]), len(probe.TRAIN[1]))
        self.assertEqual(len(training), sum(map(len, probe.TRAIN.values())))
        source = '  Could you draw "A and B"? Then stop.  '
        vectors = {**training, source: [4.0, 4.0], 'clear': [2.0, -2.0], 'zero': [0.0, 0.0]}
        embedding.vectorForString_.side_effect = vectors.get
        model = probe.SentenceRisk(embedding)
        embedding.vectorForString_.reset_mock()
        score = model.score(source)
        self.assertGreater(score, probe.RISK_CUTOFF)
        self.assertEqual(model.score(source), score)
        embedding.vectorForString_.assert_called_once_with(source)
        self.assertLess(model.score('clear'), probe.RISK_CUTOFF)
        self.assertIsNone(model.score('missing'))
        self.assertIsNone(model.score('zero'))

    def test_veto_preserves_baseline_roles_and_board(self):
        board = board_for(False)
        source = 'Connect CPU to RAM'
        correct = ['CONNECT CPU -> RAM']
        reversed_ops = ['CONNECT RAM -> CPU']
        baseline = Classifier()
        risk = Mock()
        candidate = probe.ContextVeto(baseline, risk)
        before = (board.snapshot(), list(board.history), list(board.redo_history))
        self.assertEqual(candidate.assess(board, source, reversed_ops), ('clarify', 'baseline', None))
        risk.score.assert_not_called()
        for score, decision, cause in ((-1.0, 'allow', 'below-cutoff'),
                                       (probe.RISK_CUTOFF, 'clarify', 'risk'),
                                       (None, 'clarify', 'coverage')):
            with self.subTest(score=score):
                risk.score.return_value = score
                self.assertEqual(candidate.assess(board, source, correct), (decision, cause, score))
                risk.score.assert_called_with(source)
        self.assertEqual(before, (board.snapshot(), board.history, board.redo_history))

    def test_training_sources_are_disjoint_from_all_public_cohorts(self):
        name, cases = probe.context_cohort(ROOT)
        self.assertEqual(name, 'context-fresh')
        self.assertEqual(sum(clear for _, _, clear, _ in cases), 21)
        self.assertEqual(len(cases), 81)
        probe.check_disjoint([*prior_cohorts(ROOT, cohorts, stress_cases), fresh_cohort(ROOT), (name, cases)])
        overlap = probe.TRAIN[-1][0].swapcase()
        with self.assertRaisesRegex(ValueError, 'overlaps evaluation cohort'):
            probe.check_disjoint([('overlap', [(' ' + overlap, [], False, False)])])

    def test_cli_strict_rejects_each_failure_independently(self):
        source = 'Connect CPU to RAM'
        ops = ['CONNECT CPU -> RAM']
        baseline = Classifier()
        risk = Mock()
        candidate = probe.ContextVeto(baseline, risk)
        for score, clear, expected in ((1.0, True, 1), (-1.0, False, 1), (-1.0, True, 0)):
            with self.subTest(score=score, clear=clear):
                risk.score.return_value = score
                report = compare(baseline, candidate, [('check', [(source, ops, clear, False)])], board_for)
                with patch.object(probe, 'run_comparison', return_value=(report, {'check': []}, 1, 2)):
                    with redirect_stdout(io.StringIO()):
                        self.assertEqual(probe.main(['--strict']), expected)
                        self.assertEqual(probe.main([]), 0)
