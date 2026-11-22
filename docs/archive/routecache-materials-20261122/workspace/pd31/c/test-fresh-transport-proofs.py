import copy
import unittest
from audit_native_sources import validate_fresh_connections


def fixture():
    operations={}
    for i in range(2):
        attempt=dict(attempt=1,connection_id='actual-connection-'+str(i),from_pool=False,idle_ns=None,forwarded_connection_policy='close')
        operations[str(i)]={'native_request':{'upstream_keepalive':False},
                            'native_response':{'upstream_attempt':dict(attempt)},
                            'native_transport_closed':{'upstream_attempt':dict(attempt)}}
    summary=dict(upstream_connection_mode='fresh_per_rpc',upstream_connections_new=2,
                 upstream_connections_reused=0,upstream_connections_closed=2,
                 upstream_rpc_attempts=2,upstream_retry_count=0)
    return operations,summary


class IndependentFreshTransportEvidence(unittest.TestCase):
    def test_actual_unique_connections_and_counts(self):
        self.assertEqual(validate_fresh_connections(*fixture())['unique_actual_connection_ids'],2)

    def test_setting_without_operation_evidence_is_rejected(self):
        operations,summary=fixture();operations['0']['native_transport_closed'].pop('upstream_attempt')
        with self.assertRaises(ValueError):validate_fresh_connections(operations,summary)

    def test_same_connection_not_fresh_even_when_flag_false(self):
        operations,summary=fixture()
        for kind in ('native_response','native_transport_closed'):
            operations['1'][kind]['upstream_attempt']['connection_id']='actual-connection-0'
        with self.assertRaises(ValueError):validate_fresh_connections(operations,summary)

    def test_retries_or_pool_reuse_are_rejected(self):
        for field,value in (('attempt',2),('from_pool',True),('idle_ns',10),('forwarded_connection_policy','no_connection_header')):
            operations,summary=fixture()
            for kind in ('native_response','native_transport_closed'):operations['0'][kind]['upstream_attempt'][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate_fresh_connections(operations,summary)

    def test_missing_close_or_retry_counter_rejected(self):
        for field,value in (('upstream_connections_closed',1),('upstream_connections_reused',1),('upstream_retry_count',1),('upstream_rpc_attempts',3)):
            operations,summary=fixture();summary[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate_fresh_connections(operations,summary)

    def test_response_close_actor_mismatch_rejected(self):
        operations,summary=fixture();operations['0']['native_response']['upstream_attempt']['connection_id']='different'
        with self.assertRaises(ValueError):validate_fresh_connections(operations,summary)


if __name__=='__main__':unittest.main()
