"""Pack fixed-size command-list pages into an independently decodable RAM table.

Byte-pair encoding never merges across string boundaries. Every token is either
a literal or a pair of earlier tokens. The runtime expansion cannot exceed the
original 39-character string; zero tokens are field separators.
"""
from collections import Counter
import struct
from named_moves import N,PAGES,RECORD,STRING,ROWS

def pack_pages(pages,counts):
    fields=[]
    for style,count in enumerate(counts):
        for page in range(count):
            off=(style*PAGES+page)*RECORD
            fields.append([pages[off+i*STRING:off+(i+1)*STRING].split(b'\0',1)[0] for i in range(1+2*ROWS)])
    if not fields or sum(counts)!=len(fields) or len(counts)!=N:
        raise ValueError("Invalid command pages")
    alphabet=bytes(sorted(set(b''.join(s for f in fields for s in f))))
    assert 0 not in alphabet and len(alphabet)<128
    enc={v:i+1 for i,v in enumerate(alphabet)}
    streams=[b'\0'.join(bytes(enc[v] for v in s) for s in f)+b'\0' for f in fields]
    dictionary=bytearray(512)
    for i,v in enumerate(alphabet,1):
        dictionary[2*i]=v
    for t in range(len(alphabet)+1,256):
        freq=Counter((a,b) for stream in streams for a,b in zip(stream,stream[1:]) if a and b)
        if not freq:break
        pair,n=freq.most_common(1)[0]
        if n<=2:break
        dictionary[2*t:2*t+2]=bytes(pair)
        streams=[stream.replace(bytes(pair),bytes([t])) for stream in streams]
    positions=[];start=0
    for stream in streams:
        positions.append(start);start+=len(stream)
    if start>=65536:raise ValueError("Packed command list exceeds index limit")
    # Verify every string and maximum decoder expansion depth before patching.
    expansion=[b'']*256;depth=[0]*256
    for i in range(1,256):
        a,b=dictionary[2*i:2*i+2]
        if b:
            assert 0<a<i and 0<b<i
            expansion[i]=expansion[a]+expansion[b]
            depth[i]=max(depth[a]+1,depth[b])
        elif a:expansion[i]=bytes([a])
    assert max(depth)<STRING
    for stream,f in zip(streams,fields):
        assert [b''.join(expansion[x] for x in s) for s in stream[:-1].split(b'\0')]==f
    data=bytes(dictionary)+struct.pack('<%dH'%len(positions),*positions)+b''.join(streams)
    return data, len(positions)

