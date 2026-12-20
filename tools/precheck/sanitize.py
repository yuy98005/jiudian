import sys,hashlib,re,pathlib
def save(label,s):
 s=re.sub(r'CANARY-[\w-]+|https?://[^\s]+|(?i:SID=)[^\s]+','[redacted]',s)
 s=re.sub(r'(?im)^.*(?:authorization|cookie|password|passwd|token|secret|bearer|sessionid|api[-_]key|://[^/ ]+@).*$', '[redacted sensitive line]',s)
 s=re.sub(r'[a-zA-Z0-9_+/=-]{40,}',lambda m:m[0] if m[0].startswith(("test_","/work/tests/")) or set(m[0])<=set("=-") or m[0] in {'d39261d7b7e6d396543d5a56999c8aa2529557c207801b56a09e24f166182d50', '097b6cf6dbdb97688da9b2fecdc6b6fd48a42704b32c383150d972611622f310'} else '[redacted long value]',s)
 p=pathlib.Path('/work/.precheck-logs',label+'.stderr')
 p.write_text(s)
 assert p.read_text()==s
 with open('/work/.precheck-logs/stderr.sha256','a') as f: print(hashlib.sha256(p.read_bytes()).hexdigest(),'',p.name,file=f)
if __name__=='__main__': save(sys.argv[1],pathlib.Path(sys.argv[2]).read_text(errors='replace'))
