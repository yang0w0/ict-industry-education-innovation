#!/usr/bin/env python3
"""Original geometric RouteCache icon; writes a source asset, no external imagery."""
import argparse
import math
import struct
from pathlib import Path


def make_bitmap(size):
    pixels = bytearray()
    mask_rows = []
    nodes = ((0.25,0.68),(0.52,0.43),(0.77,0.68),(0.77,0.26))

    def segment_distance(x,y,a,b):
        dx,dy=b[0]-a[0],b[1]-a[1]
        t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)))
        return math.hypot(x-a[0]-t*dx,y-a[1]-t*dy)

    for row in reversed(range(size)):
        mask=0
        for column in range(size):
            x,y=(column+0.5)/size,(row+0.5)/size
            corner_x=max(0.12-x,0,x-0.88)
            corner_y=max(0.12-y,0,y-0.88)
            opaque=math.hypot(corner_x,corner_y)<=0.12
            color=(18,30,49,255) if opaque else (0,0,0,0)
            if opaque:
                if min(segment_distance(x,y,nodes[0],nodes[1]),segment_distance(x,y,nodes[1],nodes[2]),segment_distance(x,y,nodes[1],nodes[3]))<0.031:
                    color=(78,211,184,255)
                for index,node in enumerate(nodes):
                    if math.hypot(x-node[0],y-node[1])<0.073:
                        color=(221,245,240,255) if index==1 else (78,211,184,255)
            r,g,b,a=color
            pixels.extend((b,g,r,a))
            mask=(mask<<1)|(0 if opaque else 1)
        mask_rows.append(mask)
    row_bytes=((size+31)//32)*4
    mask=b''.join((value << (row_bytes*8-size)).to_bytes(row_bytes,'big') for value in mask_rows)
    header=struct.pack('<IIIHHIIIIII',40,size,size*2,1,32,0,len(pixels)+len(mask),0,0,0,0)
    return header+pixels+mask


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    path=parser.parse_args().output
    sizes=(16,32,48,64)
    images=[make_bitmap(size) for size in sizes]
    offset=6+16*len(sizes)
    directory=[]
    for size,bitmap in zip(sizes,images):
        directory.append(struct.pack('<BBBBHHII',size,size,0,0,1,32,len(bitmap),offset))
        offset+=len(bitmap)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(struct.pack('<HHH',0,1,len(sizes))+b''.join(directory)+b''.join(images))


if __name__=='__main__':
    main()
