"""Isolated synthetic binary frame writer; no networking or persistence."""
import json,os,sys
from xiaomiauto_usb.framing import MAGIC,PREFIX,encode_request

def write_all(data):
    data=memoryview(data)
    while data:
        n=os.write(1,data)
        if n<=0: raise OSError('short pipe write')
        data=data[n:]

def main():
    path,manifest,width,mode=sys.argv[1:];width=int(width)
    assert width in (1048576,4194304) and mode in ('packed','segmented')
    off=0
    with open(path,'rb') as f:
        while data:=f.read(width):
            h=dict(op='put',manifest=manifest,name='clip.mp4',offset=off)
            if mode=='packed':
                write_all(encode_request(h|{'data':data},wide_binary=width==4194304))
            else:
                header=json.dumps(h,separators=(',',':')).encode()
                write_all(PREFIX.pack(MAGIC,len(header),len(data)))
                write_all(header);write_all(data)
            off+=len(data)
if __name__=='__main__': main()
