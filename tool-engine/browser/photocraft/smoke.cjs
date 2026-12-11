const assert = require('node:assert/strict');
const { deflateSync, inflateSync } = require('node:zlib');
const { invert_png } = require('./pkg/craft_photo_browser.js');
function crc(b){let n=0xffffffff;for(const x of b){n^=x;for(let j=0;j<8;j++)n=(n>>>1)^((n&1)?0xedb88320:0)}return (n^0xffffffff)>>>0}
function chunk(t,b){const k=Buffer.from(t),h=Buffer.alloc(4),c=Buffer.alloc(4);h.writeUInt32BE(b.length);c.writeUInt32BE(crc(Buffer.concat([k,b])));return Buffer.concat([h,k,b,c])}
const signature=Buffer.from('89504e470d0a1a0a','hex');
const ih=Buffer.alloc(13);ih.writeUInt32BE(1,0);ih.writeUInt32BE(1,4);ih[8]=8;ih[9]=2;
const input=Buffer.concat([signature,chunk('IHDR',ih),chunk('IDAT',deflateSync(Buffer.from([0,0,0,0]))),chunk('IEND',Buffer.alloc(0))]);
assert.throws(()=>invert_png(new Uint8Array(2)));
const out=Buffer.from(invert_png(input));assert.ok(out.subarray(0,8).equals(signature));
assert.equal(out.readUInt32BE(16),1);assert.equal(out.readUInt32BE(20),1);
const parts=[];for(let i=8;i+12<=out.length;){const n=out.readUInt32BE(i);if(out.toString('ascii',i+4,i+8)==='IDAT')parts.push(out.subarray(i+8,i+8+n));i+=12+n}
const pixel=inflateSync(Buffer.concat(parts));assert.equal(out[24],8);assert.ok([2,6].includes(out[25]));assert.deepEqual([...pixel.subarray(1,4)],[255,255,255]);
console.log('PhotoCraft original engine: black to white PNG verified');

const { randomBytes } = require('node:crypto');
const w=2048,h=2048,stride=w*3+1;
const pixels=Buffer.alloc(stride*h);
const random=randomBytes(w*h*3);
for(let y=0;y<h;y++)random.copy(pixels,y*stride+1,y*w*3,(y+1)*w*3);
const header=Buffer.from(ih);header.writeUInt32BE(w,0);header.writeUInt32BE(h,4);
const large=Buffer.concat([signature,chunk('IHDR',header),chunk('IDAT',deflateSync(pixels)),chunk('IEND',Buffer.alloc(0))]);
assert.ok(large.length>6*1024*1024 && w*h>4000000);
const largeOut=Buffer.from(invert_png(large));assert.equal(largeOut.readUInt32BE(16),w);assert.equal(largeOut.readUInt32BE(20),h);
console.log('PhotoCraft original engine: large PNG verified',large.length,largeOut.length);
