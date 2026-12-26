"""Fast checks without video files or the text model. Run: python -m unittest discover -s tests"""
import argparse
import contextlib
import hashlib
import io
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
import credits  # noqa: E402
import get_model  # noqa: E402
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


class WalkBack(unittest.TestCase):
    def test_faint_text_and_plain_pictures_are_followed_a_few_seconds_only(self):
        class Long:
            def __init__(self, before):
                self.before = before

            def at(self, t):
                return (credits.CARD + 10, 0.3, 0.0) if t >= 1000 else self.before if t >= 850 else (0, 0.9, 0.0)
        for before in ((credits.FAINT, 0.9, 0.0), (0, 0.4, 0.0), (0, 0.05, 0.0)):
            self.assertGreaterEqual(credits.first_card(Long(before), 1000), 1000 - credits.BRIDGE - 3, before)


class BrokenReading(unittest.TestCase):
    def read(self, *runs):
        """runs: (first number, frames delivered, exit code) of each ffmpeg call. Every frame is filled with its number."""
        import media
        calls = iter(runs)

        def run(*a, **k):
            first, n, code = next(calls)
            return mock.Mock(returncode=code, stdout=b"".join(bytes([first + i]) * 8 for i in range(n)))
        with mock.patch.object(media.subprocess, "run", run):
            return [int(f[0, 0]) for f in media.frames("x.mkv", 0, 5, 1, 4, 2, gray=True)]

    def test_two_readings_are_never_mixed(self):
        self.assertEqual(self.read((90, 2, 1), (0, 5, 0)), [0, 1, 2, 3, 4])
        self.assertEqual(self.read((0, 5, 0)), [0, 1, 2, 3, 4])
        self.assertEqual(self.read((0, 0, 0), (0, 0, 0)), [])                 # past the end of the video: nothing, but no fault

    def test_a_failure_is_not_an_empty_answer(self):
        with self.assertRaisesRegex(RuntimeError, "damaged"):
            self.read((0, 2, 1), (0, 3, 1))


