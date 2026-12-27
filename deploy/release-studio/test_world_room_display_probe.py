import contextlib
import unittest

import test_world_room_pilot as room_fixtures
import test_world_room_gate as gate_fixtures
import world_room_display_probe as probe
import world_room_pilot as pilot

IDENTITY = 'ROOM CHECK #1005: Main Street\nPlayers 1 | Monsters 0 | Traffic 0%\nExit north -> 1006\nExit south -> 1001\nRandom monster slots:\nPermanent templates:\n'
BEFORE_LOOK = '\x1b[36mMain Street\x1b[0m\r\n\r\nSynthetic street test. \r\nObvious exits: north, south.\r\n'
AFTER_LOOK = ('1005 - Main Street\n\nSynthetic street test.\nThe worn paving stones bear\n'
              'the marks of many footsteps.\nObvious exits: south, north.\n')


class SessionFixture:
    def __init__(self,frames):
        self.frames=list(frames)
        self.commands=[]
        self.active=False
        self.opens=0
        self.closes=0
        self.stuck=False

    @contextlib.contextmanager
    def factory(self):
        self.opens+=1
        self.active=True
        try:
            yield self
        finally:
            self.closes+=1
            if not self.stuck:
                self.active=False

    def exchange(self,command):
        self.commands.append(command)
        if not self.frames:
            raise RuntimeError('Fixture missing command response')
        frame=self.frames.pop(0)
        if isinstance(frame,Exception):
            raise frame
        return frame

    def drained(self):
        return not self.active


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.before=room_fixtures.synthetic()
        self.after=room_fixtures.synthetic(True)
        self.first=pilot.digest(self.before)
        self.second=pilot.digest(self.after)

    def create(self,frames):
        s=SessionFixture(frames)
        return s,probe.RoomDisplayProbe(before=self.before,candidate=self.after,
                                      session_factory=s.factory,drained=s.drained)

    def valid(self,look,sha):
        s,p=self.create([IDENTITY,look,IDENTITY])
        self.assertTrue(p(pilot.TARGET,sha))
        self.assertEqual(s.commands,['*rcheck here','look','*rcheck here'])
        self.assertEqual((s.opens,s.closes),(1,1))
        self.assertTrue(s.drained())

    def reject(self,frames,pattern,sha=None):
        s,p=self.create(frames)
        with self.assertRaisesRegex(ValueError,pattern):
            p(pilot.TARGET,sha or self.second)
        self.assertEqual((s.opens,s.closes),(1,1))
        self.assertTrue(s.drained())
        return s

    def test_original_and_candidate_frames_require_current_long_description(self):
        self.valid(BEFORE_LOOK,self.first)
        self.valid(AFTER_LOOK,self.second)

    def test_short_display_or_wrong_visible_description_cannot_pass(self):
        for look in (BEFORE_LOOK,AFTER_LOOK.replace('Synthetic street test.','Synthetic short'),
                     AFTER_LOOK.replace('many footsteps.','few footsteps.')):
            self.reject([IDENTITY,look,IDENTITY],'long description differs')

    def test_same_name_wrong_room_id_rejected_before_look(self):
        s=self.reject([IDENTITY.replace('#1005','#1007'),AFTER_LOOK,IDENTITY],
                      'not at Room 1005')
        self.assertEqual(s.commands,['*rcheck here'])

    def test_wrong_exit_destination_and_truncated_identity_rejected(self):
        for bad in (IDENTITY.replace('north -> 1006','north -> 1001'),
                    IDENTITY.replace('Exit south -> 1001','Exit list truncated.')):
            self.reject([bad,AFTER_LOOK,IDENTITY],'exit')

    def test_room_changes_after_look_rejected(self):
        s=self.reject([IDENTITY,AFTER_LOOK,IDENTITY.replace('#1005','#1006')],
                      'not at Room 1005')
        self.assertEqual(s.commands,['*rcheck here','look','*rcheck here'])

    def test_marker_outside_display_does_not_count(self):
        self.reject([IDENTITY,BEFORE_LOOK+probe.MARKER+'\n',IDENTITY],
                    'long description differs')
        self.reject([IDENTITY,AFTER_LOOK+probe.MARKER+'\n',IDENTITY],
                    'marker missing, duplicated')

    def test_combined_or_truncated_frame_cannot_pass(self):
        for frame in (AFTER_LOOK+AFTER_LOOK,AFTER_LOOK.split('Obvious exits:')[0],
                      'Other room\n'+AFTER_LOOK+'Obvious exits: north.\n'):
            self.reject([IDENTITY,frame,IDENTITY],'display is missing or ambiguous')

    def test_candidate_text_cannot_be_accepted_on_baseline_verification(self):
        self.reject([IDENTITY,AFTER_LOOK,IDENTITY],'long description differs',sha=self.first)

    def test_visibility_can_be_subset_but_not_unknown_or_duplicate(self):
        self.valid(AFTER_LOOK.replace('south, north.','north.'),self.second)
        for frame in (AFTER_LOOK.replace('south, north.','north, north.'),
                      AFTER_LOOK.replace('south, north.','east.')):
            self.reject([IDENTITY,frame,IDENTITY],'Unexpected visible exit names')

    def test_unsupported_control_or_excessive_frame_refused(self):
        self.reject([IDENTITY,AFTER_LOOK+'\x1b[2J',IDENTITY],'terminal controls')
        self.reject([IDENTITY,'x'*(probe.MAX_FRAME+1),IDENTITY],'oversized')

    def test_invalid_target_and_hash_never_open_private_session(self):
        s,p=self.create([IDENTITY,AFTER_LOOK,IDENTITY])
        for target,sha in (('rooms/r01006',self.second),(pilot.TARGET,'9'*64)):
            with self.assertRaisesRegex(ValueError,'not reviewed'):
                p(target,sha)
        self.assertEqual(s.opens,0)

    def test_live_connection_before_probe_refuses_session(self):
        s,p=self.create([IDENTITY,AFTER_LOOK,IDENTITY])
        s.active=True
        with self.assertRaisesRegex(ValueError,'drained realm'):
            p(pilot.TARGET,self.second)
        self.assertEqual(s.opens,0)

    def test_probe_session_is_closed_on_command_failure(self):
        s,p=self.create([IDENTITY,RuntimeError('synthetic timeout')])
        with self.assertRaisesRegex(RuntimeError,'synthetic timeout'):
            p(pilot.TARGET,self.second)
        self.assertEqual(s.closes,1);self.assertTrue(s.drained())

    def test_leaked_probe_socket_is_not_success(self):
        s,p=self.create([IDENTITY,AFTER_LOOK,IDENTITY]);s.stuck=True
        with self.assertRaisesRegex(ValueError,'did not drain'):
            p(pilot.TARGET,self.second)
        self.assertEqual(s.closes,1)

    def test_session_manager_cannot_suppress_a_failed_verification(self):
        s,p=self.create([IDENTITY,BEFORE_LOOK,IDENTITY])
        @contextlib.contextmanager
        def suppress():
            with s.factory() as session:
                try:
                    yield session
                except ValueError:
                    pass
        p.session_factory=suppress
        with self.assertRaisesRegex(ValueError,'not completed'):
            p(pilot.TARGET,self.second)
        self.assertEqual(s.closes,1)

    def test_non_reviewed_binary_pair_refused_before_factory(self):
        s=SessionFixture([])
        with self.assertRaises(ValueError):
            probe.RoomDisplayProbe(before=self.before,candidate=self.after.replace(b'Main Street',b'Main Alley '),
                                  session_factory=s.factory,drained=s.drained)
        self.assertEqual(s.opens,0)


