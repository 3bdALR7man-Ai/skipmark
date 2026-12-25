"""Fast checks without video files or the text model. Run: python -m unittest discover -s tests"""
import argparse
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
import credits  # noqa: E402
import intro  # noqa: E402
import plex_credits  # noqa: E402
import refine  # noqa: E402
import server  # noqa: E402
import shared  # noqa: E402
import skipmark  # noqa: E402


class Tape:
    """Readings for first_card(): story everywhere except where the test says otherwise."""

    def __init__(self, **spans):
        self.spans = spans

    def at(self, t):
        for a, b, reading in self.spans.values():
            if a <= t < b:
                return reading
        return (0, 0.9, 2.0)


CARD, BLACK, CUT = (150, 0.6, 1.0), (0, 0.0, 0.0), (0, 0.8, 30.0)


class Names(unittest.TestCase):
    def test_numbers(self):
        for path, want in {"/x/Show.S02E07.mkv": (2, 7), "/x/Show 3x04.mkv": (3, 4), "/x/Season 01/Ep09.mkv": (1, 9),
                           "/x/Season 02/ALIKHTIYAR E28-Rip[1080p].mkv": (2, 28), "/x/الموسم 3/الحلقة 5.mkv": (3, 5),
                           "/x/Some Movie (2020) 1080p.mkv": None, "/x/The One2 Film.mkv": None}.items():
            self.assertEqual(skipmark.episode_key(path), want, path)

    def test_neighbours_stay_in_the_show_and_season(self):
        with tempfile.TemporaryDirectory() as d:
            for p in ("A/Season 01/Ep01.mkv", "A/Season 01/Ep02.mkv", "A/Season 01/Ep03.mkv", "A/Season 02/Ep01.mkv",
                      "B1/Ep01.mkv", "B2/Ep02.mkv", "B3/Ep03.mkv",
                      "C/x1/Good.S01E01.mkv", "C/x2/Good.S01E02.mkv", "C/x3/Good.S01E03.mkv", "C/x0/Other.S01E02.mkv"):
                os.makedirs(os.path.dirname(os.path.join(d, p)), exist_ok=True)
                open(os.path.join(d, p), "w").close()

            def near(p):
                return sorted(os.path.relpath(x, d).replace(os.sep, "/") for x in skipmark.neighbours(os.path.join(d, p)))
            self.assertEqual(near("A/Season 01/Ep01.mkv"), ["A/Season 01/Ep02.mkv", "A/Season 01/Ep03.mkv"])
            self.assertEqual(near("B1/Ep01.mkv"), [])
            self.assertEqual(near("C/x1/Good.S01E01.mkv"), ["C/x2/Good.S01E02.mkv", "C/x3/Good.S01E03.mkv"])


