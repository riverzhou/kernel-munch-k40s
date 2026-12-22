#!/usr/bin/env python3
import ctypes, os, sys
lib=ctypes.CDLL('/usr/lib/aarch64-linux-gnu/libdrm.so.2')
class Res(ctypes.Structure):
 _fields_=[('count_fbs',ctypes.c_int),('fbs',ctypes.POINTER(ctypes.c_uint32)),('count_crtcs',ctypes.c_int),('crtcs',ctypes.POINTER(ctypes.c_uint32)),('count_connectors',ctypes.c_int),('connectors',ctypes.POINTER(ctypes.c_uint32)),('count_encoders',ctypes.c_int),('encoders',ctypes.POINTER(ctypes.c_uint32)),('min_width',ctypes.c_uint32),('max_width',ctypes.c_uint32),('min_height',ctypes.c_uint32),('max_height',ctypes.c_uint32)]
lib.drmModeGetResources.argtypes=[ctypes.c_int]; lib.drmModeGetResources.restype=ctypes.POINTER(Res)
lib.drmModeFreeResources.argtypes=[ctypes.POINTER(Res)]
lib.drmSetClientCap.argtypes=[ctypes.c_int,ctypes.c_uint64,ctypes.c_uint64]; fd=os.open('/dev/dri/card1',os.O_RDWR); print('SET_WB_CAP',lib.drmSetClientCap(fd,4,1)); r=lib.drmModeGetResources(fd)
if not r: print('ERR',ctypes.get_errno()); sys.exit(1)
x=r.contents; print('CRTCS',[x.crtcs[i] for i in range(x.count_crtcs)]); print('CONNECTORS',[x.connectors[i] for i in range(x.count_connectors)]); print('ENCODERS',[x.encoders[i] for i in range(x.count_encoders)]); print('FB',[x.fbs[i] for i in range(x.count_fbs)]); lib.drmModeFreeResources(r); os.close(fd)
