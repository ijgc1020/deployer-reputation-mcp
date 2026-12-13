import dataset_input as ds
from actor import run_input
import unittest
from unittest.mock import patch
import io

class Limits(unittest.TestCase):
    def test_boundary_and_oversized(self):
        key="unique012345678"
        with patch.object(ds, 'MAX_ROWS', 4), patch.object(ds,'DATASET_PAGE',2):
            for count in (0,1,2,3,4,5,6):
                with self.subTest(count=count):
                    with patch.object(ds,'fetch_page',side_effect=lambda _,__,start,___: list(range(count))[start:start+2]):
                        if count>4:
                            with self.assertRaisesRegex(ValueError,'exceeds'):
                                ds.fetch_dataset_records(key)
                        else:self.assertEqual(ds.fetch_dataset_records(key),list(range(count)))
    def test_page_cap(self):
        with patch.object(ds,'MAX_PAGE_BYTES',10),patch.object(ds.urllib.request,'urlopen',return_value=io.BytesIO(b'[1,2,3,4,5,6]')):
            with self.assertRaisesRegex(ValueError,'page exceeded'):
                ds.fetch_page('https://api.apify.com','abc1234567',0,None)
    def test_input_errors(self):
        for bad in [{'payload':7},{'payload':{'resource':[]}}, {'datasetId':''},{'payload':{'resource':{'defaultDatasetId':7}}}]:
            with self.assertRaises(ValueError):ds.dataset_id_from(bad)

class Evidence(unittest.TestCase):
    def test_completeness_by_operation(self):
        a={'deployer':'d1','funder':'f1','mint':'m1'}
        edges=[a,dict(a,mint='m2',deployer='d2',outcome='graduated',funder_is_cex=True)]
        for mode in ['cluster','score']:
            res=run_input({'edges':edges,'operation':mode})
            self.assertEqual((res['n_edges'],res['coverage_percent'],res['unknown_count'],res['labeled_count'],res['excluded_funders'],res['n_clusters']),(2,50,1,1,1,2))
            with patch('actor.fetch_dataset_records',return_value=edges):
                other=run_input({'datasetId':'abcdefgh1234','operation':mode})
                self.assertEqual(other,dict(res,source_kind='dataset'))
    def test_no_labels(self):
        res=run_input({'edges':[{'deployer':'d','funder':'f','mint':'m'}]})
        self.assertEqual(res['coverage_percent'],0)
        self.assertIn('No supplied outcomes',res['review_note'])