class FirstCard(unittest.TestCase):
    def test_early_answer_moves_to_the_card(self):
        self.assertEqual(credits.first_card(Tape(card=(1015, 1100, CARD)), 1000), 1015)

    def test_goes_back_over_a_gap_between_cards(self):
        self.assertEqual(credits.first_card(Tape(one=(970, 985, CARD), two=(993, 1100, CARD)), 1000), 970)

    def test_sign_before_a_black_gap_is_story(self):
        self.assertEqual(credits.first_card(Tape(sign=(980, 984, CARD), black=(996, 1000, BLACK), roll=(1000, 1100, CARD)), 1000), 996)

    def test_shop_sign_with_cuts_after_it_is_story(self):
        tape = Tape(sign=(988, 992, CARD), a=(993, 994, CUT), b=(995, 996, CUT), c=(997, 998, CUT), roll=(1000, 1100, CARD))
        self.assertEqual(credits.first_card(tape, 1000), 997)        # the cut that opens the credits background

    def test_names_over_a_montage_are_one_sequence(self):
        faint = (15, 0.86, 30.0)
        self.assertEqual(credits.first_card(Tape(title=(990, 993, CARD), montage=(993, 1000, faint), names=(1000, 1100, CARD)), 1000), 990)

    def test_cut_to_a_plain_card_is_the_start(self):
        tape = Tape(scene=(998, 999, CUT), card=(1002, 1100, (90, 0.06, 34.0)))
        self.assertEqual(credits.first_card(tape, 1001), 1002)

    def test_last_story_cut_before_a_black_title_is_not_taken(self):
        tape = Tape(cut=(1000, 1001, (0, 0.57, 27.0)), black=(1003, 1004, (0, 0.0, 14.8)), title=(1004, 1100, (125, 0.02, 2.0)))
        self.assertEqual(credits.first_card(tape, 1004), 1003)

    def test_map_in_a_scene_gives_way_to_the_closing_music(self):
        tape = Tape(map=(1000, 1006, CARD), a=(1008, 1009, CUT), b=(1014, 1015, CUT), c=(1021, 1022, CUT), roll=(1030, 1200, CARD))
        self.assertEqual(credits.follow_music(tape, 1000, [(1031, 1200, 1.0)]), 1030)
        self.assertEqual(credits.follow_music(tape, 1000, []), 1000)
        one = Tape(title=(1000, 1006, CARD), a=(1008, 1009, CUT), roll=(1030, 1200, CARD))      # a title, one cut, then the roll
        self.assertEqual(credits.follow_music(one, 1000, [(1031, 1200, 1.0)]), 1000)
        self.assertEqual(credits.follow_music(tape, 1000, [(1010, 1200, 1.0)]), 1000)

    def test_map_shown_until_the_credits_gives_way_to_the_closing_music(self):
        tape = Tape(map=(1000, 1006, CARD), a=(1007, 1008, CUT), b=(1010, 1011, CUT), again=(1016, 1024, CARD), c=(1024, 1025, CUT),
                    first=(1026, 1027, (150, 0.6, 40.0)), roll=(1027, 1200, CARD))
        self.assertEqual(credits.follow_music(tape, 1000, [(1028, 1200, 1.0)]), 1026)

    def test_cast_cards_before_the_shared_picture_are_credits(self):
        roll = Tape(cast=(1000, 1036, (150, 0.1, 5.0)), shared=(1036, 1100, CARD))
        self.assertTrue(credits.only_cards(roll, 1000, 1036))
        self.assertFalse(credits.only_cards(Tape(sign=(1000, 1004, CARD), roll=(1010, 1100, CARD)), 1000, 1010))
        self.assertFalse(credits.only_cards(roll, 1000, 1000.8))        # nothing in between says nothing

    def test_flicker_is_not_a_card(self):
        self.assertEqual(credits.first_card(Tape(flicker=(1005, 1006, CARD), card=(1020, 1100, CARD)), 1000), 1020)

    def test_no_card_keeps_the_first_answer(self):
        self.assertEqual(credits.first_card(Tape(), 1000), 1000)


class PlexStyle(unittest.TestCase):
    def test_default_answer_is_kept_as_it_is(self):
        found = {"segments": [(2400.123, 2450.0), (2500.456, 2600.0)]}
        with mock.patch.object(credits, "detect", return_value=found):
            got = credits.find_credits("x.mkv", 2600.0)
        self.assertEqual((got["start"], got["end"]), (2500.456, 2600.0))
        self.assertEqual(len(got["segments"]), 2)

    def test_nothing_found_means_no_marker(self):
        with mock.patch.object(credits, "detect", return_value={"segments": []}):
            self.assertIsNone(credits.find_credits("x.mkv", 2600.0))

    def test_cpu_can_be_forced(self):
        with mock.patch.dict(os.environ, {"SKIPMARK_DEVICE": "cpu"}):
            self.assertIsNone(plex_credits._on_gpu())

    def test_processor_takes_over_when_the_card_stops(self):
        card, cpu = mock.Mock(), mock.Mock()
        card.forward.side_effect = plex_credits.cv2.error("device lost")
        cpu.forward.return_value = np.ones((1, 1, 2, 2))
        with mock.patch.multiple(plex_credits, NET=card, DEVICE="some card"), mock.patch.object(plex_credits.cv2.dnn, "readNet", return_value=cpu), \
                mock.patch.object(plex_credits.sys, "stderr"):
            self.assertEqual(plex_credits.scores(None).shape, (2, 2))
            self.assertEqual(plex_credits.DEVICE, "CPU")

    def test_both_modes_have_their_own_saved_result(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "x.mkv")
            open(f, "w").close()
            self.assertNotEqual(skipmark.cache_file(f, []), skipmark.cache_file(f, [], refine=True))


