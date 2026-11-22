"""Static single-test source bridge only; no build, qualification or pool reread."""
import hashlib,json,pathlib,zipfile
from audit_key_opportunity import ROOT,JOINT,read,sha,save
def main():
    new=JOINT.with_name('joint-candidate-891-893-892-c07-02');smap=new/'delivery/FILES-SHA256.json';source=new/'delivery/source.zip'
    assert sha(smap)=='6014f354ad1a205d908a41f817be00ae1a0de1d3ba81452dbb19284dd09baa1f'
    assert sha(source)=='724d72ab934febe7a2ec2c73d1b0faf4f4082e240cfc1c156cd663454f997985'
    before=read(JOINT/'delivery/FILES-SHA256.json');after=read(smap);assert len(before)==len(after)==900 and before.keys()==after.keys()
    changed=[n for n in before if before[n]!=after[n]]
    assert changed==['internal/routing/amplification_guard_test.go']
    assert after[changed[0]]=='c5c642e9f5983c615bb495b33b39d856e262bb32000647a66505f84278c30860'
    proof=read(ROOT/'CODE-PROOF.json');checked={}
    with zipfile.ZipFile(source) as z:
        assert len([n for n in z.namelist() if not n.endswith('/')])==900
        for name,entry in proof['files'].items():
            value=hashlib.sha256(z.read(name)).hexdigest();assert value==entry['sha256']==after[name]==before[name];checked[name]=value
    result={'status':'STATIC_90002_MEMO_KEY_FUNCTION_BRIDGE_PASS_ONLY','old_source_zip_sha256':sha(JOINT/'delivery/source.zip'),'old_source_map_sha256':sha(JOINT/'delivery/FILES-SHA256.json'),'new_source_zip':str(source),'new_source_zip_sha256':sha(source),'new_source_map':str(smap),'new_source_map_sha256':sha(smap),'members':900,'map_only_delta':changed,'other_899_map_hashes_equal':True,'memo_key_and_call_path_file_hashes_verified_in_new_zip':checked,'selected17_functions':'Same file bytes therefore the17 source functions already compared against actuald055 R0 remain identical; no pool rerun required','new02_binary':'NOT_BUILT_NOT_QUALIFIED','old9e_build':'PUBLIC_FAIL_ONLY_NOT_NEW02_QUALIFICATION','90001_and_old_FAIL_receipts':'UNCHANGED','scope':'Transfers only static key/control-flow exclusion proof to90002; no Go/public/native/CFG qualification transfer'}
    save(ROOT/'SOURCE90002-BRIDGE.json',result);print(json.dumps({'bridge':'STATIC_PASS_ONLY','single_delta':changed,'key_files_verified':len(checked),'native':'NOT_RUN'}))
if __name__=='__main__':main()
