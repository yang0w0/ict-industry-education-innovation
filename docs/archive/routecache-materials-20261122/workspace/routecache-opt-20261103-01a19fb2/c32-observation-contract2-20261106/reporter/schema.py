"""Frozen capacity serializer: failure, never truncation or skipped rows."""
from pathlib import Path
import csv,io,json,hashlib,math

ROOT=Path(__file__).resolve().parents[2]
CAPACITY=ROOT/'c32-online-epochs-space-plan-20261106/capacity/capacity.json'
DESIGN=json.loads(CAPACITY.read_text(encoding='utf8'))['report_design']
# Pre-data capacity v2, expressly authorized: A has no 256-sample ring cap.
DESIGN['cell_columns_max_bytes']['fit_count']=5
DESIGN['cell_columns_max_bytes']['cal_count']=5
TABLES={'requests':('request',192016,582),'common':('pair',96008,221),'cells':('cell',104328,490)}

class CapacityError(ValueError):pass

def digest(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()
def number(v):
 if v is None or isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v):return 'UNKNOWN'
 return str(v)

def serialize(table,row):
 prefix,_,limit=TABLES[table];widths=DESIGN[prefix+'_columns_max_bytes']
 if set(row)!=set(widths):raise CapacityError(f'{table}: columns differ')
 vals=[]
 for key,width in widths.items():
  value=str(row[key])
  if not value.isascii() or any(c in value for c in ',\r\n"'):raise CapacityError(f'{table}/{key}: nonplain ASCII')
  if len(value.encode())>width:raise CapacityError(f'{table}/{key}: {len(value.encode())}>{width}')
  vals.append(value)
 out=io.StringIO(newline='');csv.writer(out,lineterminator='\n').writerow(vals);encoded=out.getvalue().encode('ascii')
 if len(encoded)>limit:raise CapacityError(f'{table}: row {len(encoded)}>{limit}')
 return encoded

class BoundedOutput:
 def __init__(self,out=None):
  self.out=Path(out) if out else None;self.counts={k:0 for k in TABLES};self.bytes={k:0 for k in TABLES};self.streams={};self.aggregate_rows=0;self.aggregate_bytes=0;self.headers_bytes=0;self.summary_bytes=0
  if self.out:
   if self.out.exists() and any(self.out.iterdir()):raise CapacityError('refusing to overwrite an existing report directory')
   self.out.mkdir(parents=True,exist_ok=True)
   for name,(prefix,_,_) in TABLES.items():
    stream=(self.out/(name+'.csv')).open('wb');header=(','.join(DESIGN[prefix+'_columns_max_bytes'])+'\n').encode();stream.write(header);self.headers_bytes+=len(header);self.streams[name]=stream
   self.streams['aggregate']=(self.out/'epoch-aggregate.jsonl').open('wb')
 def row(self,table,row):
  encoded=serialize(table,row);self.counts[table]+=1;self.bytes[table]+=len(encoded)
  if self.counts[table]>TABLES[table][1]:raise CapacityError(f'{table}: row population exceeds frozen cap')
  if self.out:self.streams[table].write(encoded)
 def aggregate(self,row):
  if list(row)!=DESIGN['aggregate_schema_keys']:raise CapacityError('aggregate keys/order differ')
  data=(json.dumps(row,separators=(',',':'),ensure_ascii=True,allow_nan=False)+'\n').encode();self.aggregate_rows+=1;self.aggregate_bytes+=len(data)
  if len(data)>1024 or self.aggregate_rows>260:raise CapacityError('aggregate bound')
  if self.out:self.streams['aggregate'].write(data)
 def summary(self,name,value):
  data=(json.dumps(value,ensure_ascii=True,separators=(',',':'),allow_nan=False,default=str)+'\n').encode();self.summary_bytes+=len(data)
  if self.summary_bytes>4194304:raise CapacityError('summary/receipt/native allocation exceeds 4MiB')
  if self.out:(self.out/name).write_bytes(data)
 def text(self,name,value):
  data=value.encode('utf8');self.summary_bytes+=len(data)
  if self.summary_bytes>4194304:raise CapacityError('summary/text allocation exceeds 4MiB')
  if self.out:(self.out/name).write_bytes(data)
 def close(self):
  for stream in self.streams.values():stream.close()
  total=sum(self.bytes.values())+self.aggregate_bytes+self.headers_bytes+self.summary_bytes
  if self.headers_bytes>524288 or total>201326592:raise CapacityError('report total exceeds 192MiB')
  return {'rows':self.counts,'table_bytes':self.bytes,'aggregate_rows':self.aggregate_rows,'aggregate_bytes':self.aggregate_bytes,'header_bytes':self.headers_bytes,'summary_bytes':self.summary_bytes,'total_report_bytes':total,'reserved_bytes':201326592}
