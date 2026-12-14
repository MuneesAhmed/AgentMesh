from pathlib import Path
import tempfile
import unittest

from context_index import ContextIndex


class ContextIndexTests(unittest.TestCase):
    def test_reindex_refreshes_citations_and_prunes_removed_sources(self):
        with tempfile.TemporaryDirectory() as root:
            workspace = Path(root)
            project = workspace / 'synthetic'
            project.mkdir()
            document = project / 'review.md'
            document.write_text('The observatory deadline is Tuesday.', encoding='utf-8')
            index = ContextIndex(workspace / 'evidence.db')
            self.assertEqual(index.index_tree(project), 1)
            self.assertEqual(index.index_tree(project), 0)
            results = index.retrieve('observatory')
            self.assertEqual(len(results), 1)
            self.assertIn('Tuesday', str(results[0]))
            self.assertIn('review.md', str(results[0]))
            document.write_text('The observatory deadline is Thursday.', encoding='utf-8')
            self.assertEqual(index.index_tree(project), 1)
            self.assertIn('Thursday', str(index.retrieve('observatory')[0]))
            document.unlink()
            index.index_tree(project)
            self.assertFalse(index.retrieve('observatory'))

    def test_hidden_files_are_not_indexed(self):
        with tempfile.TemporaryDirectory() as root:
            workspace = Path(root)
            (workspace / '.private.md').write_text('hiddenexampleword', encoding='utf-8')
            index = ContextIndex(workspace / 'evidence.db')
            self.assertEqual(index.index_tree(workspace), 0)
            self.assertFalse(index.retrieve('hiddenexampleword'))
