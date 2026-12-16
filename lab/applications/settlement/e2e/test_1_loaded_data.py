import xml.etree.ElementTree as ET

from helpers import query, storage

PAIN = "{urn:iso:std:iso:20022:tech:xsd:pain.001.001.09}"


def test_twenty_five_past_days_are_settled_by_two_different_people():
    rows = query("SELECT status, prepared_by_id, decided_by_id, payments FROM stl.batches")
    assert len(rows) >= 25
    assert all(status == "Completed" and prepared != decided and payments > 0 for status, prepared, decided, payments in rows[:25])


def test_every_balance_is_what_was_earned_less_what_was_paid():
    wrong = query("""
        SELECT i.merchant_code FROM stl.batch_items i JOIN stl.batches b ON b.id = i.batch_id
        WHERE b.status = 'Completed' GROUP BY i.merchant_code
        HAVING SUM(i.sales_eur - i.refunds_eur - i.chargebacks_eur - i.fees_eur - CASE WHEN i.outcome = 'Paid' THEN i.payout_eur ELSE 0 END)
            <> (SELECT SUM(e.amount) FROM stl.balance_entries e JOIN stl.batches x ON x.id = e.batch_id AND x.status = 'Completed' WHERE e.merchant_code = i.merchant_code)
        """)
    assert wrong == []


def test_opening_balances_follow_from_the_day_before():
    broken = query("""
        SELECT COUNT(*) FROM stl.batch_items i JOIN stl.batches b ON b.id = i.batch_id
        WHERE b.status = 'Completed' AND i.opening_balance <>
            (SELECT COALESCE(SUM(e.amount), 0) FROM stl.balance_entries e WHERE e.merchant_code = i.merchant_code AND e.batch_id < i.batch_id)
        """)[0][0]
    assert broken == 0


def test_sales_convert_at_the_days_rate():
    gap = query("""
        SELECT MAX(ABS(t.eur - i.sales_eur)) FROM stl.batch_items i JOIN stl.batches b ON b.id = i.batch_id
        JOIN (SELECT c.merchant_code, c.business_date, SUM(c.amount * r.eur_per_unit) AS eur FROM stl.captures c
              JOIN stl.current_rates r ON r.business_date = c.business_date AND r.currency = c.currency WHERE c.kind = 'Sale' GROUP BY c.merchant_code, c.business_date) t
          ON t.merchant_code = i.merchant_code AND t.business_date = b.business_date
        """)[0][0]
    assert float(gap) <= 0.01


def test_payment_files_in_storage_match_the_ledger():
    for message, total, payments in query("SELECT TOP 5 message_id, payout_total, payments FROM stl.batches WHERE status = 'Completed' ORDER BY id DESC"):
        root = ET.fromstring(storage("GET", f"payments/{message}.xml").content)
        amounts = [float(a.text) for a in root.iter(f"{PAIN}InstdAmt")]
        assert len(amounts) == payments
        assert round(sum(amounts), 2) == float(total)


def test_the_closed_account_is_rejected_and_its_money_kept_for_the_merchant():
    rows = query("SELECT outcome, reason FROM stl.batch_items WHERE merchant_code = 'EU00137' AND payout_eur > 0 AND outcome IS NOT NULL")
    assert rows and all(row == ("Rejected", "AC04") for row in rows)
    assert query("SELECT SUM(amount) FROM stl.balance_entries WHERE merchant_code = 'EU00137'")[0][0] > 0
