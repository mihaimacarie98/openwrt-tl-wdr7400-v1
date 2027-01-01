"""Check a WDR7400 v1 image the way both U-Boot stages and the Linux flash parser read it."""
import sys,struct,lzma
d=open(sys.argv[1],'rb').read(); stock=open(sys.argv[2],'rb').read()[0x40000:]; w=lambda o,b=d:struct.unpack('>I',b[o:o+4])[0]
ok=True
def t(n,c,x=''):
    global ok; ok&=bool(c); print('PASS' if c else 'FAIL',n,x)
t('header version readable by Linux',d[:4]==b'\1\0\0\0',d[:4].hex())
for s,(a,b,c) in {'stage2':(0x18,0x1c,0x5c),'stage1':(0x48,0x4c,0x68)}.items():
    t(s+' load/entry',w(a)==w(b)==0x80060000,hex(w(a))); n=w(c); t(s+' length = Linux kernel_len',n==w(0x84),n)
t('kernel starts at 0x200',w(0x80)==0x200,hex(w(0x80)))
s=d[0x200:0x200+n]; lo,hi=struct.unpack('<II',s[5:13])
t('LZMA props same as stock',s[0]==stock[0x200],hex(s[0])); t('LZMA size field known, under 16 MB',hi==0 and lo<1<<24,lo)
o=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(s); t('kernel unpacks fully',len(o)==lo); t('kernel end below U-Boot memory',0x80060000+lo<0x83f00000,hex(0x80060000+lo))
t('model string present',b'TP-Link TL-WDR7400 v1\0' in o or b'OpenWrt kernel loader' in o)
if len(sys.argv)>3:
    r=w(0x88); t('squashfs at rootfs_ofs',d[r:r+4]==b'hsqs',hex(r)); t('rootfs after kernel, above parser minimum',r>=0x200+n and r>=0x80000)
    t('fits 0x7c0000 partition',len(d)<=0x7c0000,'%d of %d, %d KB left'%(len(d),0x7c0000,(0x7c0000-len(d))//1024))
print('ALL OK' if ok else 'PROBLEM'); sys.exit(not ok)
