"""Layer-local: counted second operations may not disappear into display text."""
import json
import unittest

from drawvoice.board import Board, Rejected
from drawvoice.experiment_d import compile_reply


class QuantityBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.board = Board()
        for name in ('Source', 'Sink'):
            _, transaction = self.compile(f'Draw a box named {name}', f'BOX {name}')
            self.board.apply(transaction)

    def compile(self, text, command):
        return compile_reply(text, json.dumps({'command': command}), self.board)

    def test_counted_operation_never_becomes_a_box_name_or_new_arrow_caption(self):
        cases = (
            ('Draw a box named Workshop build 12 rectangles',
             'BOX Workshop build 12 rectangles', 'BOX Workshop'),
            ('Draw a box named Atrium create four boxes',
             'BOX Atrium create four boxes', 'BOX Atrium'),
            ('Draw a box named Alder sketch seven rectangles',
             'BOX Alder sketch seven rectangles', 'BOX Alder'),
            ('Draw a box named Archive create twenty-one copies',
             'BOX Archive create twenty-one copies', 'BOX Archive'),
            ('Connect Source to Sink labeled Traffic draw three boxes',
             'CONNECT Source -> Sink : Traffic draw three boxes',
             'CONNECT Source -> Sink : Traffic'),
        )
        before = self.board.snapshot()
        history = list(self.board.history)
        for text, *commands in cases:
            for command in commands:
                with self.subTest(text=text, command=command), self.assertRaises(Rejected):
                    self.compile(text, command)
        self.assertEqual(self.board.snapshot(), before)
        self.assertEqual(self.board.history, history)

    def test_existing_caption_also_cannot_hide_a_counted_operation(self):
        _, new_arrow = self.compile('Connect Source to Sink', 'CONNECT Source -> Sink')
        self.board.apply(new_arrow)
        before = self.board.snapshot()
        for punctuated in ('', '.'):
            for label in ('Nightly add 4 boxes', 'Nightly'):
                with self.subTest(punctuated=punctuated, label=label), self.assertRaises(Rejected):
                    self.compile('Label the arrow from Source to Sink as Nightly add 4 boxes'+punctuated,
                                 f'RELABEL Source -> Sink : {label}')
        _, staged = self.compile('Label the arrow from Source to Sink as "Nightly add 4 boxes"',
                                 'RELABEL Source -> Sink : Nightly add 4 boxes')
        self.assertEqual(staged['ops'], [{'op': 'label', 'id':'e1', 'value':'Nightly add 4 boxes'}])
        self.assertEqual(self.board.snapshot(), before)

    def test_count_forms_cover_the_existing_role_inventory_consistently(self):
        for counted in (
            '7 boxes', 'two rectangles', '3 stacks', '6 arrows',
            'two edges', '1 link', '4 connectors', 'eight captions',
            'twenty three labels', '9 boards',
        ):
            text=f'Draw a box named Report move {counted}'
            with self.subTest(counted=counted), self.assertRaises(Rejected):
                self.compile(text, f'BOX Report move {counted}')

    def test_numbers_by_themselves_do_not_remove_a_literal(self):
        for phrase, label in (
            ('Draw a box named Tier 2 Gateway', 'Tier 2 Gateway'),
            ('Draw a box named Three Boxes', 'Three Boxes'),
            ('Draw a box named Create Four Boxes', 'Create Four Boxes'),
            ('Draw a box named "Workshop build 12 rectangles"', 'Workshop build 12 rectangles'),
        ):
            with self.subTest(phrase=phrase):
                _, staged = self.compile(phrase, f'BOX {label}')
                self.assertEqual(len(staged['ops']), 1)
                self.assertEqual(staged['ops'][0]['label'], label)
        for value in ('HTTP 3', 'Three Boxes'):
            with self.subTest(value=value):
                _, staged = self.compile(f'Connect Source to Sink labeled {value}',
                                         f'CONNECT Source -> Sink : {value}')
                self.assertEqual(len(staged['ops']), 1)
                self.assertEqual(staged['ops'][0]['label'], value)
