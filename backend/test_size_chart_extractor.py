import os
import sys
import unittest

# Ensure backend folder is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from extractors.size_chart_extractor import SizeChartExtractor

class TestSizeChartExtractor(unittest.TestCase):
    def setUp(self):
        self.extractor = SizeChartExtractor()

    def test_1_valid_size_chart_inches(self):
        """Test 1: Valid size chart with dimensions in inches (Synthetic fixture)."""
        html_fixture = """
        <!DOCTYPE html>
        <html>
        <body>
            <div id="size-chart">
                <h3>Size Chart (in inches)</h3>
                <table>
                    <thead>
                        <tr>
                            <th>Size</th>
                            <th>Chest (in)</th>
                            <th>Waist (in)</th>
                            <th>Shoulder (in)</th>
                            <th>Hip (in)</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr><td>S</td><td>34-36</td><td>28-30</td><td>16.5</td><td>36-38</td></tr>
                        <tr><td>M</td><td>38-40</td><td>32-34</td><td>17.5</td><td>40-42</td></tr>
                        <tr><td>L</td><td>42-44</td><td>36-38</td><td>18.5</td><td>44-46</td></tr>
                    </tbody>
                </table>
            </div>
        </body>
        </html>
        """
        res = self.extractor.extract_size_chart(html_fixture)
        self.assertTrue(res["is_available"])
        self.assertEqual(res["original_unit"], "in")
        self.assertEqual(res["normalized_unit"], "cm")
        self.assertEqual(len(res["sizes"]), 3)

        s_size = res["sizes"][0]
        self.assertEqual(s_size["size"], "S")
        self.assertIn("chest", s_size["measurements"])
        self.assertIn("waist", s_size["measurements"])
        self.assertIn("shoulder", s_size["measurements"])
        self.assertIn("hip", s_size["measurements"])

        # Check conversion: 34 inches -> 86.36 cm, 36 inches -> 91.44 cm
        chest_meas = s_size["measurements"]["chest"]
        self.assertEqual(chest_meas["original_min"], 34.0)
        self.assertEqual(chest_meas["original_max"], 36.0)
        self.assertEqual(chest_meas["normalized_min"], 86.36)
        self.assertEqual(chest_meas["normalized_max"], 91.44)

        print("[PASS] Test 1: Valid size chart (inches) extracted and normalized correctly.")

    def test_2_missing_size_chart(self):
        """Test 2: Page with no size chart table (Synthetic fixture)."""
        html_fixture = """
        <!DOCTYPE html>
        <html>
        <body>
            <h1>Product Title</h1>
            <p>Description without size table.</p>
        </body>
        </html>
        """
        res = self.extractor.extract_size_chart(html_fixture)
        self.assertFalse(res["is_available"])
        self.assertEqual(res["message"], "Size chart unavailable")
        self.assertEqual(res["sizes"], [])
        print("[PASS] Test 2: Missing size chart safely handled.")

    def test_3_incomplete_size_chart(self):
        """Test 3: Incomplete size chart with only Size and Chest (Synthetic fixture)."""
        html_fixture = """
        <!DOCTYPE html>
        <html>
        <body>
            <table class="size-guide">
                <tr><th>Size</th><th>Chest (cm)</th></tr>
                <tr><td>S</td><td>90</td></tr>
                <tr><td>M</td><td>100</td></tr>
            </table>
        </body>
        </html>
        """
        res = self.extractor.extract_size_chart(html_fixture)
        self.assertTrue(res["is_available"])
        self.assertEqual(res["original_unit"], "cm")
        self.assertEqual(res["normalized_unit"], "cm")
        self.assertEqual(len(res["sizes"]), 2)

        s_size = res["sizes"][0]
        self.assertIn("chest", s_size["measurements"])
        self.assertNotIn("waist", s_size["measurements"])
        self.assertNotIn("shoulder", s_size["measurements"])

        chest_meas = s_size["measurements"]["chest"]
        self.assertEqual(chest_meas["normalized_min"], 90.0)
        self.assertEqual(chest_meas["normalized_max"], 90.0)
        print("[PASS] Test 3: Incomplete size chart extracted without error.")

    def test_4_different_units_cm(self):
        """Test 4: Size chart explicitly in cm (Synthetic fixture)."""
        html_fixture = """
        <!DOCTYPE html>
        <html>
        <body>
            <table>
                <tr><th>Size Label</th><th>Waist (cm)</th><th>Hip (cm)</th></tr>
                <tr><td>30</td><td>76-78</td><td>92-94</td></tr>
                <tr><td>32</td><td>81-83</td><td>97-99</td></tr>
            </table>
        </body>
        </html>
        """
        res = self.extractor.extract_size_chart(html_fixture)
        self.assertTrue(res["is_available"])
        self.assertEqual(res["original_unit"], "cm")
        self.assertEqual(res["normalized_unit"], "cm")

        size_30 = res["sizes"][0]
        waist_meas = size_30["measurements"]["waist"]
        self.assertEqual(waist_meas["original_min"], 76.0)
        self.assertEqual(waist_meas["normalized_min"], 76.0) # Unchanged for cm
        print("[PASS] Test 4: Size chart in cm processed correctly.")

    def test_5_malformed_size_values(self):
        """Test 5: Malformed cell values e.g. 'N/A', '-', non-numeric text (Synthetic fixture)."""
        html_fixture = """
        <!DOCTYPE html>
        <html>
        <body>
            <table>
                <tr><th>Size</th><th>Chest (in)</th><th>Waist (in)</th></tr>
                <tr><td>S</td><td>36</td><td>N/A</td></tr>
                <tr><td>M</td><td>-</td><td>32</td></tr>
                <tr><td>L</td><td>42</td><td>36</td></tr>
            </table>
        </body>
        </html>
        """
        res = self.extractor.extract_size_chart(html_fixture)
        self.assertTrue(res["is_available"])
        self.assertEqual(len(res["sizes"]), 3)

        # Row S has valid chest, but malformed waist ("N/A") -> waist omitted
        s_size = res["sizes"][0]
        self.assertIn("chest", s_size["measurements"])
        self.assertNotIn("waist", s_size["measurements"])

        # Row M has malformed chest ("-"), but valid waist -> chest omitted
        m_size = res["sizes"][1]
        self.assertNotIn("chest", m_size["measurements"])
        self.assertIn("waist", m_size["measurements"])
        print("[PASS] Test 5: Malformed values safely ignored without fabrication.")

    def test_6_tsv_text_size_chart_parsing(self):
        """Test 6: User-provided TSV plain text size chart table parsing."""
        raw_text_fixture = """
        Size\tBust (in)\tFront Length (in)\tWaist (in)\tAcross Shoulder (in)
        S\t39.0\t24.0\t38.0\t14.5
        M\t41.0\t25.0\t40.0\t15.0
        L\t43.0\t25.0\t42.0\t15.5
        XL\t45.0\t26.0\t44.0\t16.0
        XXL\t47.0\t26.0\t46.0\t16.5
        """
        res = self.extractor.extract_from_text(raw_text_fixture)
        self.assertTrue(res["is_available"])
        self.assertEqual(res["original_unit"], "in")
        self.assertEqual(res["normalized_unit"], "cm")
        self.assertEqual(len(res["sizes"]), 5)

        m_size = res["sizes"][1]
        self.assertEqual(m_size["size"], "M")
        self.assertIn("chest", m_size["measurements"]) # Bust -> chest
        self.assertIn("waist", m_size["measurements"])
        self.assertIn("shoulder", m_size["measurements"]) # Across Shoulder -> shoulder
        self.assertIn("length", m_size["measurements"]) # Front Length -> length

        # 41 inches bust -> 104.14 cm
        self.assertEqual(m_size["measurements"]["chest"]["normalized_min"], 104.14)
        print("[PASS] Test 6: Text block TSV size chart parsed and normalized correctly.")

if __name__ == "__main__":
    unittest.main()
