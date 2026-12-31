"""Reading order of OCR lines, with positions measured on real pages: python -m unittest discover tests"""
import unittest

from ris.read import order_lines


class OrderLinesTest(unittest.TestCase):
    def test_right_aligned_text_outside_every_region_stays_with_its_entry(self):
        # resume_048: the layout model has no region for "MA", which used to go to the top of the page
        lines = [
            (74, 640, 205, 683, "Research"),
            (75, 865, 368, 900, "Trinity College Dublin"),
            (494, 903, 550, 944, "MA"),
            (72, 947, 439, 985, "Education & Digital Learning"),
            (388, 990, 546, 1025, "2013-2017"),
            (615, 900, 904, 940, "Open Path Learning"),
        ]
        regions = [(73, 635, 205, 690), (74, 863, 370, 904), (73, 946, 546, 1027), (611, 895, 909, 945)]
        self.assertEqual(
            order_lines(lines, regions).split("\n"),
            ["Research", "Trinity College Dublin", "Education & Digital Learning", "MA", "2013-2017", "Open Path Learning"],
        )

    def test_date_in_the_right_column_is_not_taken_by_the_sidebar(self):
        lines = [(70, 100, 300, 130, "Sidebar"), (600, 104, 900, 134, "Acme"), (1400, 100, 1500, 130, "2024")]
        regions = [(60, 90, 310, 140), (590, 95, 910, 140)]
        self.assertEqual(order_lines(lines, regions), "Sidebar\nAcme 2024")

    def test_title_at_the_top_of_a_column_stays_in_that_column(self):
        # resume_027: "Senior Product Owner" was once joined to the "SKILLS" heading of the left column
        lines = [
            (70, 100, 200, 130, "SKILLS"), (600, 60, 800, 90, "EXPERIENCE"),
            (600, 102, 950, 132, "Senior Product Owner"), (600, 140, 1500, 170, "Own the product vision"),
        ]
        regions = [(60, 95, 210, 135), (595, 55, 805, 95), (595, 138, 1510, 175)]
        self.assertEqual(order_lines(lines, regions), "SKILLS\nEXPERIENCE\nSenior Product Owner\nOwn the product vision")

    def test_date_waits_for_a_title_that_is_also_outside_every_region(self):
        # resume_046: the date is slightly higher than its title and once went to the left column
        lines = [
            (70, 100, 300, 130, "Communication"), (1300, 98, 1450, 128, "Nov 2023"),
            (600, 102, 950, 132, "Machine Learning Engineer"), (600, 60, 800, 90, "EXPERIENCE"),
            (600, 140, 1500, 170, "Built models"),
        ]
        regions = [(60, 95, 310, 135), (595, 55, 805, 95), (595, 138, 1510, 175)]
        self.assertEqual(
            order_lines(lines, regions), "Communication\nEXPERIENCE\nMachine Learning Engineer Nov 2023\nBuilt models"
        )

    def test_columns_of_close_lines_are_read_one_by_one(self):
        lines = [
            (0, 0, 200, 30, "Mechanical design"), (400, 0, 500, 30, "Analysis"),
            (0, 32, 300, 62, "SolidWorks, Design for"), (400, 32, 700, 62, "FEA, Thermal analysis"),
            (0, 64, 150, 94, "manufacture"),
        ]
        self.assertEqual(
            order_lines(lines, [(0, 0, 700, 94)]).split("\n"),
            ["Mechanical design", "SolidWorks, Design for", "manufacture", "Analysis", "FEA, Thermal analysis"],
        )

    def test_a_date_broken_over_two_lines_is_joined_again(self):
        lines = [
            (0, 0, 400, 30, "Product Owner - Carraway"), (600, 0, 800, 30, "Jun 2021 - Aug"),
            (0, 32, 200, 62, "Studio"), (600, 32, 660, 62, "2022"),
        ]
        self.assertEqual(
            order_lines(lines, [(0, 0, 800, 62)]), "Product Owner - Carraway\nStudio\nJun 2021 - Aug\n2022"
        )

    def test_dates_of_several_entries_stay_with_their_entries(self):
        for gap in (2, 20):  # entries close together, and entries with an empty band between them
            second = 62 + gap
            lines = [
                (0, 0, 300, 30, "MSc"), (600, 0, 700, 30, "2015"), (0, 32, 300, 62, "Hanse"),
                (0, second, 300, second + 30, "BSc"), (600, second, 700, second + 30, "2011"),
                (0, second + 32, 300, second + 62, "Riga"),
            ]
            text = order_lines(lines, [(0, 0, 700, second + 62)])
            self.assertLess(text.index("2015"), text.index("BSc"))
            self.assertLess(text.index("BSc"), text.index("2011"))


if __name__ == "__main__":
    unittest.main()
