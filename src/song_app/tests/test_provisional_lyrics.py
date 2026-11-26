"""Provisional lyrics from the page text: lines, lyric lines, cleaning, syllables, import boxes.

The boxes are RapidOCR's reading of "My Soul Waits for God" (system 1 of page 1 and
system 3 of page 2), with the text and confidence it gave and each box placed at
the height of the line it was found on.
"""
from src.song_app import provisional_lyrics as pl
from src.song_app.page_text import TextBox


def box(text, conf, middle, left, page=1, height=0.010):
    return TextBox(page=page, top=middle - height / 2, bottom=middle + height / 2,
                   left=left, right=left + 0.05, conf=conf, text=text)


SYSTEM_1 = [
    box("Refrain", 1.00, 0.152, 0.20),
    box("S, A, Assembly", 0.99, 0.166, 0.20),
    box("mp", 1.00, 0.179, 0.25),
    box("In", 1.00, 0.241, 0.30),
    box("si - lence", 0.98, 0.241, 0.36),
    box("my", 1.00, 0.241, 0.47),
    box("soul waits", 1.00, 0.241, 0.55),
    box("for", 1.00, 0.241, 0.67),
    box("God.", 1.00, 0.241, 0.73),
    box("3rdRe/cum", 0.72, 0.254, 0.20),
    box("个amo", 0.66, 0.254, 0.30),
    box("T, B mp", 0.97, 0.263, 0.20),
]
BAND_1 = {"index": 1, "page": 1, "top": 0.148, "bottom": 0.314}

SYSTEM_3 = [
    box("Verses (Solo or Section)", 0.99, 0.062, 0.20, page=2),
    box("Last time", 0.99, 0.074, 0.20, page=2),
    box("mp", 1.00, 0.074, 0.40, page=2),
    box("1.In", 1.00, 0.128, 0.40, page=2),
    box("God.", 0.94, 0.128, 0.50, page=2),
    box("a - lone I", 0.92, 0.128, 0.60, page=2),
    box("will sur -", 0.98, 0.128, 0.70, page=2),
    box("God.", 1.00, 0.141, 0.30, page=2),
    box("2. In", 0.93, 0.141, 0.40, page=2),
    box("God.", 0.90, 0.141, 0.50, page=2),
    box("I", 0.99, 0.141, 0.55, page=2),
    box("find", 1.00, 0.141, 0.60, page=2),
    box("my com -", 0.96, 0.141, 0.70, page=2),
    box("sJus", 0.51, 0.154, 0.30, page=2),
    box("3.In", 1.00, 0.154, 0.40, page=2),
    box("God", 1.00, 0.154, 0.50, page=2),
    box("is", 1.00, 0.154, 0.55, page=2),
    box("my", 1.00, 0.154, 0.60, page=2),
    box("moun - tain of", 0.97, 0.154, 0.70, page=2),
    box("PIN", 0.90, 0.166, 0.40, page=2),
    box("0", 0.51, 0.181, 0.30, page=2),
    box("8", 1.00, 0.181, 0.60, page=2),
    box("opt.", 1.00, 0.208, 0.20, page=2),
]
BAND_3 = {"index": 3, "page": 2, "top": 0.051, "bottom": 0.221}

VOCABULARY = {"mf": "dynamics", "mp": "dynamics", "opt.": "who sings", "D.S.": "jumps"}
PART_IDS = {"S1": 1, "A1": 2, "T1": 3, "B1": 4}


def texts(line):
    return [b.text for b in line]


# Vocabulary

def test_vocabulary_loads_each_term_with_its_group(tmp_path):
    path = tmp_path / "vocabulary.yaml"
    path.write_text(
        "entries:\n"
        "  - {palette: Dynamics, name: mf, kind: dynamics, text: [mf], lyrics_drop: true}\n"
        "  - {palette: Dynamics, name: mp, kind: dynamics, text: [mp], lyrics_drop: true}\n"
        "  - {palette: 'Repeats & jumps', name: D.S., kind: jumps, text: [D.S.], lyrics_drop: true}\n"
        "  - {palette: Tempo, name: Andante, kind: tempo, text: [Andante], lyrics_drop: false}\n",
        encoding="utf-8")
    assert pl.load_vocabulary(str(path)) == {"mf": "dynamics", "mp": "dynamics", "D.S.": "jumps"}


def test_an_empty_vocabulary_file_gives_an_empty_list(tmp_path):
    path = tmp_path / "vocabulary.yaml"
    path.write_text("", encoding="utf-8")
    assert pl.load_vocabulary(str(path)) == {}


def test_the_shipped_vocabulary_loads():
    assert isinstance(pl.load_vocabulary(pl.VOCABULARY_PATH), dict)


# Lines

def test_boxes_at_one_height_form_one_line_read_left_to_right():
    lines = pl.lines_of(pl.boxes_in_band(SYSTEM_1, BAND_1))
    assert ["In", "si - lence", "my", "soul waits", "for", "God."] in [texts(l) for l in lines]