class SharedPicture(unittest.TestCase):
    def test_two_dark_scenes_are_not_the_same_picture(self):
        rnd = np.random.default_rng(1)
        a, b = (rnd.integers(0, 24, (4, shared.H, shared.W), dtype=np.uint8) for _ in range(2))
        self.assertFalse(shared.alike(a, b).any())
        self.assertTrue(shared.alike(a, a + 2).all())
        self.assertTrue(shared.alike(np.zeros_like(a), np.ones_like(a)).all())      # black is black

    def test_start_of_the_equal_stretch(self):
        same = np.zeros(200, bool)
        same[20:24] = True                      # a short coincidence
        same[80:200] = True
        same[100:103] = False                   # a name that differs
        self.assertEqual(shared.first_equal(same), 80)

    def test_black_gap_before_the_closing_picture_belongs_to_it(self):
        clip = np.full((20, shared.H, shared.W), 120, np.uint8)
        self.assertEqual(shared.black_before(clip), 0)
        clip[12:] = 3
        self.assertEqual(shared.black_before(clip), 8)
        self.assertEqual(shared.black_before(clip[:0]), 0)
        clip[18:] = 120                         # the closing picture is already in the last two frames
        self.assertEqual(shared.black_before(clip), 8)
        clip[15:] = 120                         # black, then five frames of picture: not a gap that leads into the credits
        self.assertEqual(shared.black_before(clip), 0)

    def test_opening_starts_where_the_pictures_become_equal(self):
        story, titles = np.zeros(80, bool), np.ones(100, bool)
        with mock.patch.object(shared, "equal_frames", return_value=[np.concatenate([story, titles])] * 2):
            self.assertEqual(shared.opening_start("x.mkv", 100.0, [("a", 0), ("b", 0)]), 100.0)
            self.assertIsNone(shared.opening_start("x.mkv", 95.0, [("a", 0)] * 5))      # two of five neighbours are not enough
        with mock.patch.object(shared, "equal_frames", return_value=[np.concatenate([titles, story])] * 2):
            self.assertEqual(shared.opening_last("x.mkv", 100.0, [("a", 0), ("b", 0)]), 100.0)

    def test_titles_that_go_on_after_the_shared_sound(self):
        def frames(path, pairs, lo, length, fps, soft):       # the same picture until second 170, the shared sound ends at 100
            return [np.arange(lo, lo + length, 1 / fps) < 170] * 2
        with mock.patch.object(shared, "equal_frames", side_effect=frames):
            self.assertAlmostEqual(shared.opening_last("x.mkv", 100.0, [("a", 0), ("b", 0)]), 170.0, delta=0.15)

    def test_music_under_different_scenes_is_not_an_opening(self):
        for shares, want in (((0.0, 0.0, 0.0), False), ((0.6, 0.5, 0.6), True), ((0.9, 0.0, 0.0), False), ((), False)):
            same = [np.arange(100) < 100 * v for v in shares]
            with mock.patch.object(shared, "equal_frames", return_value=same):
                self.assertEqual(shared.same_opening("x.mkv", 148.0, 187.0, []), want, shares)

    def test_two_neighbours_are_enough_when_the_picture_agrees(self):
        others = [("n%d.mkv" % k, None) for k in range(7)]
        with mock.patch.multiple(skipmark, exact_runs=mock.Mock(return_value=[]), consensus=mock.Mock(return_value=(100.0, 160.0, 2)),
                                 opening_pairs=mock.Mock(return_value=[]), opening_start=mock.Mock(return_value=None),
                                 opening_last=mock.Mock(return_value=None), opening_edge=lambda p, t, kind, d, exact=False: (t, "cut")):
            with mock.patch.object(skipmark, "same_opening", return_value=True):
                self.assertEqual(skipmark.find_intro("x.mkv", 2600.0, [], others)["confidence"], "medium")
            with mock.patch.object(skipmark, "same_opening", return_value=False):
                self.assertIsNone(skipmark.find_intro("x.mkv", 2600.0, [], others))

    def test_same_opening_in_another_brightness(self):
        a = np.random.default_rng(3).integers(40, 120, (4, shared.H, shared.W)).astype(np.float32)
        brighter = a * 1.3 + 10
        self.assertFalse(shared.alike(a, brighter).any())
        self.assertTrue(shared.alike(a, brighter, any_tone=True).all())
        self.assertFalse(shared.alike(a, brighter[:, ::-1], any_tone=True).any())      # another picture stays another picture

    def test_thin_shapes_slightly_apart_are_the_same_opening(self):
        a = np.zeros((4, shared.H, shared.W), np.uint8)
        for k in range(0, shared.W, 8):
            a[:, :, k:k + 3] = 200
        b = np.roll(a, 1, axis=2)
        self.assertFalse(shared.alike(a, b).any())
        self.assertGreater(np.corrcoef(shared.soften(a)[0].ravel(), shared.soften(b)[0].ravel())[0, 1],
                           np.corrcoef(a[0].ravel(), b[0].ravel())[0, 1])

    def test_neighbours_that_disagree_give_no_answer(self):
        self.assertIsNone(shared.agreed([10.0, 20.0], 2))
        self.assertEqual(shared.agreed([10.0, 10.4, 30.0], 3), 10.4)

    def test_unknown_start_is_not_an_answer(self):
        self.assertIsNone(shared.first_equal(np.ones(100, bool)))
        self.assertIsNone(shared.first_equal(np.zeros(100, bool)))


