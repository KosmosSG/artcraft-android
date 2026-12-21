"""Carry the staged Android delta only, onto an immutable new upstream tree."""
from pathlib import Path
import subprocess as sp,sys,re,tomllib,tempfile,os
root=Path(sys.argv[1]).resolve()
app=root.name
design=app=='designcraft'
tag,sha,old,eg=('0.23.0','e5000ffe675b4e0fc1b992e2ae81367c9e4034f3','0.22.0-android.6','327a96f97134fe6b677b902a02534d4583043c4c') if design else ('0.27.0','f34b176a0ced3c852ecc5be9addffcfdbbdc1573','0.26.0-android.7','dab3e05b3ee4636814834c5d846e12ebcf133dc6')
def git(p,*args):
 return sp.check_output(['git','-C',p,*args])
def transfer(p,url,ref,expected):
 git(p,'fetch','--depth=1',url,ref)
 assert git(p,'rev-parse','FETCH_HEAD').decode().strip()==expected
 paths=git(p,'diff','--name-only','HEAD').decode().splitlines()
 print('Rebase',p,paths[:65],flush=True)
 delta={}
 for f in paths:
    if f=='Cargo.lock':continue
    b=git(p,'show','HEAD:'+f)
    local=(p/f).read_bytes() if (p/f).exists() else None
    delta[f]=(b,local)
 # Keep all untracked generated Android sources. Git refuses collisions.
 git(p,'restore','--source=HEAD','--worktree','--staged','.')
 git(p,'checkout','--detach',expected)
 failed=[]
 for f,(b,local) in delta.items():
    dst=p/f
    if local is None:
        if dst.exists() and dst.read_bytes()!=b:failed.append(f)
        else:dst.unlink(missing_ok=True)
        continue
    if not dst.exists():failed.append(f);continue
    if b==dst.read_bytes():dst.write_bytes(local);continue
    if f=='Cargo.toml':
        # Rebase the path overrides after synchronizing revision pins.
        for pattern in [rb'([\w-]+) = \{ git = "([^"]+)", rev = "([0-9a-f]{40})"']:
            versions={(k,url):v for k,url,v in re.findall(pattern,dst.read_bytes())}
            for k,url,v in re.findall(pattern,b):
                if (k,url) in versions:
                    b=b.replace(v,versions[k,url]);local=local.replace(v,versions[k,url])
    with tempfile.TemporaryDirectory() as d:
        base=Path(d)/'base';patch=Path(d)/'android'
        base.write_bytes(b);patch.write_bytes(local)
        result=sp.run(['git','merge-file','--diff3','-p',dst,base,patch],capture_output=True)
        if result.returncode and not design:
            def join(m):
                new,base,android=m.groups()
                if f.endswith('/app.rs'):
                    if 'self.feed_synthetic' in base:return android.replace('self.feed_synthetic(raw_input);','self.feed_input(raw_input, Some(ctx));')
                    if 'hold_mini_flowchart_keys' in new:return android+new
                if f.endswith('/viewer.rs'):
                    if 'multiview::input_id' in new:return android.split('    let resp =')[0]+new
                    if 'ec_touch_center' in android and not new:
                        key='    let hover_pos = resp.hover_pos().or_else(|| if resp.contains_pointer() { ui.input(|i| i.pointer.hover_pos()) } else { None });'
                        moved.append((key,android[android.index('    // Android'):].rstrip()))
                        return ''
                raise RuntimeError(f)
            moved=[]
            merged=re.sub(r'^<<<<<<< [^\n]*\n(.*?)^\|{7} [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n',join,result.stdout.decode(),flags=re.S|re.M)
            for key,repl in moved:
                assert merged.count(key)==1
                merged=merged.replace(key,repl)
            assert '<<<<<<<' not in merged
            dst.write_text(merged)
            continue
        if result.returncode and design:
            import difflib
            print('DELTA',f)
            print(''.join(difflib.unified_diff(b.decode().splitlines(True),local.decode().splitlines(True),n=1))[:22000])
        if result.returncode:
            failed.append(f)
            for conflict in re.findall(r'<<<<<<<.*?>>>>>>>[^\n]*',result.stdout.decode(errors='replace'),re.S):
                print('Conflict',f,conflict[:1800])
        else:dst.write_bytes(result.stdout)
 if failed:raise RuntimeError('Resolve upstream conflicts: '+str(failed))
transfer(root,'https://github.com/storytold/'+app+'.git','refs/tags/v'+tag,sha)
if design:transfer(root.parent/'designcraft-egui','https://github.com/storytold/egui.git',eg,eg)
cargo=root/'Cargo.toml'
assert tomllib.loads(cargo.read_text())['workspace']['package']['version']==tag
launch=Path.cwd()/'Cargo.toml'
assert launch.is_relative_to(root) and launch!=cargo
s=launch.read_text()
assert old in s or tag+'-android.1' in s,s[:800]
s=s.replace(old,tag+'-android.1')
if not design:s=s.replace('16870007','16871001')
launch.write_text(s)
print('Android launcher',launch,s[:300])