def test_the_pencil_boxes_below_the_lyrics_are_a_line_of_their_own():
    lines = pl.lines_of(pl.boxes_in_band(SYSTEM_1, BAND_1))
    assert ["3rdRe/cum", "个amo"] in [texts(l) for l in lines]


def test_boxes_outside_the_band_or_on_another_page_are_left_out():
    outside = box("To Verses", 1.00, 0.498, 0.80)
    other_page = box("hav - en, hold", 0.96, 0.241, 0.30, page=2)
    inside = pl.boxes_in_band(SYSTEM_1 + [outside, other_page], BAND_1)
    assert outside not in inside and other_page not in inside


# Lyric line or not

def test_six_boxes_at_high_confidence_are_lyrics():
    assert pl.is_lyric_line([b for b in SYSTEM_1 if abs(pl.middle(b) - 0.241) < 0.001])


def test_a_single_label_is_not_lyrics():
    assert not pl.is_lyric_line([SYSTEM_1[0]])


def test_two_pencil_boxes_are_not_lyrics():
    assert not pl.is_lyric_line([b for b in SYSTEM_1 if abs(pl.middle(b) - 0.254) < 0.001])


# Cleaning a line

def test_a_split_word_is_joined():
    assert pl.clean_line("si - lence my soul", {}) == "si-lence my soul"


def test_a_word_split_at_the_line_end_keeps_its_dash():
    assert pl.clean_line("I stand un shak -", {}) == "I stand un shak-"


def test_an_extender_after_punctuation_is_dropped():
    assert pl.clean_line("waits for God.-", {}) == "waits for God."


def test_an_em_dash_extender_after_punctuation_is_dropped():
    assert pl.clean_line("hope,— my faith,", {}) == "hope, my faith,"


def test_a_verse_number_at_the_start_is_dropped():
    assert pl.clean_line("2. In God", {}) == "In God"


def test_a_verse_number_with_no_space_after_it_is_dropped():
    assert pl.clean_line("1.In God.", {}) == "In God."


def test_a_verse_number_with_junk_before_it_is_dropped():
    assert pl.clean_line("sJus 3.In God is my", {}) == "In God is my"


def test_a_notation_word_in_the_vocabulary_is_taken_out():
    assert pl.clean_line("mp In si - lence", VOCABULARY) == "In si-lence"


def test_with_an_empty_vocabulary_a_notation_word_stays():
    assert pl.clean_line("mp In si - lence", {}) == "mp In si-lence"


# Syllables

def test_syllables_of_a_whole_line():
    assert pl.syllable_count("In si-lence my soul waits for God.") == 8


def test_a_word_carried_to_the_next_system_is_one_syllable_here():
    assert pl.syllable_count("sur-") == 1


def test_a_held_note_is_one_slot():
    assert pl.syllable_count("e-lei- _ _ son") == 5


# Check against slots

def test_seven_syllables_against_eight_slots_is_flagged():
    assert not pl.fits("si-lence my soul waits for God.", 8)


def test_eight_syllables_against_eight_slots_is_not_flagged():
    assert pl.fits("In si-lence my soul waits for God.", 8)


# A system's lyric lines

def test_a_refrain_system_has_one_lyric_line():
    assert pl.system_lyrics(SYSTEM_1, BAND_1, VOCABULARY) == ["In si-lence my soul waits for God."]


def test_a_verse_system_has_its_verses_top_to_bottom():
    assert pl.system_lyrics(SYSTEM_3, BAND_3, VOCABULARY) == [
        "In God. a-lone I will sur-",
        "In God. I find my com-",
        "In God is my moun-tain of",
    ]


# Import boxes

def test_one_line_goes_to_every_part_whose_slots_it_fits():
    capacities = {"S1": 8, "A1": 8, "T1": 7, "B1": 7}
    boxes = pl.import_boxes(["In si-lence my soul waits for God."], capacities, PART_IDS)
    assert boxes == {1: {"1": "In si-lence my soul waits for God.",
                         "2": "In si-lence my soul waits for God."}}


def test_several_lines_become_verses_in_order():
    capacities = {"S1": 4, "A1": 0, "T1": 0, "B1": 0}
    boxes = pl.import_boxes(["In God my com-", "In God moun-tain"], capacities, PART_IDS)
    assert boxes == {1: {"1": "In God my com-"}, 2: {"1": "In God moun-tain"}}


def test_a_part_with_no_box_in_the_system_gets_nothing():
    capacities = {"S1": 4, "A1": 0}
    boxes = pl.import_boxes(["In God my com-"], capacities, PART_IDS)
    assert "2" not in boxes[1]


def test_keys_are_staff_ids():
    capacities = {"S1": 2, "A1": 2, "T1": 2, "B1": 2}
    boxes = pl.import_boxes(["si-lence"], capacities, PART_IDS)
    assert set(boxes[1]) == {"1", "2", "3", "4"}
