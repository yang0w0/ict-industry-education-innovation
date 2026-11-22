"""No Windows/network implementation. Record providers are never measurement evidence."""
import copy


class NewMeasurementTicketRequired(RuntimeError):
    pass


class DisabledMeasurementProvider:
    def snapshot(self):
        raise NewMeasurementTicketRequired(
            'NO_COLLECTION: actual provider is not implemented or admitted; requires new exact ticket. '
            'The consumed e94ffda5 read ticket cannot authorize this version.')


class RecordProvider:
    def __init__(self, records):
        kind=records.get('provenance',{}).get('kind')
        if kind not in {'SYNTHETIC','SEALED_HISTORY'}:
            raise ValueError('Record provider cannot claim ACTUAL/CURRENT measurement or authority')
        self.records=copy.deepcopy(records)

    def snapshot(self):
        return copy.deepcopy(self.records)


class FutureMeasurementInterface(DisabledMeasurementProvider):
    """Required future operations; every operation fails before any I/O today."""
    def read_anchored_namespace(self,*args,**kwargs):return self.snapshot()
    def read_raw_reparse(self,*args,**kwargs):return self.snapshot()
    def resolve_current_volume_backing(self,*args,**kwargs):return self.snapshot()
    def read_current_permissions(self,*args,**kwargs):return self.snapshot()
    def read_complete_namespace_and_bitmap(self,*args,**kwargs):return self.snapshot()
    def query_exact_child(self,*args,**kwargs):return self.snapshot()