class MusicAndCards(unittest.TestCase):
    STORY, TEXT, BLACK, CUT = (0, 0.9, 0.0), (credits.CARD + 10, 0.3, 0.0), (0, 0.02, 0.0), (0, 0.9, 40.0)

    def answer(self, special, runs, segments=()):
        """special: {second: reading}, everything else is story."""
        class T:
            data = dict.fromkeys(range(990, 1000))

            def __init__(self, *a):
                pass

            def fetch(self, lo, hi):
                pass

            def at(self, t):
                return special.get(t, MusicAndCards.STORY)
        with mock.patch.multiple(credits, detect=mock.Mock(return_value={"segments": list(segments)}), logo_mask=mock.Mock(), Tape=T,
                                 snap=lambda p, t, k, d: (t, "audio"), walk_back=lambda p, t: t):
            return credits.refined_credits("x.mkv", 1000.0, runs)

    def test_a_black_moment_does_not_turn_music_into_credits(self):
        music = [(830.0, 900.0, 0.9)]
        self.assertIsNone(self.answer({}, music))
        self.assertIsNone(self.answer({850: self.BLACK}, music))
        self.assertIsNone(self.answer({910: self.BLACK}, music))
        self.assertIsNone(self.answer({t: (0, 0.3, 0.0) for t in (840, 850, 860, 870, 880)}, music))      # dark shots
        self.assertIsNone(self.answer({850: self.TEXT, 851: self.TEXT}, music))                           # a sign
        self.assertIsNone(self.answer({t: self.TEXT for t in range(910, 920)}, music))                    # text after the music
        self.assertEqual(self.answer({t: self.TEXT for t in range(860, 890)}, music)["start"], 860.0)

    def test_music_after_the_credits_does_not_move_them(self):
        special = {t: self.TEXT for t in range(830, 870)}
        special.update({875: self.CUT, 880: self.CUT})
        got = self.answer(special, [(900.0, 950.0, 0.9)], [(830.0, 870.0)])
        self.assertEqual((got["start"], got["end"]), (830.0, 870.0))
        for more in ({t: (0, 0.3, 0.0) for t in (910, 915, 920, 925, 930)}, {920: self.TEXT, 921: self.TEXT}):
            self.assertEqual(self.answer({**special, **more}, [(900.0, 950.0, 0.9)], [(830.0, 870.0)])["start"], 830.0)

        self.assertEqual(self.answer({**special, **{t: self.TEXT for t in range(920, 924)}}, [(900.0, 950.0, 0.9)], [(830.0, 870.0)])["start"], 830.0)

    def test_dark_shots_and_signs_under_the_music(self):
        music, sign = [(830.0, 900.0, 0.9)], (credits.CARD + 10, 0.9, 0.0)
        self.assertIsNone(self.answer({t: (0, 0.3, 0.0) for t in range(850, 860)}, music))
        self.assertIsNone(self.answer({t: sign for t in range(850, 854)}, music))
        self.assertIsNone(self.answer({t: sign for t in (850, 851, 880, 881)}, music))
        self.assertIsNone(self.answer({t: sign for t in (850, 851, 855, 856, 861, 862)}, music))
        self.assertIsNone(self.answer({t: self.TEXT for t in (850, 851, 852)}, music))
        self.assertIsNone(self.answer({**{t: (0, 0.3, 0.0) for t in range(830, 839)}, **{t: sign for t in range(840, 847)}}, music))

    def test_a_scene_between_the_credits_is_not_skipped(self):
        got = self.answer({t: self.TEXT for t in [*range(930, 970), *range(980, 1000)]}, [], [(930.0, 968.0), (980.0, 1000.0)])
        self.assertEqual((got["start"], got["end"]), (930.0, 970.0))
        got = self.answer({t: self.TEXT for t in [*range(930, 990), *range(996, 1000)]}, [], [(930.0, 1000.0)])
        self.assertEqual((got["start"], got["end"]), (930.0, 990.0))

        weak = {974: (credits.FAINT, 0.9, 0.0)}                      # one weak reading inside the scene
        got = self.answer({**{t: self.TEXT for t in [*range(930, 970), *range(980, 1000)]}, **weak}, [], [(930.0, 968.0), (980.0, 1000.0)])
        self.assertEqual((got["start"], got["end"]), (930.0, 970.0))

    def test_a_sign_before_the_credits_does_not_replace_them(self):
        roll = {t: self.TEXT for t in range(930, 1000)}
        for first in (918, 920):
            got = self.answer({**roll, **{t: self.TEXT for t in range(first, 922)}}, [(930.0, 1000.0, 0.9)], [(930.0, 1000.0)])
            self.assertEqual((got["start"], got["end"]), (930.0, 1000.0), first)

        got = self.answer({**roll, **{t: self.TEXT for t in range(918, 922)}}, [], [(918.0, 1000.0)])      # the first detector took it too
        self.assertEqual((got["start"], got["end"]), (930.0, 1000.0))
        got = self.answer({t: self.TEXT for t in [930, 931, *range(940, 946), *range(954, 1000)]}, [], [(930.0, 1000.0)])
        self.assertEqual((got["start"], got["end"]), (954.0, 1000.0))

    def test_a_weak_reading_inside_the_credits_is_no_scene(self):
        for cells in (credits.FAINT, credits.CARD + 10):
            for again, end in ((955, 1000.0), (957, 950.0)):                 # from six seconds on it can be a scene, so the marker stops
                special = {**{t: self.TEXT for t in [*range(930, 950), *range(again, 1000)]}, 953: (cells, 0.9, 0.0)}
                got = self.answer(special, [], [(930.0, 1000.0)])
                self.assertEqual((got["start"], got["end"]), (930.0, end))

    def test_the_first_detector_starts_late(self):
        got = self.answer({t: self.TEXT for t in [*range(930, 950), *range(956, 1000)]}, [], [(948.0, 1000.0)])
        self.assertEqual((got["start"], got["end"]), (930.0, 950.0))
        got = self.answer({t: self.TEXT for t in [*range(930, 950), *range(960, 1000)]}, [], [(960.0, 1000.0)])
        self.assertEqual((got["start"], got["end"]), (930.0, 950.0))

    def test_one_name_and_a_long_pause(self):
        got = self.answer({t: self.TEXT for t in [930, 931, *range(938, 1000)]}, [], [(930.0, 1000.0)])
        self.assertEqual((got["start"], got["end"]), (938.0, 1000.0))

    def test_a_short_find_without_any_text(self):
        self.assertIsNone(self.answer({}, [], [(930.0, 932.0)]))

    def test_a_card_of_a_moment_is_not_the_end(self):
        self.assertIsNone(self.answer({930: self.TEXT, 931: self.TEXT}, [], [(930.0, 932.0)]))

    def test_a_logo_after_the_last_scene(self):
        special = {t: self.TEXT for t in [*range(930, 985), 998, 999]}
        self.assertEqual(self.answer(special, [], [(930.0, 1000.0)])["end"], 985.0)

    def test_one_weak_reading_does_not_hide_the_last_scene(self):
        for weak in ((credits.FAINT, 0.9, 0.0), (0, 0.3, 0.0)):              # a flicker of text, a dim picture
            got = self.answer({**{t: self.TEXT for t in range(930, 992)}, 996: weak}, [], [(930.0, 1000.0)])
            self.assertEqual((got["start"], got["end"]), (930.0, 992.0))
            got = self.answer({**{t: self.TEXT for t in [*range(930, 985), *range(996, 1000)]}, 990: weak}, [], [(930.0, 1000.0)])      # a logo after it
            self.assertEqual((got["start"], got["end"]), (930.0, 985.0))
            for first in (994, 995, 996):                                    # a short last scene
                got = self.answer({**{t: self.TEXT for t in range(930, first)}, 997: weak}, [], [(930.0, 1000.0)])
                self.assertEqual((got["start"], got["end"]), (930.0, float(first)))
            got = self.answer({**{t: self.TEXT for t in [*range(930, 984), *range(992, 1000)]}, 988: weak}, [], [(930.0, 1000.0)])      # a long logo
            self.assertEqual((got["start"], got["end"]), (930.0, 984.0))

    def test_names_that_are_hard_to_read_stay_credits(self):
        for cells in (credits.CARD - 1, credits.CARD + 10):
            weak = (cells, 0.9, 0.0)
            for clear, faint in ((range(970, 972), range(974, 1000, 6)), (range(930, 954), range(956, 1000, 6)),
                                 (range(930, 950), range(952, 1000, 4)), (range(930, 970), range(972, 1000, 4))):
                got = self.answer({**{t: self.TEXT for t in clear}, **dict.fromkeys(faint, weak)}, [], [(float(clear[0]), 1000.0)])
                self.assertEqual(got["start"], float(clear[0]))
                self.assertGreaterEqual(got["end"], clear[-1] + 1.0)         # the clear names are always inside

    WEAK = ((credits.FAINT, 0.9, 0.0), (credits.CARD - 1, 0.9, 0.0), (credits.CARD + 10, 0.9, 0.0), (0, 0.3, 0.0))

    def test_a_pause_near_the_end_of_the_names(self):
        """It looks the same as a last scene before a logo, so it stays outside the marker, which takes the longer card."""
        for weak in self.WEAK:
            for begin, want in ((930, (930.0, 986.0)), (980, (993.0, 1000.0))):
                got = self.answer({**{t: self.TEXT for t in [*range(begin, 986), *range(993, 1000)]}, 989: weak}, [], [(float(begin), 1000.0)])
                self.assertEqual((got["start"], got["end"]), want)
            for begin, pause, at, again in ((982, 984, 986, 992), (980, 982, 986, 992), (980, 984, 988, 993)):
                got = self.answer({**{t: self.TEXT for t in [*range(begin, pause), *range(again, 1000)]}, at: weak}, [], [(float(begin), 1000.0)])
                self.assertEqual((got["start"], got["end"]), (float(again), 1000.0))

    def test_no_scene_beside_a_short_card_or_between_names_is_inside_the_marker(self):
        def names(*spans, **more):
            return {**{t: self.TEXT for a, b in spans for t in range(a, b)}, **{int(k[1:]): v for k, v in more.items()}}
        for weak in self.WEAK:
            for special, segments, want in (
                    (names((980, 986), (994, 1000), t990=weak), [(980.0, 1000.0)], (980.0, 986.0)),
                    (names((972, 978), (984, 988), (996, 1000), t992=weak), [(972.0, 1000.0)], (972.0, 978.0)),
                    (names((930, 970), (978, 1000), t974=weak), [(930.0, 1000.0)], (930.0, 970.0)),
                    (names((930, 979), (987, 1000), t983=weak), [(930.0, 1000.0)], (930.0, 979.0)),
                    (names((930, 989), t989=self.BLACK, t990=self.WEAK[0], t996=weak), [(930.0, 1000.0)], (930.0, 991.0))):
                got = self.answer(special, [], segments)
                self.assertEqual((got["start"], got["end"]), want)

    def test_the_last_second_of_a_scene_may_be_the_weak_one(self):
        for weak in ((credits.FAINT, 0.9, 0.0), (credits.CARD - 1, 0.9, 0.0), (0, 0.3, 0.0)):
            for logo in (996, 988):
                special = {**{t: self.TEXT for t in [*range(930, logo - 6), *range(logo, 1000)]}, logo - 1: weak}
                got = self.answer(special, [], [(930.0, 1000.0)])
                self.assertEqual((got["start"], got["end"]), (930.0, logo - 6.0), (weak, logo))

    def test_a_scene_after_names_that_are_never_clear_is_not_skipped(self):
        for cells in (0, credits.FAINT, 12, credits.CARD - 1, credits.CARD):
            weak = (cells, 0.3, 0.0)                                         # plain cards; only the logo after the scene is easy to read
            for begin, scene, logo in ((978, 986, 994), (930, 982, 996)):
                special = {**dict.fromkeys(range(begin, scene), weak), **{t: self.TEXT for t in range(logo, 1000)}}
                got = self.answer(special, [], [(float(begin), 1000.0)])
                self.assertEqual((got["start"], got["end"]), (float(begin), float(scene)), cells)
        for cells in (12, credits.CARD - 1, credits.CARD):                   # one short card, a pause, then the names
            special = dict.fromkeys([930, 931, *range(938, 1000)], (cells, 0.3, 0.0))
            got = self.answer(special, [], [(930.0, 1000.0)])
            self.assertEqual((got["start"], got["end"]), (938.0, 1000.0), cells)
            for logo in (996, 998):                                          # a scene and a clear logo after them do not take the marker
                special = {**dict.fromkeys([930, 931, *range(938, 982)], (cells, 0.3, 0.0)), **{t: self.TEXT for t in range(logo, 1000)}}
                got = self.answer(special, [], [(930.0, 1000.0)])
                self.assertEqual((got["start"], got["end"]), (938.0, 982.0), (cells, logo))

    def test_a_weak_reading_after_the_names_does_not_cost_the_marker(self):
        music = [(960.0, 1000.0, 0.9)]
        for weak in self.WEAK:
            roll = {**{t: self.TEXT for t in [*range(960, 970), *range(974, 984), *range(988, 991)]}, 996: weak}
            sign = {**{t: self.TEXT for t in range(900, 924)}, 930: self.CUT, 937: self.CUT}      # a text in the story before it
            for special, segments in ((roll, []), ({**roll, **sign}, [(900.0, 922.0)])):
                got = self.answer(special, music, segments)
                self.assertEqual((got["start"], got["end"]), (960.0, 991.0))

    def test_no_second_of_a_last_scene_is_inside_the_marker(self):
        """(first second of the scene, weak reading in it, first second of the logo)"""
        cases = [(990, 993, 997), (988, 991, 995), (991, 994, 997), (984, 988, 992), (984, 988, 993), (983, 987, 991), (985, 990, 996),
                 (994, 999, 1000), (995, 999, 1000), (996, 999, 1000), *((s, 993, 1000) for s in range(988, 993)),
                 *((s, 997, 1000) for s in range(985, 997)), *((990, w, 997) for w in range(991, 996))]
        for weak in self.WEAK:
            for scene, at, logo in cases:
                got = self.answer({**{t: self.TEXT for t in [*range(930, scene), *range(logo, 1000)]}, at: weak}, [], [(930.0, 1000.0)])
                self.assertEqual((got["start"], got["end"]), (930.0, float(scene)), (weak, scene, at, logo))
            moving = {**{t: self.TEXT for t in [*range(930, 985), *range(995, 998)]}, 989: weak}               # a logo that ends in motion
            self.assertEqual(self.answer(moving, [], [(930.0, 1000.0)])["end"], 985.0)
            plain = {**{t: self.TEXT for t in range(930, 983)}, 987: weak, **{t: (0, 0.3, 0.0) for t in range(991, 1000)}}      # one without text
            self.assertEqual(self.answer(plain, [], [(930.0, 1000.0)])["end"], 983.0)


