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
            ["Research", "Trinity College Dublin", "MA", "Education & Digital Learning", "2013-2017", "Open Path Learning"],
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

    def test_a_table_of_skills_gives_one_row_for_each_column(self):
        # resume_019: "Design for" and "manufacture" were once separated by "FEA" of the next column
        lines = [
            (142, 1475, 383, 1513, "Mechanical design"), (142, 1513, 461, 1550, "GD&T, Design for"),
            (142, 1547, 290, 1582, "manufacture"), (614, 1475, 727, 1511, "Analysis"),
            (614, 1511, 1043, 1547, "FEA, Thermal analysis"), (1072, 1471, 1186, 1514, "Delivery"),
            (1073, 1511, 1446, 1550, "Prototyping, Reports"),
            (142, 1620, 330, 1655, "Certifications"),  # below the table, outside every region
        ]
        table = (142, 1468, 1514, 1583, "table")
        self.assertEqual(
            order_lines(lines, [table]).split("\n"),
            ["Mechanical design: GD&T, Design for manufacture", "Analysis: FEA, Thermal analysis", "Delivery: Prototyping, Reports",
             "Certifications"],
        )

    def test_cells_of_a_table_without_commas_stay_apart(self):
        # resume_049: "Agile Scrum" was once split, because "Docker Agile Scrum Golang" shows no limits
        lines = [
            (122, 666, 182, 707, "Jira"), (127, 706, 233, 744, "Docker"), (603, 670, 892, 701, "CI/CD (Gitlab, Jenkins)"),
            (600, 709, 764, 745, "Agile Scrum"), (1069, 667, 1177, 704, "Ansible"), (1069, 704, 1176, 747, "Golang"),
        ]
        self.assertEqual(
            order_lines(lines, [(120, 624, 1190, 786, "table")]).split("\n"),
            ["Jira | Docker", "CI/CD (Gitlab, Jenkins) | Agile Scrum", "Ansible | Golang"],
        )

    def test_an_entry_with_its_date_on_the_right_is_read_across(self):
        # resume_018: the layout model calls this a table too
        lines = [
            (141, 1349, 437, 1383, "University of Edinburgh"), (1464, 1353, 1530, 1389, "MSc"),
            (143, 1388, 353, 1419, "Clinical Research"), (1368, 1390, 1527, 1425, "2013-2017"),
        ]
        self.assertEqual(
            order_lines(lines, [(140, 1342, 1535, 1431, "table")]), "University of Edinburgh MSc\nClinical Research 2013-2017"
        )


if __name__ == "__main__":
    unittest.main()