class CoordinatorDisplayTests(unittest.TestCase):
    def setUp(self):
        self.g=gate_fixtures.GateTests()
        self.g.setUp();self.addCleanup(self.g.doCleanups)
        self.sessions=[]
        self.visible_candidate=True

    def session_factory(self):
        # Synthetic visible engine state for integration only. Actual private
        # transport must be commissioned and return real command frames.
        actual_candidate=self.g.path.read_bytes()==self.g.f.new
        show=AFTER_LOOK if actual_candidate and self.visible_candidate else BEFORE_LOOK
        s=SessionFixture([IDENTITY,show,IDENTITY]);self.sessions.append(s)
        return s.factory()

    def drained(self):
        return all(s.drained() for s in self.sessions)

    def install_probe(self):
        self.g.g.verify_visible_room=probe.RoomDisplayProbe(
            before=self.g.f.old,candidate=self.g.f.new,session_factory=self.session_factory,
            drained=self.drained)

    def test_verified_display_allows_complete_synthetic_publication(self):
        self.install_probe()
        self.assertEqual(self.g.execute()['status'],'complete')
        self.assertEqual(self.g.path.read_bytes(),self.g.f.new)
        self.assertEqual(len(self.sessions),1)
        self.assertFalse(self.g.backend.closed)

    def test_correct_file_hash_with_stale_display_compensates(self):
        self.visible_candidate=False
        self.install_probe()
        result=self.g.execute()
        self.assertEqual(result['status'],'compensated')
        self.assertEqual(self.g.path.read_bytes(),self.g.f.old)
        self.assertEqual(len(self.sessions),2)
        self.assertTrue(all(s.drained() for s in self.sessions))
        self.assertFalse(self.g.backend.closed)


if __name__ == '__main__':
    unittest.main()