class SideBySide(unittest.TestCase):
    def test_a_long_stretch_gives_the_same_readings_as_one_second_after_the_other(self):
        def frames(path, start, length, fps, w, h):
            """Every chunk delivers one second too many, and that one looks different from the real one. Later chunks answer first."""
            time.sleep(max(0.0, (200 - start) / 4000))
            n = int(length)
            for k in range(n + 1):
                yield np.full((h, w, 3), (int(start) + k) % 200 + (50 if k == n else 0), np.uint8)
        with mock.patch.object(credits.media, "frames", frames), \
                mock.patch.object(credits, "text_map", lambda f: np.full((2, 2), f[0, 0, 0] % 2 == 1)):
            slow, fast = (credits.Tape("x.mkv", 190.5, np.zeros((2, 2), bool)) for _ in range(2))
            for tape in (slow, fast):
                tape.at(189)                                                 # the end of the file is read first
            for t in range(33, 190):
                slow.at(t)
            fast.fetch(33, 190)
            self.assertEqual(fast.data, slow.data)
            self.assertEqual(sorted(fast.data)[0], 20)

    def test_a_reading_that_fails_is_not_swallowed(self):
        def frames(*a):
            raise RuntimeError("the video cannot be read, the file may be damaged")
            yield
        with mock.patch.object(credits.media, "frames", frames):
            tape = credits.Tape("x.mkv", 100.0, None)
            tape.fetch(0, 100)
            self.assertEqual(tape.data, {})                                  # nothing is made up
            with self.assertRaisesRegex(RuntimeError, "damaged"):
                credits.first_scene(tape, 0, 100, 100.0)

    def test_a_chunk_nobody_needs_may_fail(self):
        def frames(path, start, length, fps, w, h):
            """The chunk before 80 delivers second 80 as well, so the chunk that begins there is never needed."""
            if start >= 79:
                raise RuntimeError("the video cannot be read, the file may be damaged")
            for k in range(int(length) + 1):
                yield np.full((h, w, 3), int(start) + k, np.uint8)
        with mock.patch.object(credits.media, "frames", frames), \
                mock.patch.object(credits, "text_map", lambda f: np.full((2, 2), f[0, 0, 0] % 2 == 1)):
            slow, fast = (credits.Tape("x.mkv", 200.0, np.zeros((2, 2), bool)) for _ in range(2))
            for t in range(20, 81):
                slow.at(t)
            fast.fetch(20, 81)
            for t in range(20, 81):
                fast.at(t)
            self.assertEqual(fast.data, slow.data)
            self.assertIn(80, fast.data)
            with self.assertRaisesRegex(RuntimeError, "damaged"):
                fast.at(81)

    def test_a_lost_drive_is_reported_after_a_few_readings(self):
        calls = []

        def frames(path, start, *a):
            calls.append(start)
            raise RuntimeError("reading the video took too long")
            yield
        with mock.patch.object(credits.media, "frames", frames), self.assertRaisesRegex(RuntimeError, "too long"):
            credits.first_scene(credits.Tape("x.mkv", 6000.0, None), 5000, 5800, 6000.0)
        self.assertLessEqual(len(calls), 5)                                  # one per worker and the one that reports it

    def test_after_a_failure_the_rest_is_read_like_before(self):
        def frames(path, start, length, fps, w, h):
            """The first try of the chunk at 60 fails. Every chunk delivers one second too many, which looks different."""
            if start == 59 and not tried:
                tried.append(start)
                raise RuntimeError("reading the video took too long")
            for k in range(int(length) + 1):
                yield np.full((h, w, 3), int(start) + k + (50 if k == int(length) else 0), np.uint8)
        with mock.patch.object(credits.media, "frames", frames), \
                mock.patch.object(credits, "text_map", lambda f: np.full((2, 2), f[0, 0, 0] % 2 == 1)):
            slow, fast = (credits.Tape("x.mkv", 200.0, np.zeros((2, 2), bool)) for _ in range(2))
            tried = [0]                                                      # nothing fails for the slow one
            for t in range(20, 160):
                slow.at(t)
            tried = []
            fast.fetch(20, 160)
            for t in range(20, 160):
                fast.at(t)
            self.assertEqual(tried, [59])
            self.assertEqual(fast.data, slow.data)


