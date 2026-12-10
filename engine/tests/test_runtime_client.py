#!/usr/bin/env python3
"""Exercise smoke-client prompts, help paging and quit recovery without sockets or sleeps."""
from collections import deque
import importlib.util
from pathlib import Path
import socket
import unittest
from unittest.mock import Mock, patch


spec = importlib.util.spec_from_file_location('runtime_smoke', Path(__file__).with_name('test_runtime.py'))
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class Clock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, duration):
        self.sleeps.append(duration)
        self.now += duration


class Connection:
    def __init__(self, clock, replies):
        self.clock = clock
        self.replies = deque(replies)
        self.incoming = deque()
        self.sent = []
        self.closed = False

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        self.sent.append(data)
        if self.replies:
            reply = self.replies.popleft()
            self.incoming.extend(reply if isinstance(reply, list) else [reply])

    def recv(self, size):
        if self.incoming:
            return self.incoming.popleft()
        self.clock.now += self.timeout
        raise socket.timeout()

    def close(self):
        self.closed = True


class QuitTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.process = Mock(returncode=None)
        self.process.poll.return_value = None
        monotonic = patch.object(runtime.time, 'monotonic', self.clock.monotonic)
        sleep = patch.object(runtime.time, 'sleep', self.clock.sleep)
        monotonic.start()
        sleep.start()
        self.addCleanup(monotonic.stop)
        self.addCleanup(sleep.stop)

    def client(self, replies, *, prompt_pattern=runtime.PROMPT):
        connection = Connection(self.clock, replies)
        return runtime.Client(connection, self.process, [], prompt_pattern=prompt_pattern), connection

    def test_immediate_goodbye(self):
        client, connection = self.client([b'Goodbye!\r\n'])
        client.quit()
        self.assertEqual(connection.sent, [b'quit\r\n'])
        self.assertTrue(connection.closed)
        self.assertEqual(self.clock.sleeps, [])

    def test_singular_cooldown_retries(self):
        client, connection = self.client([b'Please wait 1 more second.\n(10 H 10 M): ', b'Goodbye!'])
        client.quit()
        self.assertEqual(connection.sent, [b'quit\r\n'] * 2)
        self.assertEqual(self.clock.sleeps, [1.1])
        self.assertTrue(connection.closed)

    def test_new_character_twenty_second_cooldown(self):
        client, connection = self.client([b'Please wait 20 more seconds.\n(10 H 10 M): ', b'Goodbye!'])
        client.quit()
        self.assertEqual(self.clock.sleeps, [20.1])
        self.assertEqual(connection.sent, [b'quit\r\n'] * 2)

    def test_fragmented_cooldown_and_goodbye(self):
        client, connection = self.client([
            [b'Please wait 1', b' more second.', b'\r\n(10 H 10 M): '],
            [b'Good', b'bye!'],
        ])
        client.quit()
        self.assertEqual(self.clock.sleeps, [1.1])
        self.assertTrue(connection.closed)

    def test_repeated_cooldowns_share_one_deadline(self):
        client, connection = self.client([
            b'Please wait 20 more seconds.\n', b'Please wait 20 more seconds.\n',
            b'Please wait 5 more seconds.\n',
        ])
        with self.assertRaisesRegex(runtime.SmokeFailure, '45-second retry limit'):
            client.quit()
        self.assertEqual(connection.sent, [b'quit\r\n'] * 3)
        self.assertLess(self.clock.now, 45)
        self.assertFalse(connection.closed)

    def test_large_cooldown_is_rejected_without_sleep(self):
        client, connection = self.client([b'Please wait 999 more seconds.\n'])
        with self.assertRaisesRegex(runtime.SmokeFailure, '45-second retry limit'):
            client.quit()
        self.assertEqual(self.clock.sleeps, [])
        self.assertEqual(len(connection.sent), 1)

    def test_unrecognized_response_is_not_retried(self):
        client, connection = self.client([b'Please wait forever.\n(10 H 10 M): '])
        with self.assertRaisesRegex(runtime.SmokeFailure, 'timed out.*Please wait forever'):
            client.quit()
        self.assertEqual(connection.sent, [b'quit\r\n'])
        self.assertEqual(self.clock.sleeps, [])

    def test_disconnection_is_not_treated_as_success(self):
        client, connection = self.client([b''])
        with self.assertRaisesRegex(runtime.SmokeFailure, 'connection closed unexpectedly'):
            client.quit()
        self.assertEqual(len(connection.sent), 1)

    def test_engine_failure_is_not_retried(self):
        client, connection = self.client([])
        self.process.poll.return_value = 9
        self.process.returncode = 9
        with self.assertRaisesRegex(runtime.SmokeFailure, 'engine exited with 9'):
            client.quit()
        self.assertEqual(len(connection.sent), 1)

    def test_silent_server_times_out_without_retry(self):
        client, connection = self.client([])
        with self.assertRaisesRegex(runtime.SmokeFailure, 'timed out'):
            client.quit()
        self.assertEqual(len(connection.sent), 1)
        self.assertLess(self.clock.now, 13)

    def test_final_read_is_bounded_by_total_deadline(self):
        client, connection = self.client([b'Please wait 40 more seconds.\n'])
        with self.assertRaisesRegex(runtime.SmokeFailure, 'timed out'):
            client.quit()
        self.assertEqual(len(connection.sent), 2)
        self.assertLessEqual(self.clock.now, 45)

    def test_existing_string_and_prompt_reads_still_work(self):
        client, connection = self.client([b'Alpha\nBeta\n(10 H 10 M): after'])
        client.send('test')
        result = client.read_until(('Alpha', 'Beta'), prompt=True)
        self.assertEqual(result, 'Alpha\nBeta\n(10 H 10 M): ')
        self.assertEqual(client.pending, 'after')

    def test_updated_help_pages_reach_their_final_text_and_game_prompt(self):
        for number, command in ((39, 'study'), (46, 'train'), (85, 'hclass'), (91, 'spell')):
            with self.subTest(help_page=number):
                lines = (runtime.ROOT / 'extensions' / f'help.{number}').read_text().splitlines(keepends=True)
                # Native view_file pauses after 21 lines. At exact EOF the
                # first Return produces no bytes; a second empty command is
                # needed because output_buf skips the empty output buffer.
                pages = [''.join(lines[start:start + 21]) for start in range(0, len(lines), 21)]
                empty_page_eof = len(lines) % 21 == 0
                if empty_page_eof:
                    pages.append('')
                replies = [(page + (runtime.PAGER_PROMPT if index < len(pages) - 1
                                    else '(10 H 10 M): after')).encode('ascii')
                           for index, page in enumerate(pages)]
                if empty_page_eof:
                    replies.insert(-1, [])  # Silent EOF is not a closed socket.
                client, connection = self.client(replies)
                expected = (lines[0].strip(), lines[-1].strip())
                response = client.command(f'help {command}', runtime.help_pattern(*expected), paginate=True,
                                          empty_page_eof=empty_page_eof)
                self.assertTrue(all(token in response for token in expected))
                self.assertTrue(response.endswith('(10 H 10 M): '))
                self.assertEqual(client.pending, 'after')
                self.assertEqual(connection.sent, [f'help {command}\r\n'.encode('ascii')]
                                 + [b'\r\n'] * (len(pages) - 1 + int(empty_page_eof)))

    def test_native_wrapped_help_guidance_preserves_content_and_final_prompt(self):
        lines = (runtime.ROOT / 'extensions' / 'help.85').read_text().splitlines(keepends=True)
        first = ''.join(lines[:21]) + runtime.PAGER_PROMPT
        last = ''.join(lines[21:]).replace('change flags.', 'change\n  flags.')
        self.assertIn('character and the listed halls; they do not train, spend gold, or change\n  flags.\n', last)
        expected = runtime.help_pattern('HCLASS - Class guidance and training', 'hclass trainers',
                                        'entry-level', 'they do not train, spend gold, or change flags.')
        client, connection = self.client([first.encode('ascii'), (last + '(22 H 2 M): after').encode('ascii')])
        response = client.command('help hclass', expected, paginate=True)
        self.assertRegex(response, expected)
        self.assertTrue(response.endswith('(22 H 2 M): '))
        self.assertEqual(client.pending, 'after')
        self.assertEqual(connection.sent, [b'help hclass\r\n', b'\r\n'])

    def test_wrapping_never_accepts_missing_words_punctuation_order_or_prompt(self):
        heading = 'HCLASS - Class guidance and training\n'
        guidance = 'they do not train, spend gold, or change\n  flags.\n'
        prompt = '(22 H 2 M): '
        expected = runtime.help_pattern(heading, 'they do not train, spend gold, or change flags.')
        for response in (heading + guidance.replace('not ', '') + prompt,
                         heading + guidance.replace('flags.', 'flags!') + prompt,
                         guidance + heading + prompt,
                         heading + guidance):
            with self.subTest(response=response):
                client, connection = self.client([response.encode('ascii')])
                with self.assertRaisesRegex(runtime.SmokeFailure, 'timed out'):
                    client.command('help hclass', expected, paginate=True)
                self.assertEqual(connection.sent, [b'help hclass\r\n'])

    def test_silent_eof_recovery_still_requires_complete_text_and_real_prompt(self):
        cases = ((b'TRAIN\n', 1), (b'TRAIN\nFinal guidance.\n', 2))
        for page, returns in cases:
            with self.subTest(page=page):
                client, connection = self.client([page + runtime.PAGER_PROMPT.encode('ascii'), [], []])
                with self.assertRaisesRegex(runtime.SmokeFailure, 'timed out'):
                    client.command('help train', ('TRAIN', 'Final guidance.'),
                                   paginate=True, empty_page_eof=True)
                self.assertEqual(connection.sent, [b'help train\r\n'] + [b'\r\n'] * returns)

    def test_fragmented_pager_is_advanced_once_and_keeps_earlier_page_text(self):
        client, connection = self.client([
            [b'SPELLS - Your spellbook and carried scrolls\n[Hit Return, Q', b' to Quit]: '],
            [b'Final saving guidance.\n', b'(10 H 10 M): '],
        ])
        response = client.command('help spell', ('SPELLS - Your spellbook', 'Final saving guidance.'), paginate=True)
        self.assertIn('SPELLS - Your spellbook', response)
        self.assertIn('Final saving guidance.', response)
        self.assertEqual(connection.sent, [b'help spell\r\n', b'\r\n'])

    def test_paging_does_not_replace_missing_text_or_final_prompt_gates(self):
        for final in (b'Missing the required guidance.\n(10 H 10 M): ', b'Required guidance.\n'):
            with self.subTest(final=final):
                client, connection = self.client([b'Heading\n' + runtime.PAGER_PROMPT.encode('ascii'), final])
                with self.assertRaisesRegex(runtime.SmokeFailure, 'timed out'):
                    client.command('help spell', ('Heading', 'Required guidance.'), paginate=True)
                self.assertEqual(connection.sent, [b'help spell\r\n', b'\r\n'])

    def test_pager_advancement_is_opt_in_and_bounded(self):
        marker = runtime.PAGER_PROMPT.encode('ascii')
        client, connection = self.client([b'Heading\n' + marker])
        with self.assertRaisesRegex(runtime.SmokeFailure, 'timed out'):
            client.command('help spell', 'Heading')
        self.assertEqual(connection.sent, [b'help spell\r\n'])
        client, connection = self.client([b'Heading\n' + marker] + [marker] * runtime.MAX_PAGER_ADVANCES)
        with self.assertRaisesRegex(runtime.SmokeFailure, 'excessive help pagination'):
            client.command('help spell', 'Heading', paginate=True)
        self.assertEqual(connection.sent, [b'help spell\r\n'] + [b'\r\n'] * runtime.MAX_PAGER_ADVANCES)

    def test_founder_plain_prompt_can_arrive_in_fragments(self):
        client, connection = self.client([
            [b'Hollowdeep role: owner.\r', b'\n', b':', b' after'],
        ], prompt_pattern=runtime.PLAIN_PROMPT)
        result = client.command('hstaff whoami', 'role: owner')
        self.assertEqual(result, 'Hollowdeep role: owner.\n: ')
        self.assertEqual(client.pending, 'after')
        self.assertEqual(connection.sent, [b'hstaff whoami\r\n'])

    def test_embedded_staff_colon_is_not_a_founder_prompt(self):
        client, _ = self.client([
            b'STAFF ROSTER\nRealmkeeper: owner (configured founder)\n',
        ], prompt_pattern=runtime.PLAIN_PROMPT)
        with self.assertRaisesRegex(runtime.SmokeFailure, 'timed out'):
            client.command('hstaff list', 'STAFF ROSTER')

    def test_ordinary_player_still_requires_hp_mp_prompt(self):
        client, _ = self.client([b'Player saved.\n: '])
        with self.assertRaisesRegex(runtime.SmokeFailure, 'timed out'):
            client.command('save', 'Player saved.')


class SaveCompletionTests(unittest.TestCase):
    def test_new_login_greeting_is_required_before_restart(self):
        checkpoint = Mock()
        with patch.object(runtime, 'connect', return_value=checkpoint) as connect:
            runtime.wait_for_completed_quit(4040, 'process', ['test-secret'])
        connect.assert_called_once_with(4040, 'process', ['test-secret'])
        checkpoint.read_until.assert_called_once_with('Please enter name: ', label='quit save completion')
        checkpoint.close.assert_called_once_with()

    def test_failed_completion_check_is_closed_and_propagated(self):
        checkpoint = Mock()
        checkpoint.read_until.side_effect = runtime.SmokeFailure('engine stopped')
        with patch.object(runtime, 'connect', return_value=checkpoint):
            with self.assertRaisesRegex(runtime.SmokeFailure, 'engine stopped'):
                runtime.wait_for_completed_quit(4040, 'process', [])
        checkpoint.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
