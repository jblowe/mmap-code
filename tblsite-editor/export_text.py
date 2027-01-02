"""The wording of the exported Word documents. Edit here, then commit and deploy.

No names of people or places belong in this file: the book finds those for its
index each time it is made.
"""

# ---------------------------------------------------------------- the book
BOOK_FILE = "00 MMAP village stories.docx"

TITLE_LO = "ເລື່ອງເລົ່າຈາກໝູ່ບ້ານ"
TITLE_EN = "Village Stories"
PROJECT_LO = "ໂຄງການຄົ້ນຄວ້າບູຮານວິທະຍາລ້ອງແມ່ນໍ້າຂອງຕອນກາງ (MMAP)"
PROJECT_EN = "Middle Mekong Archaeology Project (MMAP)"

CONTENTS = ("ສາລະບານ", "Contents")
INTRODUCTION = ("ບົດນໍາ", "Introduction")
# placeholders: one string per paragraph
INTRODUCTION_TEXT_LO = [
    "[ຂໍ້ຄວາມຊົ່ວຄາວ] ປຶ້ມນີ້ລວບລວມເລື່ອງເລົ່າທີ່ໂຄງການ MMAP ໄດ້ເກັບກໍາຈາກໝູ່ບ້ານຕ່າງໆ.",
    "[ຂໍ້ຄວາມຊົ່ວຄາວ] ບົດນໍາຈະຖືກຂຽນໃນພາຍຫຼັງ.",
]
INTRODUCTION_TEXT_EN = [
    "[Placeholder] This book gathers the stories that the Middle Mekong Archaeology Project "
    "recorded in villages.",
    "[Placeholder] The introduction is still to be written.",
]

# ---------------------------------------------------------------- each story
REVIEWED = "Reviewed: "
YES, NO = "yes", "no"
EXPORTED = "Exported: "
TRANSLATION_NOTE = "Translation note: "
NONE_RECORDED = ("ບໍ່ມີຂໍ້ມູນ", "None recorded")

# (what goes under it, Lao heading, English heading), numbered in this order
SECTIONS = [
    ("informant", "ຜູ້ໃຫ້ຂໍ້ມູນ", "Names, ages, occupations of informants"),
    ("History_Settlement", "ຄວາມເປັນມາຂອງການຕັ້ງຖິ່ນຖານ, ຄວາມເປັນເຈົ້າຂອງພື້ນທີ່, ການນໍາໃຊ້ພື້ນທີ່ ແລະ ຂອບເຂດອ້ອມຮອບ",
     "History of settlement, ownership, and uses of site and surrounding area"),
    ("Archaeological_Sites", "ແຫຼ່ງບູຮານວິທະຍາ", "Archaeological sites reported"),
    ("Surveyed_Sites", "ແຫຼ່ງບູຮານວິທະຍາທີ່ໄດ້ທໍາການສໍາຫຼວດ", "Archaeological sites surveyed"),
    ("linked", "ແຫຼ່ງບູຮານວິທະຍາທີ່ເຊື່ອມໂຍງໃນຖານຂໍ້ມູນ MMAP", "Archaeological sites linked in MMAP database"),
    ("Archaeological_Evidence", "ຫຼັກຖານທາງບູຮານວິທະຍາ", "Archaeological evidence"),
    ("interviewer", "ຜູ້ສໍາພາດ", "Interviewers"),
    ("date", "ວັນທີ, ເດືອນ, ປີ ສໍາພາດ", "Interview date"),
]

# ---------------------------------------------------------------- the index
INDEX = ("ດັດຊະນີຊື່ສະເພາະ", "Index of Proper Names")
PEOPLE_HEADING = ("ບຸກຄົນ", "People")
PLACES_HEADING = ("ສະຖານທີ່", "Places")
OTHER_HEADING = ("ອື່ນໆ", "Other names")
