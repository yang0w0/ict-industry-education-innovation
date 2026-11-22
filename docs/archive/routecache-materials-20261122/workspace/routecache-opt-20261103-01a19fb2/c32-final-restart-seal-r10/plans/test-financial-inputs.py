"""New isolated finance fixtures; never append to the real project ledger."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'executor'))
import admit


NONCE='a'*32
TRANSFER=dict(event='PROTECTED_BUDGET_TRANSFER',session_nonce=NONCE,transfer_seconds=635,
              from_bucket='protected',protected_before=11623,protected_after=10988,
              unreserved_before=8165,unreserved_after=8770,C64_reserved_before=1000,C64_reserved_after=1030,
              destinations=[{'bucket':'unreserved','seconds':605,'before':8165,'after':8770},
                            {'bucket':'C64_reserved','seconds':30,'before':1000,'after':1030}],
              total_ceiling=86400)


def payment(phase='diag01',fee=650,nonce=NONCE):
    return dict(event='LOAD_CHARGED_BEFORE_ACTIVATION',phase_id=phase,session_nonce=nonce,charged_seconds=fee)


def fixture(root,rows,*,phase='diag01',fee=650,transfer_index=0,payment_index=1):
    lines=[json.dumps(row,sort_keys=True).encode() for row in rows]
    raw=b'\n'.join(lines)+b'\n';path=root/'fixture-ledger.jsonl';path.write_bytes(raw)
    p=dict(post_precharge_ledger=dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest()),
           transfer_seconds=635,protected_after_transfer=10988,
           phase_payment=dict(phase_id=phase,session_nonce=NONCE,charged_seconds=fee,
                              ledger_line_sha256=hashlib.sha256(lines[payment_index]).hexdigest()))
    if transfer_index is not None:p['transfer_event_ledger_line_sha256']=hashlib.sha256(lines[transfer_index]).hexdigest()
    return p,path


class FinancialInputs(unittest.TestCase):
    def check(self,rows,*,phase='diag01',fee=650,transfer_index=0,payment_index=1):
        with tempfile.TemporaryDirectory() as directory:
            p,path=fixture(Path(directory),rows,phase=phase,fee=fee,transfer_index=transfer_index,payment_index=payment_index)
            with patch.object(admit,'CANONICAL_LEDGER',path):return admit.validate_financial_inputs(p,phase,NONCE)

    def test_actual_transfer_precedes_unique_Diagnostic_C32_C64_charges(self):
        for phase,fee in [('diag01',650),('c32-p1-g',1315),('c64-d',515)]:
            with self.subTest(phase=phase):
                result=self.check([TRANSFER,payment(phase,fee)],phase=phase,fee=fee)
                self.assertEqual((result['passed'],result['transfer_line_index'],result['payment_line_index']),(True,0,1))
        rows=[dict(TRANSFER,session_nonce='b'*32),payment(nonce='b'*32),TRANSFER,
              payment('provision',230),payment()]
        result=self.check(rows,transfer_index=2,payment_index=4)
        self.assertEqual(result['transfer_line_index'],2)

    def test_scalars_without_real_transfer_wrong_nonce_missing_or_wrong_hash_rejected(self):
        cases=[([payment()],None,0),([dict(TRANSFER,session_nonce='b'*32),payment()],0,1),
               ([TRANSFER,payment()],None,1),([TRANSFER,payment()],1,1)]
        for rows,transfer_index,payment_index in cases:
            with self.subTest(case=transfer_index):
                with self.assertRaises(RuntimeError):self.check(rows,transfer_index=transfer_index,payment_index=payment_index)

    def test_every_actual_transfer_budget_field_required(self):
        for key in ('transfer_seconds','from_bucket','protected_before','protected_after','unreserved_before','unreserved_after','C64_reserved_before','C64_reserved_after','destinations','total_ceiling'):
            for missing in (True,False):
                bad=copy.deepcopy(TRANSFER)
                if missing:del bad[key]
                else:bad[key]='wrong'
                with self.subTest(key=key,missing=missing):
                    with self.assertRaises(RuntimeError):self.check([bad,payment()])

    def test_duplicate_transfer_current_or_other_phase_charges_and_wrong_order_rejected(self):
        cases=[([TRANSFER,TRANSFER,payment()],0,2),
               ([TRANSFER,dict(TRANSFER,transfer_seconds=1),payment()],0,2),
               ([TRANSFER,payment(),payment()],0,1),
               ([TRANSFER,payment(),payment(fee=1)],0,1),
               ([TRANSFER,payment('c64-d',515),payment('c64-d',515),payment()],0,3),
               ([payment(),TRANSFER],1,0)]
        for rows,transfer_index,payment_index in cases:
            with self.subTest(count=len(rows)):
                with self.assertRaises(RuntimeError):self.check(rows,transfer_index=transfer_index,payment_index=payment_index)

    def test_wrong_phase_fee_snapshot_or_canonical_bytes_rejected(self):
        with self.assertRaises(RuntimeError):self.check([TRANSFER,payment(fee=560)])
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);p,path=fixture(root,[TRANSFER,payment()]);canonical=root/'fixture-canonical.jsonl';canonical.write_bytes(path.read_bytes()+b'{}\n')
            with patch.object(admit,'CANONICAL_LEDGER',canonical):
                with self.assertRaises(RuntimeError):admit.validate_financial_inputs(p,'diag01',NONCE)
            with patch.object(admit,'CANONICAL_LEDGER',path):
                bad=copy.deepcopy(p);bad['post_precharge_ledger']['sha256']='0'*64
                with self.assertRaises(RuntimeError):admit.validate_financial_inputs(bad,'diag01',NONCE)


if __name__=='__main__':unittest.main()
