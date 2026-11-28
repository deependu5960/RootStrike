// Generate a small ROOTSTRIKE app icon with only Node's standard library.
const fs = require('node:fs');
const zlib = require('node:zlib');
const size = 256, rgba = Buffer.alloc(size * size * 4);
const inside = (x,y,poly) => {
  let c=false;
  for(let i=0,j=poly.length-1;i<poly.length;j=i++){
    const [xi,yi]=poly[i],[xj,yj]=poly[j];
    if(((yi>y)!==(yj>y))&&(x<(xj-xi)*(y-yi)/(yj-yi)+xi))c=!c;
  }
  return c;
};
const shapes=[
  {p:[[50,42],[206,42],[206,73],[81,73],[81,112],[174,112],[174,144],[81,144],[81,214],[50,214]],c:[167,239,91,255]},
  {p:[[112,144],[155,144],[207,214],[167,214]],c:[167,239,91,255]},
  {p:[[120,81],[177,81],[204,112],[171,112]],c:[167,239,91,255]}
];
for(let y=0;y<size;y++)for(let x=0;x<size;x++){
  const i=(y*size+x)*4, edge=(x>=15&&x<241&&y>=15&&y<241&&(x<19||x>=237||y<19||y>=237));
  rgba[i]=13;rgba[i+1]=17;rgba[i+2]=23;rgba[i+3]=255;
  if(edge){rgba[i]=59;rgba[i+1]=82;rgba[i+2]=49;}
  for(const s of shapes)if(inside(x,y,s.p)){rgba.set(s.c,i);break;}
}
const crcTable=Array.from({length:256},(_,n)=>{let c=n;for(let k=0;k<8;k++)c=c&1?0xedb88320^(c>>>1):c>>>1;return c>>>0;});
const crc=b=>{let c=0xffffffff;for(const v of b)c=crcTable[(c^v)&255]^(c>>>8);return (c^0xffffffff)>>>0;};
const chunk=(type,data)=>{const t=Buffer.from(type),len=Buffer.alloc(4),sum=Buffer.alloc(4);len.writeUInt32BE(data.length);sum.writeUInt32BE(crc(Buffer.concat([t,data])));return Buffer.concat([len,t,data,sum]);};
const header=Buffer.alloc(13);header.writeUInt32BE(size,0);header.writeUInt32BE(size,4);header[8]=8;header[9]=6;
const rows=Buffer.alloc((size*4+1)*size);for(let y=0;y<size;y++)rgba.copy(rows,y*(size*4+1)+1,y*size*4,(y+1)*size*4);
const png=Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',header),chunk('IDAT',zlib.deflateSync(rows)),chunk('IEND',Buffer.alloc(0))]);
fs.mkdirSync('src-tauri/icons',{recursive:true});fs.writeFileSync('src-tauri/icons/icon.png',png);
const icoHeader=Buffer.alloc(6);icoHeader.writeUInt16LE(0,0);icoHeader.writeUInt16LE(1,2);icoHeader.writeUInt16LE(1,4);
const icoEntry=Buffer.alloc(16);icoEntry[0]=0;icoEntry[1]=0;icoEntry.writeUInt16LE(1,4);icoEntry.writeUInt16LE(32,6);icoEntry.writeUInt32LE(png.length,8);icoEntry.writeUInt32LE(22,12);
fs.writeFileSync('src-tauri/icons/icon.ico',Buffer.concat([icoHeader,icoEntry,png]));