class Opening(unittest.TestCase):
    def test_a_chance_likeness_before_the_opening_is_not_part_of_it(self):
        rnd = np.random.default_rng(5)
        a, b = (rnd.integers(0, 1 << 32, 2000, dtype=np.uint32) for _ in range(2))
        b[700:1000] = a[500:800]
        b[685:688] = a[485:488]                 # two seconds earlier, inside the story
        self.assertLess(intro.compare(a, b)[0][0][0], 490)      # the loose comparison still swallows it
        self.assertEqual(intro.exact_runs(a, b), [(500, 800)])

    def edge(self, kind, *parts):
        """parts: (frames, brightness). The shared sound starts or ends at second 100."""
        clip = np.concatenate([np.full((n, refine.H, refine.W), v, np.int16) for n, v in parts])
        with mock.patch.object(refine, "frames", return_value=clip):
            return refine.opening_edge("x.mkv", 100.0, kind, 2600.0)

    def test_black_gap_belongs_to_the_opening(self):
        self.assertEqual(self.edge("start", (48, 120), (36, 0), (36, 60)), (97.0, "black"))
        self.assertEqual(self.edge("end", (36, 60), (36, 0), (72, 120)), (103.0, "black"))

    def test_dark_scene_next_to_the_opening_is_story(self):
        self.assertEqual(self.edge("start", (48, 25), (36, 3), (36, 60)), (97.0, "black"))
        self.assertEqual(self.edge("end", (36, 60), (36, 3), (72, 25)), (103.0, "black"))

    def test_cut_next_to_the_sound(self):
        self.assertEqual(self.edge("start", (78, 120), (42, 60)), (99.5, "cut"))

    def test_cut_inside_the_story_is_left_alone(self):
        self.assertEqual(self.edge("start", (48, 120), (72, 60)), (100.0, "audio"))

    def test_opening_at_the_very_start(self):
        self.assertEqual(refine.opening_edge("x.mkv", 1.3, "start", 2600.0), (0.0, "file start"))


