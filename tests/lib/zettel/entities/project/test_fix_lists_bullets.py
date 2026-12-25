from __future__ import annotations

from buvis.pybase.zettel.domain.entities.project.fixers.fix_lists_bullets import (
    fix_lists_bullets,
)
from buvis.pybase.zettel.domain.value_objects.zettel_data import ZettelData


class TestFixListsBullets:
    def test_fix_lists_bullets(self):
        # Create a sample ZettelData object
        zettel_data = ZettelData()
        zettel_data.sections = [
            ("Section 1", "Content with * bullet\n* Another bullet"),
            ("Section 2", "Normal content\nNo bullets here"),
            ("Section 3", "* First item\n* Second item\nThird item"),
            ("Section 4", "- Fourth item\n* Fifth item"),
        ]

        # Call the function
        fix_lists_bullets(zettel_data)

        # Assert the changes
        assert zettel_data.sections == [
            ("Section 1", "Content with * bullet\n- Another bullet"),
            ("Section 2", "Normal content\nNo bullets here"),
            ("Section 3", "- First item\n- Second item\nThird item"),
            ("Section 4", "- Fourth item\n- Fifth item"),
        ]

    def test_keeps_indentation_and_strips_trailing_whitespace(self):
        zettel_data = ZettelData()
        zettel_data.sections = [("## Plan", "- a\n  - b\n    detail  \n* c")]

        fix_lists_bullets(zettel_data)

        assert zettel_data.sections == [("## Plan", "- a\n  - b\n    detail\n- c")]