class LastSeconds(unittest.TestCase):
    def tape(self, story_from):
        class T:
            data = {t: 0 for t in range(960, 1000)}

            def fetch(self, lo, hi):
                pass

            def at(self, t):
                return (0, 0.8, 0.0) if t >= story_from else (credits.CARD, 0.2, 0.0)
        return T()

    def test_a_scene_after_the_credits_is_not_skipped(self):
        self.assertEqual(credits.first_scene(self.tape(985), 900, 1000.0, 1000.0), 985.0)
        self.assertIsNone(credits.first_scene(self.tape(2000), 900, 1000.0, 1000.0))          # credits to the very end
        self.assertIsNone(credits.first_scene(self.tape(985), 900, 970.0, 1000.0))            # the end was found already
        self.assertEqual(credits.first_scene(self.tape(955), 900, 1000.0, 1000.0), 955.0)     # a long last scene
        cut = self.tape(994)                                                                  # no pictures after 994: that is no scene
        cut.data = dict.fromkeys(range(980, 994), 0)
        self.assertIsNone(credits.first_scene(cut, 900, 1000.0, 1000.0))
        closing = self.tape(985)
        seen = closing.at
        closing.at = lambda t: (0, 0.0, 0.0) if t >= 998 else seen(t)
        self.assertEqual(credits.first_scene(closing, 900, 1000.0, 1000.0), 985.0)            # the file closes with black

    def test_the_longest_matching_folder_wins(self):
        maps = [("/media", "H:/series"), ("/media/private", "D:/private")]
        self.assertEqual(server.local_path("/media/private/a.mkv", maps), "D:/private/a.mkv")
        self.assertEqual(server.local_path("/media/privates/a.mkv", maps), "H:/series/privates/a.mkv")

    def test_folders_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "folders.txt")
            with mock.patch.object(server, "FOLDERS", f):
                self.assertEqual(server.folders(), [])
                with open(f, "w", encoding="utf-8") as h:
                    h.write("# note\n/media = H:/series\nbroken line\n")
                self.assertEqual(server.local_path("/media/a.mkv", server.folders()), "H:/series/a.mkv")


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
        with mock.patch.multiple(shared, equal_frames=mock.Mock(return_value=[np.concatenate([titles, story])] * 2),
                                 lettered=lambda path, lo, length, fps: np.ones(int(length * fps) + 1, bool)):
            self.assertEqual(shared.opening_last("x.mkv", 100.0, [("a", 0), ("b", 0)]), 100.0)

    def test_titles_that_go_on_after_the_shared_sound(self):
        def frames(path, pairs, lo, length, fps, soft):       # the same picture until second 170, the shared sound ends at 100
            return [np.arange(lo, lo + length, 1 / fps) < 170] * 2
        with mock.patch.multiple(shared, equal_frames=frames, lettered=lambda path, lo, length, fps: np.ones(int(length * fps) + 1, bool)):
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
                                 opening_last=mock.Mock(return_value=None), opening_edge=lambda p, t, kind, d, exact=False, pairs=(): (t, "cut")):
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

    def test_a_long_fade_in_from_black_is_not_skipped(self):
        import refine
        def clip(black):                                   # titles, black, story; the shared picture ends 3 s into the clip
            f = np.full((12 * refine.FPS, refine.H, refine.W), 120, np.int16)
            f[3 * refine.FPS:int((3 + black) * refine.FPS)] = 0
            return f
        for black, want in ((2, 102.0), (3, 103.0), (8, 104.0)):
            f = clip(black)
            with mock.patch.multiple(refine, frames=mock.Mock(return_value=f), lettered=mock.Mock(return_value=f.max(axis=(1, 2)) >= refine.LETTERING)):
                self.assertAlmostEqual(refine.opening_edge("x.mkv", 100.0, "end", 3000.0, exact=True)[0], want, delta=0.1)

    def test_small_lettering_on_black_is_still_a_title(self):
        def frames(path, pairs, lo, length, fps, soft):    # equal until 110; a tiny line of text on black from 104 on
            return [np.arange(lo, lo + length, 1 / fps) < 110] * 2
        def grab(path, lo, length, fps=shared.FPS):
            f = np.zeros((int(round(length * fps)), shared.H, shared.W), np.uint8)
            f[:, 20, 30:33] = 85
            return f
        with mock.patch.multiple(shared, equal_frames=frames, lettered=lambda path, lo, length, fps: grab(path, lo, length, fps).max(axis=(1, 2)) >= refine.LETTERING):
            self.assertAlmostEqual(shared.opening_last("x.mkv", 100.0, [("a", 0), ("b", 0)]), 110.0, delta=0.3)

    def test_the_name_of_the_episode_on_black_is_skipped_too(self):
        import refine
        f = np.full((19 * refine.FPS, refine.H, refine.W), 120, np.int16)      # titles, 12 s black with a small line at 8 to 11 s, story
        f[3 * refine.FPS:15 * refine.FPS] = 0
        f[10 * refine.FPS:14 * refine.FPS, 20, 30:33] = 85
        with mock.patch.multiple(refine, frames=mock.Mock(return_value=f), lettered=mock.Mock(return_value=f.max(axis=(1, 2)) >= refine.LETTERING)):
            self.assertAlmostEqual(refine.opening_edge("x.mkv", 100.0, "end", 3000.0, pairs=[("a", 0), ("b", 0)])[0], 112.0, delta=0.1)

    def test_a_date_in_the_story_is_not_skipped(self):
        F = refine.FPS
        name, date = slice(4 * F, 8 * F), slice(11 * F, 14 * F)
        lit = np.zeros(16 * F, bool); lit[name] = lit[date] = True
        named = np.zeros(16 * F, bool); named[name] = True
        self.assertEqual(refine.after_cards(lit, [named] * 3, 1 * F, 16 * F), (8 * F - 1, 11 * F))     # the name, then stop before the date
        only = np.zeros(16 * F, bool); only[date] = True
        self.assertEqual(refine.after_cards(only, [named] * 3, 1 * F, 16 * F), (1 * F, 11 * F))        # only this episode shows it: story
        self.assertEqual(refine.after_cards(np.zeros(16 * F, bool), [], 1 * F, 16 * F), (1 * F, 16 * F))

    def test_black_after_the_titles_is_not_a_title(self):
        def frames(path, pairs, lo, length, fps, soft):    # equal until 110, black in every episode from 104 on
            return [np.arange(lo, lo + length, 1 / fps) < 110] * 2
        def grab(path, lo, length, fps=shared.FPS):
            t = np.arange(lo, lo + length - 1e-6, 1 / fps)
            return np.where(t < 104, 120, 0)[:, None, None] * np.ones((1, shared.H, shared.W), np.uint8)
        with mock.patch.multiple(shared, equal_frames=frames, lettered=lambda path, lo, length, fps: grab(path, lo, length, fps).max(axis=(1, 2)) >= refine.LETTERING):
            self.assertAlmostEqual(shared.opening_last("x.mkv", 100.0, [("a", 0), ("b", 0)]), 104.0, delta=0.3)

    def whole_way(self, kind):
        """find_intro() on drawn videos: the same titles from 60 to 100 in every episode, then what `kind` says."""
        import zlib
        import media
        dates = {"date": (102, 105, 110), "early date": (101, 105, 110), "date in long black": (102, 105, 127)}

        begin = 84 if kind.startswith("short opening") else 60

        def video(path, start, length, fps, w, h, gray=False, bars=False):
            for k in range(int(round(length * fps))):
                t = start + k / fps + 1e-6
                me = path == "x.mkv"
                if begin <= t < {"early story": 99, "short black": 99, "own shot": 96, "music over story": 96, "long music over story": 92, "short opening": 95, "short opening into story": 95, "short opening into black": 95}.get(kind, 100):
                    seed = int(t * 2)
                elif (kind == "early story" and 99 <= t < 104) or (kind == "short opening into story" and t >= 95) or (kind == "short black" and t >= 99 and not (me and 101 <= t < 102)):
                    seed = zlib.crc32(path.encode())
                elif (kind == "common again" and 104 <= t < 108) or (kind == "own shot" and 101 <= t < 108):
                    seed = int(t * 2)
                elif (kind in dates and 100 <= t < dates[kind][2]) or (kind in ("late black", "early story") and me and 104 <= t < 110) \
                        or (kind == "short black" and me and 101 <= t < 102) or (kind == "short opening into black" and 100 <= t < 102) or (kind in ("name and date", "name touching date") and 100 <= t < 110):
                    f = np.zeros((h, w), np.uint8)
                    if (kind == "name and date" and (101 <= t < 103 or (me and 103.5 <= t < 106))) \
                            or (kind == "name touching date" and (101 <= t < 104 or (me and 104 <= t < 106))):
                        f[int(h * .5), int(w * (.3 if me else .5)):int(w * (.45 if me else .7))] = 200
                    if kind in dates and me and dates[kind][0] <= t < dates[kind][1]:
                        f[int(h * .55), int(w * .4):int(w * .55)] = 200
                    yield f
                    continue
                else:
                    seed = zlib.crc32(path.encode()) + int(t)
                yield np.kron(np.random.default_rng(seed).integers(30, 220, (9, 16)), np.ones((h // 9, w // 16))).astype(np.uint8)
        pairs = [("a.mkv", 0.0), ("b.mkv", 0.0), ("c.mkv", 0.0)]
        with mock.patch.object(media, "frames", video), \
             mock.patch.multiple(skipmark, exact_runs=mock.Mock(return_value=[]), opening_pairs=mock.Mock(return_value=pairs),
                                 consensus=mock.Mock(return_value=(begin - intro.LAG, 100 - intro.LAG, 3))):
            return skipmark.find_intro("x.mkv", 2600.0, [], [(f, None) for f, _ in pairs])

    def test_whole_way_a_date_only_this_episode_has_stays(self):
        self.assertAlmostEqual(self.whole_way("date")["end"], 102.0, delta=0.3)

    def test_whole_way_other_dates(self):
        self.assertAlmostEqual(self.whole_way("early date")["end"], 101.0, delta=0.3)
        self.assertAlmostEqual(self.whole_way("date in long black")["end"], 102.0, delta=0.3)

    def test_whole_way_a_date_right_after_the_name_of_the_episode_stays(self):
        self.assertAlmostEqual(self.whole_way("name and date")["end"], 103.5, delta=0.3)

    def test_whole_way_a_date_that_touches_the_name_stays(self):
        self.assertAlmostEqual(self.whole_way("name touching date")["end"], 104.0, delta=0.4)

    def test_whole_way_a_short_black_gap_after_the_first_shot(self):
        self.assertAlmostEqual(self.whole_way("short black")["end"], 99.0, delta=0.5)

    def test_whole_way_a_short_opening_with_a_last_shot_of_its_own_is_kept(self):
        got = self.whole_way("short opening")
        self.assertAlmostEqual(got["start"], 84.0, delta=0.5)
        self.assertGreaterEqual(got["end"], 96.0)

    def test_whole_way_a_short_opening_that_fades_to_black_is_kept(self):
        got = self.whole_way("short opening into black")
        self.assertAlmostEqual(got["start"], 84.0, delta=0.5)
        self.assertAlmostEqual(got["end"], 102.0, delta=0.3)

    def test_whole_way_a_short_opening_that_runs_into_the_story_gets_no_marker(self):
        self.assertIsNone(self.whole_way("short opening into story"))

    def test_whole_way_music_goes_on_for_many_seconds(self):
        self.assertAlmostEqual(self.whole_way("long music over story")["end"], 92.0, delta=0.5)

    def test_whole_way_music_goes_on_for_seconds(self):
        self.assertAlmostEqual(self.whole_way("music over story")["end"], 96.0, delta=0.5)

    def test_whole_way_music_over_the_first_scene(self):
        self.assertAlmostEqual(self.whole_way("early story")["end"], 99.0, delta=0.5)

    def test_whole_way_a_shot_of_its_own_before_the_music_ends(self):
        self.assertLess(self.whole_way("own shot")["end"], 101.5)

    def test_whole_way_equal_pictures_after_a_scene_are_not_followed(self):
        self.assertAlmostEqual(self.whole_way("common again")["end"], 100.0, delta=0.3)

    def test_whole_way_a_black_gap_later_in_the_story_is_not_the_end(self):
        self.assertAlmostEqual(self.whole_way("late black")["end"], 100.0, delta=0.3)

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
        with mock.patch.multiple(refine, frames=mock.Mock(return_value=clip), lettered=mock.Mock(return_value=clip.max(axis=(1, 2)) >= refine.LETTERING)):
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
        with mock.patch.multiple(skipmark, CACHE=os.path.join(folder, "cache"), duration_of=lambda p: 2600.0, neighbours=lambda p, trouble=None: ["n.mkv"],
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


class Model(unittest.TestCase):
    def fetch(self, *answers):
        """answers: what the servers give one after the other, an error or the content. Returns exit code, addresses asked, file content."""
        asked, left = [], iter(answers)

        def urlopen(url, timeout):
            asked.append(url)
            got = next(left)
            if isinstance(got, Exception):
                raise got
            return io.BytesIO(got)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "model.pb")
            with mock.patch.multiple(get_model, MODEL=path, SHA256=hashlib.sha256(b"right").hexdigest()), \
                    mock.patch.object(get_model.urllib.request, "urlopen", urlopen), mock.patch.object(get_model.time, "sleep"), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = get_model.main()
            content = None
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    content = f.read()
            return code, asked, content

    def test_a_busy_or_wrong_server_gives_way_to_the_other(self):
        one, two = get_model.URLS
        self.assertEqual(self.fetch(b"right"), (0, [one], b"right"))
        self.assertEqual(self.fetch(OSError("503"), b"right"), (0, [one, two], b"right"))
        self.assertEqual(self.fetch(b"wrong", b"right"), (0, [one, two], b"right"))
        self.assertEqual(self.fetch(*[OSError("503")] * 6, b"right"), (0, [one, two] * 3 + [one], b"right"))
        self.assertEqual(self.fetch(*[OSError("503")] * 8), (1, [one, two] * 4, None))
        self.assertEqual(self.fetch(*[b"wrong"] * 8), (1, [one, two] * 4, None))

    def test_setup_uses_the_same_servers_and_fingerprint(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "installer", "skipmark.iss"), encoding="utf-8-sig") as f:
            script = f.read()
        for value in (*get_model.URLS, get_model.SHA256):
            self.assertIn('"%s"' % value, script)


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
