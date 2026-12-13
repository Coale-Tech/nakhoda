"""Focused contracts for filing evidence, withholding mapping and spend basis."""
from datetime import date
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from nakhoda.intelligence.india_tax_intelligence import data, control
from nakhoda.intelligence.procurement_intelligence import ProcurementIntelligence


class TestTaxProcurementRepairs(TestCase):
    def test_filing_timing_and_unknown_are_not_unfiled(self):
        rows = [
            dict(return_period="012026", filing_preference="Monthly", filing_status="Filed", filing_date="2026-02-11"),
            dict(return_period="022026", filing_preference="Monthly", filing_status="Filed", filing_date="2026-03-12"),
            dict(return_period="032026", filing_preference="Monthly", filing_status=None),
            dict(return_period="042026", filing_preference="Monthly", filing_status="Not Filed"),
        ]
        result = data._filing_counts(rows, 11, date(2026, 6, 1))
        self.assertEqual((result['filed'], result['late']), (2, 1))
        self.assertEqual((result['unknown'], result['overdue']), (1, 1))
        self.assertEqual(result['unknown_due'], 1)
        rows[0]['filing_date'] = None
        self.assertIsNone(data._filing_counts(rows, 11, date(2026, 6, 1))['late'])

    def test_mapping_uses_installed_categories_and_leaves_unmapped_unknown(self):
        query = MagicMock()
        query.from_.return_value = query
        query.join.return_value = query
        query.on.return_value = query
        query.select.return_value = query
        query.where.return_value = query
        query.run.return_value = [SimpleNamespace(account='Withholding', name='194C', category_name='Contractors')]
        with patch.object(data.frappe, 'qb', query):
            mapping = data._tds_account_sections('Company')
        self.assertEqual(mapping['Withholding']['section_code'], '194C')
        self.assertNotIn('Unmapped', mapping)
        self.assertEqual(data._enrich_tds_section('Unmapped')['section_code'], '')

    def test_action_queue_exposes_base_currency_and_neutral_exposure(self):
        query = MagicMock()
        for method in ('from_', 'left_join', 'on', 'select', 'where', 'orderby'):
            getattr(query, method).return_value = query
        query.run.return_value = [dict(name='Action', impact_kes=125, area='tax.other')]
        intelligence = SimpleNamespace(companies=['Company'], base_currency='INR')
        with patch.object(control, '_doctype_available', return_value=True), patch.object(control.frappe, 'has_permission', return_value=True), patch.object(control.frappe, 'qb', query):
            result = control.get_action_queue(intelligence)
        self.assertEqual(result['base_currency'], 'INR')
        self.assertEqual(result['rows'][0]['exposure'], 125)
        self.assertNotIn('impact_kes', result['rows'][0])

    def test_action_queue_shows_the_assignee_by_name_and_keeps_the_id(self):
        query = MagicMock()
        for method in ('from_', 'left_join', 'on', 'select', 'where', 'orderby'):
            getattr(query, method).return_value = query
        query.run.return_value = [
            dict(name='A1', impact_kes=1, area='tax.other', _assign='["asha@x.com"]'),
            dict(name='A2', impact_kes=1, area='tax.other', _assign=None),
        ]
        intelligence = SimpleNamespace(companies=['Company'], base_currency='INR')
        with patch.object(control, '_doctype_available', return_value=True), patch.object(control.frappe, 'has_permission', return_value=True), patch.object(control.frappe, 'qb', query), patch.object(control, 'full_names', return_value={'asha@x.com': 'Asha Rao'}):
            result = control.get_action_queue(intelligence)
        first, second = result['rows']
        self.assertEqual((first['assigned_to'], first['assigned_to_id']), ('Asha Rao', 'asha@x.com'))
        self.assertEqual((second['assigned_to'], second['assigned_to_id']), ('', ''))
        self.assertEqual(result['summary']['unassigned'], 1)

    def test_categories_share_net_basis_without_losing_invoice_gross(self):
        import ibis
        con = ibis.duckdb.connect()
        tables = {
            'Purchase Invoice': con.create_table('pi', ibis.memtable(dict(name=['PI'], docstatus=[1], posting_date=[date(2026, 1, 1)], supplier=['S'], base_grand_total=[118.0]))),
            'Purchase Invoice Item': con.create_table('pii', ibis.memtable(dict(parent=['PI', 'PI'], item_code=['A', 'B'], base_amount=[60.0, 40.0]))),
            'Item': con.create_table('item', ibis.memtable(dict(name=['A', 'B'], item_group=['One', 'Two']))),
            'Supplier': con.create_table('supplier', ibis.memtable(dict(name=['S'], supplier_name=['Supplier']))),
        }
        model = object.__new__(ProcurementIntelligence)
        model.start, model.end = date(2026, 1, 1), date(2026, 1, 31)
        with patch('nakhoda.intelligence.ibis_source.t', side_effect=tables.__getitem__), patch.object(model, '_prior_window', return_value=None), patch('frappe.db.get_value', return_value='All Item Groups'):
            result = model._spend_overview()
        self.assertEqual(result['total_spend'], 118)
        self.assertEqual(result['category_total'], 100)
        self.assertEqual(sum(row['pct_of_total'] for row in result['by_category']), 100)
        con.disconnect()