class Memory(unittest.TestCase):
    """What is remembered and what is asked again."""

    def analyze(self, folder, problem):
        video = os.path.join(folder, "x.mkv")
        open(video, "w").close()
        with mock.patch.multiple(skipmark, CACHE=os.path.join(folder, "cache"), duration_of=lambda p: 2600.0, neighbours=lambda p: ["n.mkv"],
                                 head=mock.Mock(side_effect=problem), find_credits=lambda p, d: {"start": 2500.0, "end": 2600.0}):
            got = skipmark.analyze(video)
        return got, os.path.isdir(os.path.join(folder, "cache"))

    def test_no_sound_track_is_final(self):
        with tempfile.TemporaryDirectory() as d:
            got, kept = self.analyze(d, intro.NoSound("no sound track"))
            self.assertEqual((got["intro"], got["credits"]["start"], kept), (None, 2500.0, True))

    def test_a_passing_failure_is_not_remembered(self):
        with tempfile.TemporaryDirectory() as d:
            got, kept = self.analyze(d, RuntimeError("no audio fingerprint: ffmpeg exit code 1"))
            self.assertEqual((got["intro"], got["credits"]["start"], kept), (None, 2500.0, False))

    def test_changed_neighbour_asks_for_a_new_answer(self):
        with tempfile.TemporaryDirectory() as d:
            me, other = os.path.join(d, "1.mkv"), os.path.join(d, "2.mkv")
            for f in (me, other):
                open(f, "w").close()
            before = skipmark.cache_file(me, [other])
            with open(other, "w") as f:
                f.write("the download is complete now")
            self.assertNotEqual(before, skipmark.cache_file(me, [other]))


class EngineControl(unittest.TestCase):
    def test_another_program_on_the_port_is_not_an_engine(self):
        for body in ('{"status": "up"}', "[1]", "<html>"):
            answer = mock.MagicMock()
            answer.__enter__.return_value.read.return_value = body.encode()
            with mock.patch.object(server.urllib.request, "urlopen", return_value=answer):
                self.assertIsNone(server.running(1), body)
        self.assertEqual(set(server.PROBLEMS), set(server.PROBLEMS_AR))

    def test_clock(self):
        self.assertEqual([server.clock(x) for x in (5, 61.9, 3725)], ["0:05", "1:01", "1:02:05"])

    def test_status_page_shows_file_names_as_text(self):
        old = server.Handler.last
        try:
            server.Handler.last = ("<b>x</b>.mkv", None)
            page = server.Handler.__new__(server.Handler).status_page()
        finally:
            server.Handler.last = old
        self.assertNotIn("<b>x", page)
        self.assertIn("&lt;b&gt;x", page)

    def test_stop_leaves_an_engine_from_another_folder(self):
        real, kill = server.running, server.os.kill
        killed = []
        try:
            server.os.kill = lambda *a: killed.append(a)
            for answer in ({"pid": 1, "home": "/elsewhere"}, {"ok": True}):     # the second is an older engine without "home"
                server.running = lambda port, answer=answer: answer
                self.assertEqual(server.stop(1), 1)
        finally:
            server.running, server.os.kill = real, kill
        self.assertEqual(killed, [])


class Service(unittest.TestCase):
    def test_paths(self):
        maps = [("/media", "H:/series"), ("/films/", "G:/movie/")]
        self.assertEqual(server.local_path("/media/A/b.mkv", maps), "H:/series/A/b.mkv")
        self.assertEqual(server.local_path("/media2/A/b.mkv", maps), "/media2/A/b.mkv")
        self.assertEqual(server.local_path("/films/x.mkv", maps), "G:/movie/x.mkv")
        with self.assertRaises(argparse.ArgumentTypeError):
            server.mapping("/media")


class Edl(unittest.TestCase):
    def test_writes_once(self):
        with tempfile.TemporaryDirectory() as d:
            r = {"file": os.path.join(d, "x.mkv"), "intro": {"start": 1.0, "end": 60.5}, "credits": {"start": 2400.0, "end": 2500.0}}
            out = skipmark.write_edl(r)
            with open(out) as f:
                self.assertEqual(f.read(), "1.000\t60.500\t3\n2400.000\t2500.000\t3\n")
            self.assertIsNone(skipmark.write_edl(r))


class Logo(unittest.TestCase):
    def test_grow(self):
        m = np.zeros((credits.MAP_H, credits.MAP_W), bool)
        self.assertFalse(credits.grow(m, 3).any())
        m[10, 10] = True
        self.assertEqual(int(credits.grow(m, 3).sum()), 49)


if __name__ == "__main__":
    unittest.main()
