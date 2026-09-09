import re
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup

class SizeChartExtractor:
    """
    Modular Extractor for parsing and normalizing product size charts from HTML web pages.
    Performs header mapping, unit detection, range extraction, metric conversion,
    and safe fallback when size charts are missing or unparseable.
    """

    def __init__(self):
        # Column header keywords mapped to canonical attributes
        self.header_mappings = {
            "size": ["size", "tag size", "size label", "uk size", "us size", "eu size", "alpha size"],
            "bust": ["bust", "chest", "bust size", "chest size", "chest width", "bust width"],
            "waist": ["waist", "waist size", "waist width"],
            "across_shoulder": ["across shoulder", "shoulder", "shoulders", "shoulder width"],
            "hips": ["hips", "hip", "hip size", "hip width"],
            "front_length": ["front length", "length", "garment length", "top length", "dress length", "body length", "back length", "total length"],
            "inseam": ["inseam", "inside leg", "in seam", "inner leg"],
            "thigh": ["thigh", "thigh width", "thigh size"],
            "sleeve_length": ["sleeve", "sleeve length", "sleeve-length", "arm length"]
        }

    def _detect_unit(self, text: str) -> str:
        """
        Detects measurement unit from table caption, header, or context text.
        Returns 'in', 'cm', or 'unknown'.
        """
        if not text:
            return "unknown"

        text_lower = text.lower()
        if any(w in text_lower for w in ["in inches", "(in)", "inch", "inches", " in.", '"']):
            return "in"
        if any(w in text_lower for w in ["in cm", "(cm)", "cms", "centimeter", "centimetres", "centimeters"]):
            return "cm"
        return "unknown"

    def _parse_numeric_value(self, raw_str: str) -> Optional[Dict[str, Any]]:
        """
        Parses a raw cell string into a single numeric value or a range [min, max].
        Handles strings like '36', '36.5', '36-38', '36 - 38', '36"-38"'.
        Returns dict with 'min' and 'max', or None if unparseable/malformed.
        """
        if not raw_str or not isinstance(raw_str, str):
            return None

        cleaned = raw_str.strip().replace('"', '').replace("'", "")
        if cleaned.upper() in ["N/A", "-", "--", "NONE", "TBD", "UNKNOWN", ""]:
            return None

        # Check for range: e.g. "36-38" or "36 - 38" or "36 to 38"
        range_match = re.search(r'^(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)$', cleaned, re.IGNORECASE)
        if range_match:
            try:
                val1 = float(range_match.group(1))
                val2 = float(range_match.group(2))
                return {
                    "min": min(val1, val2),
                    "max": max(val1, val2),
                    "is_range": True
                }
            except ValueError:
                return None

        # Check for single float/int
        single_match = re.search(r'^(\d+(?:\.\d+)?)$', cleaned)
        if single_match:
            try:
                val = float(single_match.group(1))
                return {
                    "min": val,
                    "max": val,
                    "is_range": False
                }
            except ValueError:
                return None

        return None

    def _normalize_value(self, parsed_val: Dict[str, Any], unit: str) -> Dict[str, Any]:
        """
        Normalizes measurement values to cm if original unit is inches.
        Preserves both original and normalized values.
        """
        orig_min = parsed_val["min"]
        orig_max = parsed_val["max"]

        if unit == "in":
            norm_min = round(orig_min * 2.54, 2)
            norm_max = round(orig_max * 2.54, 2)
        else:
            norm_min = orig_min
            norm_max = orig_max

        return {
            "original_min": orig_min,
            "original_max": orig_max,
            "normalized_min": norm_min,
            "normalized_max": norm_max,
            "is_range": parsed_val["is_range"]
        }

    def extract_size_chart(self, html_content: str) -> Dict[str, Any]:
        """
        Main extraction method for size charts from HTML string.
        Scans tables, identifies headers, extracts measurements, and normalizes units.
        Returns structured dictionary.
        """
        fallback_result = {
            "is_available": False,
            "message": "Size chart unavailable",
            "original_unit": "unknown",
            "normalized_unit": "unknown",
            "sizes": []
        }

        if not html_content or not isinstance(html_content, str):
            return fallback_result

        try:
            soup = BeautifulSoup(html_content, 'html.parser')

            # Look for <table> tags or containers with size-chart keywords
            tables = soup.find_all('table')
            if not tables:
                # Look for containers with class/id related to size chart
                chart_containers = soup.find_all(lambda tag: tag.get('id') and any(k in tag.get('id').lower() for k in ['size', 'chart', 'guide']) or
                                                      tag.get('class') and any(k in ' '.join(tag.get('class')).lower() for k in ['size', 'chart', 'guide']))
                for container in chart_containers:
                    tbl = container.find('table')
                    if tbl:
                        tables.append(tbl)

            if not tables:
                return fallback_result

            # Evaluate each table to find the best candidate size table
            for table in tables:
                rows = table.find_all('tr')
                if len(rows) < 2:
                    continue

                # 1. Identify Headers
                header_row = rows[0]
                header_cells = [cell.text.strip().lower() for cell in header_row.find_all(['th', 'td'])]

                col_indices = {}
                detected_unit_from_headers = "unknown"

                for idx, cell_text in enumerate(header_cells):
                    # Check unit in header cell text
                    unit_in_cell = self._detect_unit(cell_text)
                    if unit_in_cell != "unknown":
                        detected_unit_from_headers = unit_in_cell

                    for canonical_name, keywords in self.header_mappings.items():
                        if any(kw in cell_text for kw in keywords):
                            if canonical_name not in col_indices:
                                col_indices[canonical_name] = idx

                # Check if this table has at least 'size' or two measurement columns
                if "size" not in col_indices and len(col_indices) == 0:
                    continue

                # Check overall table caption or text for unit
                table_text = table.text.lower()
                overall_unit = self._detect_unit(table_text)
                if overall_unit == "unknown":
                    overall_unit = detected_unit_from_headers

                normalized_unit = "cm" if overall_unit in ["in", "cm"] else "unknown"

                # 2. Extract Data Rows
                size_entries = []
                for row in rows[1:]:
                    cells = [c.text.strip() for c in row.find_all(['td', 'th'])]
                    if not cells:
                        continue

                    # Extract size label
                    size_label = None
                    if "size" in col_indices and col_indices["size"] < len(cells):
                        size_label = cells[col_indices["size"]].strip()
                    elif len(cells) > 0 and len(cells) == len(header_cells):
                        # Fallback: assume first column is size if it looks like a size string
                        size_label = cells[0].strip()

                    if not size_label or size_label.lower() in ["size", "tag", "measurements", ""]:
                        continue

                    entry = {
                        "size": size_label,
                        "measurements": {}
                    }

                    has_any_measurement = False
                    for attr_name, col_idx in col_indices.items():
                        if attr_name == "size" or col_idx >= len(cells):
                            continue

                        raw_val_str = cells[col_idx]
                        parsed_val = self._parse_numeric_value(raw_val_str)
                        if parsed_val:
                            norm_val = self._normalize_value(parsed_val, overall_unit)
                            entry["measurements"][attr_name] = norm_val
                            has_any_measurement = True

                    if has_any_measurement or size_label:
                        size_entries.append(entry)

                if size_entries:
                    return {
                        "is_available": True,
                        "message": "Size chart extracted successfully",
                        "original_unit": overall_unit,
                        "normalized_unit": normalized_unit,
                        "sizes": size_entries
                    }

            # Fallback 1: Attempt JSON script block parsing (Next.js __NEXT_DATA__, JSON-LD, React state)
            scripts = soup.find_all('script')
            for script in scripts:
                script_text = script.string or script.text
                if not script_text or not any(k in script_text.lower() for k in ['size', 'chest', 'bust', 'waist', 'chart']):
                    continue
                try:
                    import json
                    json_data = json.loads(script_text)
                    parsed_json_chart = self._find_size_charts_in_json(json_data)
                    if parsed_json_chart and parsed_json_chart.get("is_available"):
                        return parsed_json_chart
                except Exception:
                    pass

            # Fallback 2: Try parsing plain text / TSV block from full HTML body
            text_content = soup.get_text('\n')
            text_res = self.extract_from_text(text_content)
            if text_res and text_res.get("is_available"):
                return text_res

            return fallback_result

        except Exception as e:
            print(f"SizeChartExtractor Error: {e}")
            return fallback_result

    def _find_size_charts_in_json(self, data: Any) -> Optional[Dict[str, Any]]:
        """
        Recursively searches nested JSON data for size chart matrices.
        """
        if isinstance(data, dict):
            for k, v in data.items():
                if k.lower() in ["sizechart", "size_chart", "sizeguide", "size_guide", "sizetable", "sizes"]:
                    if isinstance(v, list) and len(v) >= 1:
                        res = self._parse_json_size_list(v)
                        if res:
                            return res
                res = self._find_size_charts_in_json(v)
                if res:
                    return res
        elif isinstance(data, list):
            res = self._parse_json_size_list(data)
            if res:
                return res
            for item in data:
                res = self._find_size_charts_in_json(item)
                if res:
                    return res
        return None

    def _parse_json_size_list(self, items: List[Any]) -> Optional[Dict[str, Any]]:
        if not items or not isinstance(items, list):
            return None
        size_entries = []
        overall_unit = "unknown"
        for item in items:
            if not isinstance(item, dict):
                continue
            size_label = item.get("size") or item.get("sizeLabel") or item.get("name") or item.get("label")
            if not size_label:
                continue
            meas = {}
            for k, v in item.items():
                k_lower = k.lower()
                for canonical_name, keywords in self.header_mappings.items():
                    if canonical_name != "size" and any(kw in k_lower for kw in keywords):
                        parsed = self._parse_numeric_value(str(v))
                        if parsed:
                            meas[canonical_name] = self._normalize_value(parsed, "cm")
            if meas:
                size_entries.append({"size": str(size_label).strip(), "measurements": meas})
        if size_entries:
            return {
                "is_available": True,
                "message": "Size chart extracted from embedded script JSON",
                "original_unit": "cm",
                "normalized_unit": "cm",
                "sizes": size_entries
            }
        return None

    def _split_row_cells(self, line: str) -> List[str]:
        r"""
        Splits a text line into cell tokens by testing common delimiters:
        Tab ('\t'), Pipe ('|'), Comma (','), or Multi-space ('\s{2,}').
        """
        if not line or not isinstance(line, str):
            return []

        cleaned = line.strip()
        if '\t' in cleaned:
            parts = [p.strip() for p in cleaned.split('\t') if p.strip()]
            if len(parts) >= 2:
                return parts

        if '|' in cleaned:
            parts = [p.strip() for p in cleaned.split('|') if p.strip()]
            if len(parts) >= 2:
                return parts

        if ',' in cleaned:
            parts = [p.strip() for p in cleaned.split(',') if p.strip()]
            if len(parts) >= 2:
                return parts

        parts = [p.strip() for p in re.split(r'\s{2,}', cleaned) if p.strip()]
        if len(parts) >= 2:
            return parts

        return [p.strip() for p in cleaned.split() if p.strip()]

    def _classify_header(self, raw_header: str) -> Optional[str]:
        """
        Classifies a raw header cell text into a canonical attribute key:
        'size', 'chest', 'waist', 'shoulder', 'hip', 'sleeve_length', 'height', 'length', or None (unsupported).
        """
        if not raw_header or not isinstance(raw_header, str):
            return None

        cleaned = re.sub(r'\(.*?\)|\[.*?\]', '', raw_header.lower()).strip()

        if any(kw in cleaned for kw in ["size", "tag size", "size label", "uk size", "us size", "eu size", "alpha size", "tag"]):
            return "size"

        if any(kw in cleaned for kw in ["chest/bust", "bust/chest", "chest", "bust"]):
            return "chest"

        if "waist" in cleaned:
            return "waist"

        if any(kw in cleaned for kw in ["across shoulder", "shoulder width", "shoulder", "shoulders"]):
            return "shoulder"

        if any(kw in cleaned for kw in ["hip", "hips"]):
            return "hip"

        if any(kw in cleaned for kw in ["sleeve length", "sleeve-length", "arm length", "sleeve"]):
            return "sleeve_length"

        if any(kw in cleaned for kw in ["height", "body height"]):
            return "height"

        if any(kw in cleaned for kw in ["front length", "back length", "garment length", "total length", "body length", "length"]):
            return "length"

        return None

    def extract_from_text(self, text: str) -> Dict[str, Any]:
        """
        Parses plain text / TSV / pipe-separated / CSV size chart data blocks.
        Performs multi-delimiter splitting, strict header classification, unit normalization,
        and returns detailed parser diagnostics.
        """
        fallback = {
            "is_available": False,
            "message": "Size chart unavailable or unparseable text format",
            "original_unit": "unknown",
            "normalized_unit": "unknown",
            "diagnostics": {
                "detected_headers": [],
                "parsed_body_columns": [],
                "unsupported_headers": [],
                "detected_unit": "unknown",
                "status": "FAILED",
                "notes": ["No valid size label or body measurement columns detected."]
            },
            "sizes": []
        }
        if not text or not isinstance(text, str):
            return fallback

        lines = [line.strip() for line in text.split('\n') if line.strip()]
        if len(lines) < 2:
            return fallback

        body_attrs = {"chest", "waist", "shoulder", "hip", "sleeve_length", "height"}

        for start_idx, line in enumerate(lines):
            raw_headers = self._split_row_cells(line)
            if len(raw_headers) < 2:
                continue

            col_indices = {}
            parsed_body_cols = []
            non_body_cols = []
            unsupported_headers = []
            notes = []

            detected_unit = self._detect_unit(line)

            for idx, h_raw in enumerate(raw_headers):
                unit_in_h = self._detect_unit(h_raw)
                if unit_in_h != "unknown":
                    detected_unit = unit_in_h

                canonical_attr = self._classify_header(h_raw)
                if canonical_attr == "size":
                    if "size" not in col_indices:
                        col_indices["size"] = idx
                elif canonical_attr in body_attrs:
                    if canonical_attr not in col_indices:
                        col_indices[canonical_attr] = idx
                        parsed_body_cols.append(canonical_attr)
                        notes.append(f"Mapped header '{h_raw}' to body dimension '{canonical_attr}'")
                elif canonical_attr == "length":
                    if "length" not in col_indices:
                        col_indices["length"] = idx
                        non_body_cols.append("length")
                        notes.append(f"Parsed header '{h_raw}' as non-body garment length (excluded from body matching)")
                else:
                    unsupported_headers.append(h_raw)
                    notes.append(f"Header '{h_raw}' could not be matched to a known measurement and was marked as unsupported.")

            if len(parsed_body_cols) >= 1 or ("size" in col_indices and len(col_indices) >= 2):
                overall_unit = detected_unit if detected_unit != "unknown" else self._detect_unit(text)
                normalized_unit = "cm" if overall_unit in ["in", "cm"] else "unknown"

                size_entries = []
                for row_line in lines[start_idx + 1:start_idx + 30]:
                    cells = self._split_row_cells(row_line)
                    if not cells:
                        continue

                    size_label = None
                    if "size" in col_indices and col_indices["size"] < len(cells):
                        size_label = cells[col_indices["size"]]
                    elif len(cells) > 0:
                        size_label = cells[0]

                    if not size_label or size_label.lower() in ["size", "tag", "measurements", "size label"]:
                        continue

                    entry = {"size": size_label, "measurements": {}}
                    has_any = False
                    for attr_name, col_idx in col_indices.items():
                        if attr_name == "size" or col_idx >= len(cells):
                            continue
                        parsed = self._parse_numeric_value(cells[col_idx])
                        if parsed:
                            norm = self._normalize_value(parsed, overall_unit)
                            entry["measurements"][attr_name] = norm
                            has_any = True

                    if has_any:
                        size_entries.append(entry)

                if size_entries:
                    status_flag = "SUCCESS" if parsed_body_cols else "WARNING"
                    return {
                        "is_available": True,
                        "message": f"Size chart extracted successfully ({len(size_entries)} size candidates)",
                        "original_unit": overall_unit,
                        "normalized_unit": normalized_unit,
                        "diagnostics": {
                            "detected_headers": raw_headers,
                            "parsed_body_columns": parsed_body_cols,
                            "non_body_columns": non_body_cols,
                            "unsupported_headers": unsupported_headers,
                            "detected_unit": overall_unit,
                            "status": status_flag,
                            "notes": notes
                        },
                        "sizes": size_entries
                    }

        return fallback

size_chart_extractor = SizeChartExtractor()
